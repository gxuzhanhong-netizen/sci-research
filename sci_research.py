#!/usr/bin/env python3
"""Sci Research v3.0 - General Academic Literature Discovery & Evidence Retrieval.

Capabilities:
  1. Domain-agnostic natural-language query planning from data-driven lexicons
     (concepts.json, zh_en.json) + multilingual terminology layer with graceful fallback.
  2. Multi-source concurrent retrieval with deep pagination across public scholarly APIs
     (PubMed, Europe PMC, OpenAlex, Semantic Scholar, Crossref, OpenAIRE, arXiv; optional
     Web of Science / Scopus / Springer Nature with API keys).
  3. Standards-oriented metadata: DOI/PMID/PMCID/arXiv IDs, source provenance, open-access
     status, year filters, cross-source dedup/merge, transparent relevance scores.
  4. Target-driven recall (default >=1000 core-relevant unique papers per query).
  5. Reproducible outputs: JSON/CSV/Markdown, BibTeX/RIS/CSL-JSON, stats.json and
     manifest.json with SHA-256 checksums.

Example:
  python sci_research.py "perovskite solar cell stability" --target 1000 --out-dir results/query
  python sci_research.py "固态电解质的锂离子电池研究进展" --year-from 2020 --open-access
"""

import argparse
import csv
import html
import json
import math
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

VERSION = "4.0.0"
DEFAULT_CONTACT_EMAIL = "gxuzhanhong-netizen@users.noreply.github.com"

_SCRIPT_DIR = Path(__file__).parent
JOURNAL_DB_PATH = _SCRIPT_DIR / "journal_db.json"


def configure_windows_console() -> None:
    if sys.platform != 'win32':
        return
    for stream_name in ('stdout', 'stderr'):
        stream = getattr(sys, stream_name, None)
        if stream is None:
            continue
        reconfigure = getattr(stream, 'reconfigure', None)
        if callable(reconfigure):
            reconfigure(encoding='utf-8', errors='replace')


# ---------------------------------------------------------------------------
# Config / data directory
# ---------------------------------------------------------------------------
def default_data_dir() -> Path:
    override = os.environ.get("AUT_SCI_WRITE_DATA_DIR")
    if override:
        return Path(override) / "sci-research"
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "Aut_Sci_Write" / "sci-research"
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "aut_sci_write" / "sci-research"


LIBRARY_PATH = default_data_dir() / "library.json"
RATE_LIMIT_DELAY = 0.35
USER_AGENT = f"sci-research/{VERSION} (open scholarly metadata retrieval; mailto:{DEFAULT_CONTACT_EMAIL})"


def _parse_env_file(path: Path) -> dict:
    env = {}
    if not path.exists():
        return env
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)$", line)
            if m:
                env[m.group(1)] = m.group(2).strip().strip("\"'")
    except OSError:
        pass
    return env


def _load_env_dict() -> dict:
    env = {}
    env.update(_parse_env_file(Path.home() / ".aut_sci_write" / ".env"))
    # local skill .env (optional)
    env.update(_parse_env_file(_SCRIPT_DIR / ".env"))
    for k, v in os.environ.items():
        if v:
            env.setdefault(k, v)
    return env


_ENV = _load_env_dict()


def get_config_value(name: str, default: str = "") -> str:
    return _ENV.get(name, default) or default


# ---------------------------------------------------------------------------
# Journal metrics (unchanged behaviour)
# ---------------------------------------------------------------------------
DEFAULT_JOURNAL_DB = {
    'Nature': {'jcr_partition': 'Q1', 'impact_factor': '64.8', '5_year_if': '59.2', 'chinese_partition': 'CAS Q1 Top', 'category': 'Multidisciplinary Sciences', 'publisher': 'Springer Nature', 'is_top_journal': True, 'is_nature_science_advmat': True, 'notes': 'Flagship multidisciplinary science journal.'},
    'Science': {'jcr_partition': 'Q1', 'impact_factor': '56.9', '5_year_if': '54.3', 'chinese_partition': 'CAS Q1 Top', 'category': 'Multidisciplinary Sciences', 'publisher': 'AAAS', 'is_top_journal': True, 'is_nature_science_advmat': True, 'notes': 'Flagship multidisciplinary science journal.'},
    'Advanced Materials': {'jcr_partition': 'Q1', 'impact_factor': '29.4', '5_year_if': '28.9', 'chinese_partition': 'CAS Q1 Top', 'category': 'Materials Science, Multidisciplinary', 'publisher': 'Wiley', 'is_top_journal': True, 'is_nature_science_advmat': True, 'notes': 'Flagship materials science journal.'},
}


def _normalize_journal_metrics(journal_name: str, metrics: dict) -> dict:
    normalized = {
        'jcr_partition': metrics.get('jcr_partition', metrics.get('JCR', 'N/A')),
        'impact_factor': str(metrics.get('impact_factor', metrics.get('IF', 'N/A'))),
        '5_year_if': str(metrics.get('5_year_if', metrics.get('IF', 'N/A'))),
        'chinese_partition': metrics.get('chinese_partition', metrics.get('Partition', 'N/A')),
        'category': metrics.get('category', ''),
        'publisher': metrics.get('publisher', metrics.get('Publisher', '')),
        'is_top_journal': bool(metrics.get('is_top_journal', False)),
        'is_nature_science_advmat': bool(metrics.get('is_nature_science_advmat', False)),
        'notes': metrics.get('notes', ''),
    }
    journal_lower = journal_name.lower()
    if journal_lower in {'nature', 'science'} or 'advanced materials' in journal_lower:
        normalized['is_top_journal'] = True
        normalized['is_nature_science_advmat'] = True
    return normalized


def load_journal_db(db_path: Path = JOURNAL_DB_PATH) -> dict:
    database = {name: _normalize_journal_metrics(name, m) for name, m in DEFAULT_JOURNAL_DB.items()}
    if not db_path.exists():
        return database
    try:
        with db_path.open('r', encoding='utf-8') as f:
            file_metrics = json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Warning: failed to load journal DB from {db_path}: {exc}")
        return database
    for name, metrics in file_metrics.items():
        if isinstance(metrics, dict):
            database[name] = _normalize_journal_metrics(name, metrics)
    return database


JOURNAL_DB = load_journal_db()


def _normalize_journal_name(name: str) -> str:
    lowered = name.lower()
    no_punct = re.sub(r'[^a-z0-9]+', ' ', lowered)
    return re.sub(r'\s+', ' ', no_punct).strip()


def get_journal_metrics(journal_name: str):
    if not journal_name:
        return None
    if journal_name in JOURNAL_DB:
        return JOURNAL_DB[journal_name]
    query_norm = _normalize_journal_name(journal_name)
    if not query_norm:
        return None
    for db_journal, metrics in JOURNAL_DB.items():
        if _normalize_journal_name(db_journal) == query_norm:
            return metrics
    return None


# ---------------------------------------------------------------------------
# Library cache (unchanged behaviour)
# ---------------------------------------------------------------------------
class PaperLibrary:
    def __init__(self, library_path: str = str(LIBRARY_PATH)):
        self.library_path = library_path
        self.papers = self._load_library()

    def _load_library(self) -> list:
        if os.path.exists(self.library_path):
            try:
                with open(self.library_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    return data.get('papers', [])
            except Exception:
                return []
        return []

    def _save_library(self):
        data = {'papers': self.papers, 'last_updated': datetime.now().isoformat()}
        Path(self.library_path).parent.mkdir(parents=True, exist_ok=True)
        with open(self.library_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def _paper_key(self, paper: dict) -> tuple:
        return (
            paper.get('source', ''),
            paper.get('url', ''),
            paper.get('doi', ''),
            paper.get('title', '').strip().lower(),
        )

    def extend_papers(self, papers: list):
        changed = False
        existing = {self._paper_key(p): i for i, p in enumerate(self.papers)}
        for paper in papers:
            paper = dict(paper)
            if paper.get('journal'):
                metrics = get_journal_metrics(paper['journal'])
                if metrics:
                    paper['journal_metrics'] = metrics
            key = self._paper_key(paper)
            if key in existing:
                self.papers[existing[key]] = paper
            else:
                existing[key] = len(self.papers)
                self.papers.append(paper)
            changed = True
        if changed:
            self._save_library()


# ---------------------------------------------------------------------------
# Query planning: natural language -> concepts + synonyms + facets
# ---------------------------------------------------------------------------
SUPERSCRIPT_MAP = str.maketrans('⁰¹²³⁴⁵⁶⁷⁸⁹', '0123456789')

CJK_RE = re.compile(r'[\u4e00-\u9fff]')

# Chinese -> English keyword mapping for scientific queries (longest match first)
# ---------------------------------------------------------------------------
# General academic query planner (data-driven; see research_planner.py)
# ---------------------------------------------------------------------------
from research_planner import (
    STOPWORDS,
    INTENT_WORDS,
    GENERIC_ACADEMIC_WORDS,
    ZH_EN,
    CONCEPTS,
    prep_text,
    term_regex,
    tokenize as _tokenize_query,
    build_query_plan,
    boolean_query,
    build_source_query,
    plan_to_dict,
    translate_query,
)

__all__ = ['build_query_plan', 'plan_to_dict', 'translate_query']


FACET_MULTIPLIER = 4.0


def clean_markup(text) -> str:
    """Strip HTML/XML tags and normalise whitespace in metadata strings."""
    if not text:
        return ''
    t = html.unescape(str(text))
    t = re.sub(r'<[^>]+>', ' ', t)
    t = html.unescape(t)
    return re.sub(r'\s+', ' ', t).strip()


def translate_multilingual(text: str) -> str:
    """Backward-compatible helper: normalize a query to English concepts."""
    out, _ = translate_query(text)
    return out


# ---------------------------------------------------------------------------
# HTTP helper
# ---------------------------------------------------------------------------
class FetchError(Exception):
    def __init__(self, message: str, status_code: int = 0):
        super().__init__(message)
        self.status_code = status_code


_THREAD_LOCAL = threading.local()
_ACTIVE_DEADLINE = None


def _user_agent() -> str:
    """Polite scholarly User-Agent carrying a contact address when configured."""
    try:
        contact = (get_config_value('CROSSREF_MAILTO') or get_config_value('OPENALEX_EMAIL')
                   or get_config_value('NCBI_EMAIL') or DEFAULT_CONTACT_EMAIL)
    except Exception:
        contact = 'research@example.org'
    return f"sci-research/{VERSION} (open scholarly metadata retrieval; mailto:{contact})"


def http_get(url: str, headers: dict = None, timeout: int = 30, retries: int = 3,
             backoff: float = 2.0, retry_codes=(429, 500, 502, 503, 504)) -> bytes:
    """GET with exponential backoff and Retry-After compliance (rate-limit friendly)."""
    hdrs = {'User-Agent': _user_agent(),
            'Accept': 'application/json, application/xml, text/xml, */*'}
    if headers:
        hdrs.update(headers)
    dl = getattr(_THREAD_LOCAL, 'deadline', None) or _ACTIVE_DEADLINE
    if dl is not None:
        left = dl - time.time()
        if left <= 2:
            raise FetchError('overall deadline reached')
        timeout = min(timeout, max(3.0, left))
    last_err = None
    for attempt in range(retries + 1):
        if dl is not None:
            left = dl - time.time()
            if left <= 2:
                raise FetchError('overall deadline reached')
            timeout = min(timeout, max(3.0, left))
        try:
            req = urllib.request.Request(url, headers=hdrs)
            hard_deadline = time.time() + timeout
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                # Enforce a total wall-clock bound for reading chunked/slow responses:
                # socket timeouts are per-recv, so a slow trickle could otherwise block far
                # beyond the advertised timeout.
                chunks = []
                while True:
                    remain = hard_deadline - time.time()
                    if dl is not None:
                        remain = min(remain, dl - time.time())
                    if remain <= 0.2:
                        raise FetchError('read timeout (overall deadline)')
                    try:
                        resp.fp.raw._sock.settimeout(max(0.5, remain))
                    except Exception:
                        pass
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    chunks.append(chunk)
                return b''.join(chunks)
        except urllib.error.HTTPError as e:
            body = ''
            try:
                body = e.read().decode('utf-8', 'replace')[:300]
            except Exception:
                pass
            last_err = FetchError(f"HTTP {e.code}: {body.strip()[:200]}", status_code=e.code)
            if e.code in retry_codes and attempt < retries:
                wait = backoff * (2 ** attempt)
                ra = e.headers.get('Retry-After') if getattr(e, 'headers', None) else None
                if ra:
                    try:
                        ra_s = float(ra)
                        # a long Retry-After means the source is exhausted; report it
                        # quickly instead of blocking the whole multi-source run
                        if ra_s > 8:
                            raise last_err
                        wait = max(wait, ra_s)
                    except FetchError:
                        raise
                    except Exception:
                        pass
                if dl is not None:
                    left = dl - time.time()
                    if left <= 3:
                        raise last_err
                    wait = min(wait, max(0.0, left - 2))
                time.sleep(wait)
                continue
            raise last_err
        except Exception as e:
            last_err = FetchError(str(e))
            if attempt < retries:
                time.sleep(backoff * (2 ** attempt))
                continue
            raise last_err
    raise last_err


def _deadline_left(deadline):
    if deadline is None:
        return 9999.0
    return deadline - time.time()


# ---------------------------------------------------------------------------
# Source fetchers (each returns list of normalized paper dicts)
# ---------------------------------------------------------------------------
class SourceStatus:
    def __init__(self, name: str):
        self.name = name
        self.status = 'pending'
        self.message = ''
        self.hit_count = None
        self.fetched = 0
        self.elapsed_s = 0.0

    def to_dict(self):
        return {
            'source': self.name, 'status': self.status, 'hit_count': self.hit_count,
            'fetched': self.fetched, 'elapsed_s': round(self.elapsed_s, 2),
            'message': self.message,
        }


class BaseFetcher:
    name = 'base'

    def is_available(self) -> bool:
        return True

    def search(self, plan: dict, max_results: int, strict: bool = False, deadline=None,
               status: SourceStatus = None) -> list:
        raise NotImplementedError

    def unavailable_message(self) -> str:
        return ''


class ArxivFetcher(BaseFetcher):
    name = 'arxiv'
    API_URL = "https://export.arxiv.org/api/query"
    NS = {'atom': 'http://www.w3.org/2005/Atom'}

    def search(self, plan, max_results=100, strict=False, deadline=None, status=None):
        query = build_source_query(plan, 'arxiv')
        papers = []
        page_size = 100
        start = 0
        while len(papers) < max_results and _deadline_left(deadline) > 5:
            params = {'search_query': query, 'start': start, 'max_results': min(page_size, max_results - len(papers))}
            url = f"{self.API_URL}?{urllib.parse.urlencode(params)}"
            try:
                content = http_get(url, timeout=30, retries=2).decode('utf-8')
            except FetchError as e:
                if status and not papers:
                    status.status = 'error'
                    status.message = str(e)[:160]
                break
            root = ET.fromstring(content)
            entries = root.findall('atom:entry', self.NS)
            if not entries:
                break
            for entry in entries:
                title_el = entry.find('atom:title', self.NS)
                title = ' '.join((title_el.text or '').split()) if title_el is not None else ''
                if not title:
                    continue
                url_el = entry.find('atom:id', self.NS)
                summary_el = entry.find('atom:summary', self.NS)
                published_el = entry.find('atom:published', self.NS)
                authors = []
                for au in entry.findall('atom:author', self.NS):
                    n = au.find('atom:name', self.NS)
                    if n is not None and n.text:
                        authors.append(n.text.strip())
                doi = ''
                doi_el = entry.find('{http://arxiv.org/schemas/atom}doi')
                if doi_el is not None and doi_el.text:
                    doi = doi_el.text.strip()
                journal_ref_el = entry.find('{http://arxiv.org/schemas/atom}journal_ref')
                arxiv_url = url_el.text.strip() if url_el is not None and url_el.text else ''
                arxiv_id = arxiv_url.split('/abs/')[-1] if '/abs/' in arxiv_url else ''
                papers.append({
                    'source': 'arxiv',
                    'sources': ['arxiv'],
                    'arxiv_id': arxiv_id,
                    'title': title,
                    'authors': authors,
                    'year': (published_el.text or '')[:4] if published_el is not None else '',
                    'journal': journal_ref_el.text.strip() if journal_ref_el is not None and journal_ref_el.text else 'arXiv',
                    'url': url_el.text.strip() if url_el is not None and url_el.text else '',
                    'doi': doi,
                    'abstract': ' '.join((summary_el.text or '').split()) if summary_el is not None else '',
                    'times_cited': '',
                })
            start += len(entries)
            if len(entries) < page_size:
                break
        return papers


class PubmedFetcher(BaseFetcher):
    name = 'pubmed'
    ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"

    def __init__(self):
        self.api_key = get_config_value("NCBI_API_KEY")
        self.email = get_config_value("NCBI_EMAIL") or DEFAULT_CONTACT_EMAIL
        self.tool = get_config_value("NCBI_TOOL", "sci-research")

    def _params(self, params: dict) -> dict:
        payload = dict(params)
        payload['tool'] = self.tool
        if self.email:
            payload['email'] = self.email
        if self.api_key:
            payload['api_key'] = self.api_key
        return payload

    def _get(self, url: str, params: dict, timeout: int = 25) -> bytes:
        payload = self._params(params)
        return http_get(url + '?' + urllib.parse.urlencode(payload), timeout=timeout, retries=2)

    @staticmethod
    def _text(node) -> str:
        if node is None or node.text is None:
            return ''
        return ' '.join(node.text.split())

    @classmethod
    def _collect_text(cls, node) -> str:
        if node is None:
            return ''
        return ' '.join(' '.join(node.itertext()).split())

    @classmethod
    def _parse_article(cls, article, pmid: str) -> dict:
        medline = article.find("MedlineCitation")
        pubmed_data = article.find("PubmedData")
        article_node = medline.find("Article") if medline is not None else None
        journal_node = article_node.find("Journal") if article_node is not None else None
        journal_issue = journal_node.find("JournalIssue") if journal_node is not None else None
        pub_date = journal_issue.find("PubDate") if journal_issue is not None else None

        title = cls._collect_text(article_node.find("ArticleTitle") if article_node is not None else None)
        journal = cls._text(journal_node.find("Title") if journal_node is not None else None)
        if not journal:
            journal = cls._text(journal_node.find("ISOAbbreviation") if journal_node is not None else None)

        year = cls._text(pub_date.find("Year") if pub_date is not None else None)
        if not year:
            medline_date = cls._text(pub_date.find("MedlineDate") if pub_date is not None else None)
            m = re.search(r"\d{4}", medline_date)
            year = m.group(0) if m else ''

        authors = []
        author_list = article_node.find("AuthorList") if article_node is not None else None
        if author_list is not None:
            for author in author_list.findall("Author"):
                collective = cls._text(author.find("CollectiveName"))
                if collective:
                    authors.append(collective)
                    continue
                last_name = cls._text(author.find("LastName"))
                initials = cls._text(author.find("Initials"))
                fore_name = cls._text(author.find("ForeName"))
                if last_name and initials:
                    authors.append(f"{last_name} {initials}")
                elif fore_name or last_name:
                    authors.append(" ".join(p for p in (fore_name, last_name) if p))

        abstracts = []
        abstract_node = article_node.find("Abstract") if article_node is not None else None
        if abstract_node is not None:
            for abstract_text in abstract_node.findall("AbstractText"):
                label = abstract_text.attrib.get("Label", "")
                text = cls._collect_text(abstract_text)
                if text:
                    abstracts.append(f"{label}: {text}" if label else text)

        doi = ''
        pmcid = ''
        if pubmed_data is not None:
            article_ids = pubmed_data.find("ArticleIdList")
            if article_ids is not None:
                for article_id in article_ids.findall("ArticleId"):
                    id_type = article_id.attrib.get("IdType", "").lower()
                    if id_type == "doi" and not doi:
                        doi = cls._text(article_id)
                    elif id_type == "pmc" and not pmcid:
                        pmcid = cls._text(article_id)

        mesh_terms = []
        mesh_heading_list = medline.find("MeshHeadingList") if medline is not None else None
        if mesh_heading_list is not None:
            for heading in mesh_heading_list.findall("MeshHeading"):
                descriptor = cls._text(heading.find("DescriptorName"))
                if descriptor:
                    mesh_terms.append(descriptor)

        keywords = []
        kw_list = medline.find("KeywordList") if medline is not None else None
        if kw_list is not None:
            for kw in kw_list.findall("Keyword"):
                if kw.text:
                    keywords.append(kw.text.strip())

        return {
            'source': 'pubmed',
            'sources': ['pubmed'],
            'title': title or 'Unknown',
            'authors': authors,
            'year': year,
            'journal': journal,
            'url': f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            'doi': doi,
            'pmid': pmid,
            'pmcid': pmcid,
            'abstract': ' '.join(abstracts),
            'mesh_terms': mesh_terms,
            'keywords': keywords,
            'times_cited': '',
            'open_access': bool(pmcid),
            'oa_url': (f'https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/' if pmcid else ''),
        }

    def search(self, plan, max_results=100, strict=False, deadline=None, status=None):
        term = build_source_query(plan, 'pubmed', strict=strict)
        try:
            search_data = json.loads(self._get(self.ESEARCH_URL, {
                'db': 'pubmed', 'term': term, 'retmode': 'json',
                'retmax': min(int(max_results), 10000), 'sort': 'relevance',
            }).decode('utf-8'))
        except FetchError as e:
            if status:
                status.status = 'error'
                status.message = str(e)[:160]
            return []
        result = search_data.get('esearchresult', {})
        if status and result.get('count'):
            try:
                status.hit_count = int(result['count'])
            except Exception:
                pass
        ids = result.get('idlist', [])
        if status:
            status.hit_count = status.hit_count if status.hit_count is not None else len(ids)
        papers = []
        batch_size = 200
        for i in range(0, len(ids), batch_size):
            if _deadline_left(deadline) <= 5:
                break
            batch = ids[i:i + batch_size]
            try:
                fetch_xml = self._get(self.EFETCH_URL, {
                    'db': 'pubmed', 'id': ','.join(batch), 'retmode': 'xml',
                }, timeout=45).decode('utf-8')
            except FetchError:
                continue
            try:
                root = ET.fromstring(fetch_xml)
            except ET.ParseError:
                continue
            for article in root.findall("PubmedArticle"):
                medline = article.find("MedlineCitation")
                pmid = self._text(medline.find("PMID") if medline is not None else None)
                if pmid:
                    papers.append(self._parse_article(article, pmid))
            time.sleep(0.15 if self.api_key else RATE_LIMIT_DELAY)
        return papers


class EuropePMCFetcher(BaseFetcher):
    name = 'europepmc'
    API_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"

    def search(self, plan, max_results=1000, strict=False, deadline=None, status=None):
        query = build_source_query(plan, 'europepmc')
        if strict:
            query = ' AND '.join(f'TITLE_ABS:({ " OR ".join(_quote_if_needed(t) for t in g["query_terms"][:22]) })'
                                 for g in plan['core_groups'])

        def fetch_page(page: int, page_size: int = 100, timeout: int = 35):
            params = {'query': query, 'format': 'json', 'pageSize': page_size,
                      'resultType': 'core', 'page': page}
            raw = http_get(self.API_URL + '?' + urllib.parse.urlencode(params), timeout=timeout,
                           retries=1, backoff=1.5)
            return json.loads(raw)

        # First page to learn hitCount and validate query
        try:
            first = fetch_page(1)
        except Exception as e:
            if status:
                status.status = 'error'
                status.message = str(e)[:160]
            return []
        total = first.get('hitCount') or 0
        if status:
            try:
                status.hit_count = int(total)
            except Exception:
                pass
        if total == 0:
            return []
        page_size = 100
        pages_total = min(int(math.ceil(min(total, max_results) / page_size)), 12)
        pages_data = {1: first}
        if pages_total > 1:
            # Parallel page fetching (page param is independent per request)
            with ThreadPoolExecutor(max_workers=6) as pool:
                futs = {pool.submit(fetch_page, p, page_size): p for p in range(2, pages_total + 1)}
                for fut in as_completed(futs):
                    p = futs[fut]
                    if _deadline_left(deadline) <= 5:
                        fut.cancel()
                        continue
                    try:
                        pages_data[p] = fut.result()
                    except Exception:
                        pass

        papers = []
        for p in sorted(pages_data):
            for r in pages_data[p].get('resultList', {}).get('result', []) or []:
                if not isinstance(r, dict):
                    continue
                title = clean_markup(r.get('title', ''))
                if not title:
                    continue
                doi = (r.get('doi') or '').strip()
                authors = []
                al = r.get('authorList', {}).get('author', []) if isinstance(r.get('authorList'), dict) else []
                for a in al:
                    name = a.get('fullName') or a.get('authorName') or ''
                    if name:
                        authors.append(name.strip())
                if not authors and r.get('authorString'):
                    authors = [x.strip() for x in r['authorString'].split(',') if x.strip()]
                url = ''
                if doi:
                    url = f'https://doi.org/{doi}'
                elif r.get('pmid'):
                    url = f'https://pubmed.ncbi.nlm.nih.gov/{r["pmid"]}/'
                elif r.get('pmcid'):
                    url = f'https://europepmc.org/article/PMC/{r["pmcid"]}'
                else:
                    url = f'https://europepmc.org/article/{r.get("source", "MED")}/{r.get("id", "")}'
                keywords = []
                kwl = r.get('keywordList')
                if isinstance(kwl, dict):
                    kws = kwl.get('keyword', [])
                    if isinstance(kws, list):
                        keywords = [clean_markup(k) for k in kws if k]
                mesh_terms = []
                ml = r.get('meshHeadingList')
                if isinstance(ml, dict):
                    for mh in ml.get('meshHeading', []) or []:
                        if isinstance(mh, dict):
                            d = mh.get('descriptorName')
                            if isinstance(d, dict) and d.get('#text'):
                                mesh_terms.append(d['#text'])
                paper = {
                    'source': 'europepmc',
                    'sources': ['europepmc'],
                    'title': title,
                    'authors': authors,
                    'year': str(r.get('pubYear', '') or ''),
                    'journal': r.get('journalTitle', '') or '',
                    'url': url,
                    'doi': doi,
                    'pmid': str(r.get('pmid', '') or ''),
                    'pmcid': r.get('pmcid', '') or '',
                    'abstract': clean_markup(r.get('abstractText', '')),
                    'keywords': keywords,
                    'mesh_terms': mesh_terms,
                    'times_cited': r.get('citedByCount', ''),
                    'open_access': bool(r.get('isOpenAccess') == 'Y'),
                }
                papers.append(paper)
        return papers


class OpenAlexFetcher(BaseFetcher):
    name = 'openalex'
    API_URL = "https://api.openalex.org/works"

    def __init__(self):
        self.api_key = get_config_value('OPENALEX_API_KEY')
        self.email = get_config_value('OPENALEX_EMAIL') or get_config_value('CROSSREF_MAILTO') or DEFAULT_CONTACT_EMAIL

    def search(self, plan, max_results=1000, strict=False, deadline=None, status=None):
        query = build_source_query(plan, 'openalex')
        params = {
            'search': query,
            'per_page': 200,
            'select': 'id,doi,title,publication_year,cited_by_count,authorships,primary_location,abstract_inverted_index,type,open_access',
        }
        if self.email:
            params['mailto'] = self.email
        if self.api_key:
            params['api_key'] = self.api_key
        papers = []
        cursor = '*'
        page = 0
        # OpenAlex now requires a free API key for cursor paging past page 1.
        # Without a key, classic page= paging still works for the first 10k results.
        use_cursor = bool(self.api_key)
        while len(papers) < max_results and _deadline_left(deadline) > 5:
            page += 1
            if use_cursor:
                params['cursor'] = cursor
            else:
                params.pop('cursor', None)
                params['page'] = page
            url = self.API_URL + '?' + urllib.parse.urlencode(params)
            try:
                data = json.loads(http_get(url, timeout=45, retries=2, backoff=3).decode('utf-8'))
            except FetchError as e:
                if status:
                    if page == 1:
                        status.status = 'rate_limited' if e.status_code == 429 else 'error'
                    status.message = (f'partial page {page - 1}: ' if page > 1 else '') + str(e)[:150]
                break
            if page == 1 and status:
                try:
                    status.hit_count = int(data.get('meta', {}).get('count', 0))
                except Exception:
                    pass
            results = data.get('results', []) or []
            if not results:
                break
            for work in results:
                title = work.get('title') or ''
                if not title:
                    continue
                authors = []
                for a in work.get('authorships', []) or []:
                    name = (a.get('author') or {}).get('display_name', '')
                    if name:
                        authors.append(name)
                year = str(work.get('publication_year', '') or '')
                doi = (work.get('doi') or '').replace('https://doi.org/', '')
                primary = work.get('primary_location') or {}
                src = primary.get('source') or {}
                journal = src.get('display_name', '') or ''
                abstract = ''
                inv = work.get('abstract_inverted_index')
                if isinstance(inv, dict) and inv:
                    positions = []
                    for word, idxs in inv.items():
                        for idx in idxs or []:
                            positions.append((idx, word))
                    positions.sort()
                    abstract = ' '.join(w for _, w in positions)
                oa = work.get('open_access') or {}
                oa_url = oa.get('oa_url') or ''
                paper = {
                    'source': 'openalex',
                    'sources': ['openalex'],
                    'openalex_id': work.get('id', ''),
                    'title': title,
                    'authors': authors,
                    'year': year,
                    'journal': journal,
                    'url': primary.get('landing_page_url') or (f'https://doi.org/{doi}' if doi else work.get('id', '')),
                    'doi': doi,
                    'abstract': abstract,
                    'times_cited': work.get('cited_by_count', ''),
                    'publication_type': work.get('type', ''),
                    'open_access': bool(oa.get('is_oa')),
                    'oa_url': oa_url,
                }
                papers.append(paper)
            if use_cursor:
                cursor = data.get('meta', {}).get('next_cursor')
                if not cursor:
                    break
            elif len(results) < int(params.get('per_page', 200)):
                break
        return papers


class SemanticScholarFetcher(BaseFetcher):
    name = 'semantic_scholar'
    API_URL = "https://api.semanticscholar.org/graph/v1/paper/search"
    BULK_API_URL = "https://api.semanticscholar.org/graph/v1/paper/search/bulk"

    def __init__(self):
        self.api_key = get_config_value('SEMANTIC_SCHOLAR_API_KEY')

    @staticmethod
    def _parse_item(item: dict) -> dict:
        ext = item.get('externalIds') or {}
        oa_pdf = item.get('openAccessPdf') or {}
        authors = [a.get('name', '') for a in (item.get('authors') or []) if isinstance(a, dict) and a.get('name')]
        doi = ext.get('DOI', '') or ''
        pub_types = item.get('publicationTypes') or []
        return {
            'source': 'semantic_scholar',
            'sources': ['semantic_scholar'],
            's2_id': item.get('paperId', ''),
            'title': item.get('title') or '',
            'authors': authors,
            'year': str(item.get('year', '') or ''),
            'journal': item.get('venue', '') or '',
            'url': item.get('url') or (f'https://doi.org/{doi}' if doi else ''),
            'doi': doi,
            'pmid': str(ext.get('PubMed', '') or ''),
            'arxiv_id': str(ext.get('ArXiv', '') or ''),
            'abstract': item.get('abstract') or '',
            'times_cited': item.get('citationCount', ''),
            'publication_type': ', '.join(pub_types),
            'open_access': bool(oa_pdf.get('url')) if isinstance(oa_pdf, dict) else False,
            'oa_url': oa_pdf.get('url', '') if isinstance(oa_pdf, dict) else '',
        }

    def _search_bulk(self, query, max_results, deadline, status, headers):
        """Bulk search endpoint: returns up to 1000 records per request and is much
        less sensitive to the 429s that affect the per-page /paper/search endpoint."""
        papers = []
        token = None
        fields = 'title,authors,year,venue,externalIds,abstract,citationCount,url,publicationTypes,openAccessPdf'
        while len(papers) < max_results and _deadline_left(deadline) > 5:
            params = {'query': query, 'fields': fields}
            if token:
                params['token'] = token
            url = self.BULK_API_URL + '?' + urllib.parse.urlencode(params)
            data = json.loads(http_get(url, headers=headers, timeout=35, retries=2, backoff=4).decode('utf-8'))
            if status and token is None:
                try:
                    status.hit_count = int(data.get('total', 0))
                except Exception:
                    pass
            items = data.get('data', []) or []
            if not items:
                break
            for item in items:
                if len(papers) >= max_results:
                    break
                if not (item.get('title') or '').strip():
                    continue
                papers.append(self._parse_item(item))
            token = data.get('token')
            if not token:
                break
        return papers

    def _search_paged(self, query, max_results, deadline, status, headers):
        papers = []
        limit = 100
        offset = 0
        while len(papers) < min(max_results, 1000) and _deadline_left(deadline) > 5:
            params = {
                'query': query, 'limit': min(limit, max_results - len(papers)), 'offset': offset,
                'fields': 'title,authors,year,venue,externalIds,abstract,citationCount,url,publicationTypes,openAccessPdf',
            }
            url = self.API_URL + '?' + urllib.parse.urlencode(params)
            data = json.loads(http_get(url, headers=headers, timeout=20, retries=0, backoff=2).decode('utf-8'))
            if status and offset == 0:
                try:
                    status.hit_count = int(data.get('total', 0))
                except Exception:
                    pass
            items = data.get('data', []) or []
            if not items:
                break
            for item in items:
                if not (item.get('title') or '').strip():
                    continue
                papers.append(self._parse_item(item))
            offset += len(items)
            if len(items) < limit:
                break
        return papers

    def search(self, plan, max_results=1000, strict=False, deadline=None, status=None):
        query = build_source_query(plan, 'semantic_scholar')
        headers = {'Accept': 'application/json'}
        if self.api_key:
            headers['x-api-key'] = self.api_key
        bulk_err = None
        try:
            papers = self._search_bulk(query, max_results, deadline, status, headers)
            if papers:
                return papers
        except Exception as e:
            bulk_err = e
        # Fallback to the classic paged endpoint (often 429, but works with an API key
        # or when the bulk endpoint is temporarily unavailable).
        try:
            papers = self._search_paged(query, max_results, deadline, status, headers)
            if papers:
                return papers
        except Exception as e:
            if status:
                status.status = 'rate_limited' if getattr(e, 'status_code', 0) == 429 or getattr(bulk_err, 'status_code', 0) == 429 else 'error'
                status.message = str(e)[:160]
            return []
        if bulk_err and status:
            status.status = 'rate_limited' if getattr(bulk_err, 'status_code', 0) == 429 else 'error'
            status.message = str(bulk_err)[:160]
        return []


class CrossrefFetcher(BaseFetcher):
    name = 'crossref'
    API_URL = "https://api.crossref.org/works"

    def __init__(self):
        self.mailto = get_config_value('CROSSREF_MAILTO') or get_config_value('OPENALEX_EMAIL') or DEFAULT_CONTACT_EMAIL

    def search(self, plan, max_results=1000, strict=False, deadline=None, status=None):
        query = build_source_query(plan, 'crossref')
        params = {
            'query.bibliographic': query,
            'rows': 100,
            'select': 'DOI,title,author,issued,container-title,abstract,is-referenced-by-count,URL,type',
        }
        if self.mailto:
            params['mailto'] = self.mailto
        papers = []
        cursor = '*'
        while len(papers) < max_results and _deadline_left(deadline) > 5:
            params['cursor'] = cursor
            url = self.API_URL + '?' + urllib.parse.urlencode(params)
            try:
                data = json.loads(http_get(url, timeout=45, retries=2, backoff=3).decode('utf-8'))
            except FetchError as e:
                if status and not papers:
                    status.status = 'rate_limited' if e.status_code == 429 else 'error'
                    status.message = str(e)[:160]
                break
            msg = data.get('message', {})
            if status and not papers:
                try:
                    status.hit_count = int(msg.get('total-results', 0))
                except Exception:
                    pass
            items = msg.get('items', []) or []
            if not items:
                break
            for it in items:
                titles = it.get('title') or []
                title = clean_markup(titles[0]) if titles else ''
                if not title:
                    continue
                authors = []
                for a in it.get('author', []) or []:
                    name = ' '.join(x for x in (a.get('given', ''), a.get('family', '')) if x).strip()
                    if name:
                        authors.append(name)
                year = ''
                issued = it.get('issued', {}).get('date-parts', [[None]])
                try:
                    year = str(issued[0][0]) if issued and issued[0] and issued[0][0] else ''
                except Exception:
                    year = ''
                journal = ''
                ct = it.get('container-title') or []
                if ct:
                    journal = ct[0] or ''
                doi = it.get('DOI', '') or ''
                papers.append({
                    'source': 'crossref',
                    'sources': ['crossref'],
                    'title': title,
                    'authors': authors,
                    'year': year,
                    'journal': journal,
                    'url': f'https://doi.org/{doi}' if doi else (it.get('URL') or ''),
                    'doi': doi,
                    'abstract': clean_markup(it.get('abstract', '')),
                    'times_cited': it.get('is-referenced-by-count', ''),
                    'publication_type': it.get('type', ''),
                })
            cursor = msg.get('next-cursor')
            if not cursor:
                break
        return papers


class OpenAIREFetcher(BaseFetcher):
    name = 'openaire'
    API_URL = "https://api.openaire.eu/search/publications"

    @staticmethod
    def _val(node):
        if node is None:
            return ''
        if isinstance(node, str):
            return node
        if isinstance(node, list):
            return OpenAIREFetcher._val(node[0]) if node else ''
        if isinstance(node, dict):
            for k in ('$', '#text', 'value'):
                if k in node and not isinstance(node[k], (dict, list)):
                    return str(node[k])
            return ''
        return str(node)

    def search(self, plan, max_results=1000, strict=False, deadline=None, status=None):
        query = build_source_query(plan, 'openaire')
        page_size = 10

        def fetch_page(page: int, timeout: int = 15):
            params = {'keywords': query, 'format': 'json', 'size': page_size, 'page': page}
            raw = http_get(self.API_URL + '?' + urllib.parse.urlencode(params), timeout=timeout,
                           retries=1, backoff=1.5)
            return json.loads(raw)

        try:
            first = fetch_page(1)
        except Exception as e:
            if status:
                status.status = 'error'
                status.message = str(e)[:160]
            return []
        header = first.get('response', {}).get('header', {})
        total = header.get('total', {})
        total_n = 0
        try:
            total_n = int(total.get('$', 0) if isinstance(total, dict) else int(total))
        except Exception:
            total_n = 0
        if status:
            status.hit_count = total_n
        pages_total = min(int(math.ceil(min(total_n or max_results, max_results) / page_size)), 40)
        pages_data = {1: first}
        if pages_total > 1:
            with ThreadPoolExecutor(max_workers=6) as pool:
                futs = {pool.submit(fetch_page, p): p for p in range(2, pages_total + 1)}
                for fut in as_completed(futs):
                    p = futs[fut]
                    if _deadline_left(deadline) <= 5:
                        fut.cancel()
                        continue
                    try:
                        pages_data[p] = fut.result()
                    except Exception:
                        pass

        papers = []
        for p in sorted(pages_data):
            results = pages_data[p].get('response', {}).get('results', {}).get('result', []) or []
            if isinstance(results, dict):
                results = [results]
            for item in results:
                if not isinstance(item, dict):
                    continue
                md = item.get('metadata', {}).get('oaf:entity', {}).get('oaf:result', {})
                if not isinstance(md, dict):
                    continue
                title = clean_markup(self._val(md.get('title')))
                if not title:
                    continue
                authors = []
                creators = md.get('creator')
                if isinstance(creators, dict):
                    creators = [creators]
                if isinstance(creators, list):
                    for c in creators:
                        name = c.get('$') if isinstance(c, dict) else None
                        if not name and isinstance(c, dict):
                            name = c.get('@name')
                        if name:
                            authors.append(str(name).strip())
                year = ''
                date_txt = self._val(md.get('dateofacceptance'))
                m = re.search(r'(19|20)\d{2}', str(date_txt))
                if m:
                    year = m.group(0)
                journal = self._val(md.get('publisher'))
                doi = ''
                pids = md.get('pid')
                if isinstance(pids, dict):
                    pids = [pids]
                if isinstance(pids, list):
                    for pid in pids:
                        if isinstance(pid, dict) and str(pid.get('@classid', '')).lower() == 'doi':
                            doi = str(pid.get('$', '')).strip()
                            break
                abstract = clean_markup(self._val(md.get('description')))
                cited = ''
                measures = md.get('measure')
                if isinstance(measures, dict):
                    measures = [measures]
                if isinstance(measures, list):
                    for ms in measures:
                        if isinstance(ms, dict) and ms.get('@id') == 'citationCount':
                            cited = ms.get('@score', '')
                            break
                papers.append({
                    'source': 'openaire',
                    'sources': ['openaire'],
                    'title': title,
                    'authors': authors,
                    'year': year,
                    'journal': journal,
                    'url': f'https://doi.org/{doi}' if doi else '',
                    'doi': doi,
                    'abstract': abstract,
                    'times_cited': cited,
                })
        return papers


class WoSFetcher(BaseFetcher):
    name = 'wos'
    API_URL = "https://api.clarivate.com/apis/wos-starter/v1/documents"

    def __init__(self):
        self.api_key = get_config_value("WOS_API_KEY")

    def is_available(self):
        return bool(self.api_key)

    def unavailable_message(self):
        return "WOS_API_KEY not configured (~/.aut_sci_write/.env)"

    def search(self, plan, max_results=100, strict=False, deadline=None, status=None):
        if not self.api_key:
            return []
        query = build_source_query(plan, 'wos')
        params = {'q': f'TS=({query})', 'db': 'WOS', 'limit': min(max_results, 50), 'page': 1}
        url = self.API_URL + '?' + urllib.parse.urlencode(params)
        try:
            data = json.loads(http_get(url, headers={'X-ApiKey': self.api_key, 'Accept': 'application/json'},
                                       timeout=30, retries=2).decode('utf-8'))
        except FetchError as e:
            if status:
                status.status = 'error'
                status.message = str(e)[:160]
            return []
        if status:
            try:
                status.hit_count = int(data.get('metadata', {}).get('totalHits', 0) or 0)
            except Exception:
                pass
        papers = []
        for hit in data.get('hits', []) or []:
            names_raw = hit.get('names', {})
            authors = [a.get('displayName', '') for a in names_raw.get('authors', [])] if isinstance(names_raw, dict) else []
            source = hit.get('source', {}) if isinstance(hit.get('source'), dict) else {}
            journal = source.get('sourceTitle', '')
            year = str(source.get('publishYear') or source.get('publishDate', '') or '')[:4]
            identifiers = hit.get('identifiers', {}) if isinstance(hit.get('identifiers'), dict) else {}
            doi = identifiers.get('doi', '')
            uid = hit.get('uid', '')
            papers.append({
                'source': 'wos', 'sources': ['wos'],
                'title': hit.get('title', 'Unknown'), 'authors': authors, 'year': year,
                'journal': journal,
                'url': f'https://www.webofscience.com/wos/woscc/full-record/{uid}' if uid else '',
                'doi': doi, 'abstract': '', 'times_cited': hit.get('timesCited', ''),
            })
        return papers


class SpringerFetcher(BaseFetcher):
    """Springer Nature Metadata / OpenAccess API (key-based)."""

    def __init__(self, name='springer_meta'):
        self.name = name
        if name == 'springer_oa':
            self.API_URL = "https://api.springernature.com/openaccess/json"
            self.api_key = get_config_value("SPRINGER_OA_API_KEY") or get_config_value("SPRINGER_API_KEY")
        else:
            self.API_URL = "https://api.springernature.com/meta/v2/json"
            self.api_key = get_config_value("SPRINGER_API_KEY")

    def is_available(self):
        return bool(self.api_key)

    def unavailable_message(self):
        return "SPRINGER_API_KEY not configured (~/.aut_sci_write/.env)"

    def search(self, plan, max_results=100, strict=False, deadline=None, status=None):
        if not self.api_key:
            return []
        query = build_source_query(plan, self.name)
        params = {'q': f'keyword:"{query}"', 'api_key': self.api_key, 'p': min(max_results, 25), 's': 1}
        url = self.API_URL + '?' + urllib.parse.urlencode(params)
        try:
            data = json.loads(http_get(url, timeout=30, retries=2).decode('utf-8'))
        except FetchError as e:
            if status:
                status.status = 'error'
                status.message = re.sub(r'(api_key=)[^&\s]+', r'\1[REDACTED]', str(e))[:160]
            return []
        if status:
            try:
                status.hit_count = int(data.get('result', [{}])[0].get('total', 0))
            except Exception:
                pass
        papers = []
        for record in data.get('records', []) or []:
            authors = [c.get('creator', '') for c in record.get('creators', []) if c.get('creator')]
            pub_date = record.get('publicationDate', '')
            doi = record.get('doi', '')
            link = ''
            for u in record.get('url', []) or []:
                if isinstance(u, dict) and u.get('value'):
                    link = u['value']
                    break
            papers.append({
                'source': self.name, 'sources': [self.name],
                'title': record.get('title', 'Unknown'), 'authors': authors,
                'year': pub_date[:4] if pub_date else '',
                'journal': record.get('publicationName', ''),
                'url': link or (f'https://doi.org/{doi}' if doi else ''),
                'doi': doi, 'abstract': record.get('abstract', '') or '',
                'times_cited': '',
            })
        return papers


class ScopusFetcher(BaseFetcher):
    name = 'scopus'
    API_URL = "https://api.elsevier.com/content/search/scopus"

    def __init__(self):
        self.api_key = get_config_value("SCOPUS_API_KEY")
        self.insttoken = get_config_value("ELSEVIER_INSTTOKEN")

    def is_available(self):
        return bool(self.api_key)

    def unavailable_message(self):
        return "SCOPUS_API_KEY not configured (~/.aut_sci_write/.env)"

    def search(self, plan, max_results=100, strict=False, deadline=None, status=None):
        if not self.api_key:
            return []
        query = build_source_query(plan, 'scopus')
        params = {'query': f'TITLE-ABS-KEY({query})', 'count': min(max_results, 25), 'start': 0, 'sort': '-relevancy'}
        headers = {'X-ELS-APIKey': self.api_key, 'Accept': 'application/json'}
        if self.insttoken:
            headers['X-ELS-Insttoken'] = self.insttoken
        url = self.API_URL + '?' + urllib.parse.urlencode(params)
        try:
            data = json.loads(http_get(url, headers=headers, timeout=30, retries=2).decode('utf-8'))
        except FetchError as e:
            if status:
                status.status = 'error'
                status.message = re.sub(r'(apiKey|api_key)=[^&\s]+', r'\1=[REDACTED]', str(e))[:160]
            return []
        if status:
            try:
                status.hit_count = int(data.get('search-results', {}).get('opensearch:totalResults', 0))
            except Exception:
                pass
        papers = []
        for entry in data.get('search-results', {}).get('entry', []) or []:
            if entry.get('@_fa') == 'true' or 'error' in entry:
                title = entry.get('dc:title', 'Unknown')
                authors_raw = entry.get('dc:creator', '')
                authors = [authors_raw] if authors_raw else []
                cover_date = entry.get('prism:coverDate', '')
                doi = entry.get('prism:doi', '')
                link = ''
                for lk in entry.get('link', []) or []:
                    if lk.get('@ref') == 'scopus':
                        link = lk.get('@href', '')
                        break
                papers.append({
                    'source': 'scopus', 'sources': ['scopus'],
                    'title': title, 'authors': authors,
                    'year': cover_date[:4] if cover_date else '',
                    'journal': entry.get('prism:publicationName', ''),
                    'url': link or (f'https://doi.org/{doi}' if doi else ''),
                    'doi': doi, 'abstract': '', 'times_cited': entry.get('citedby-count', ''),
                })
        return papers


FETCHER_CLASSES = {
    'arxiv': ArxivFetcher,
    'pubmed': PubmedFetcher,
    'europepmc': EuropePMCFetcher,
    'openalex': OpenAlexFetcher,
    'semantic_scholar': SemanticScholarFetcher,
    'crossref': CrossrefFetcher,
    'openaire': OpenAIREFetcher,
    'wos': WoSFetcher,
    'scopus': ScopusFetcher,
    'springer_meta': lambda: SpringerFetcher('springer_meta'),
    'springer_oa': lambda: SpringerFetcher('springer_oa'),
}

ALL_SOURCES = ['pubmed', 'europepmc', 'openalex', 'semantic_scholar', 'crossref',
               'openaire', 'arxiv', 'wos', 'scopus', 'springer_meta', 'springer_oa']

# Default priority order when only some sources are reachable
DEFAULT_SOURCE_ORDER = ALL_SOURCES


def resolve_source_names(source_arg):
    if not source_arg or source_arg == 'all':
        return list(ALL_SOURCES)
    if source_arg == 'springer':
        return ['springer_meta', 'springer_oa']
    names = [s.strip() for s in source_arg.split(',') if s.strip()]
    out = []
    for n in names:
        if n == 'springer':
            out.extend(['springer_meta', 'springer_oa'])
        elif n in FETCHER_CLASSES:
            out.append(n)
        else:
            raise ValueError(f'Unknown source: {n}. Options: all, {", ".join(FETCHER_CLASSES)}')
    return out


def default_source_cap(name: str, target: int) -> int:
    # Caps scale with the requested target (large default target=1000 keeps the
    # generous recall budget; small exploratory targets stay fast).
    if name == 'pubmed':
        return max(int(target * 2.4), 120)
    if name == 'europepmc':
        return min(max(int(target * 1.1), 150), 1600)
    if name == 'openaire':
        return min(max(int(target * 1.4), 200), 2500)
    if name == 'semantic_scholar':
        return min(max(target, 100), 1000)
    return max(int(target * 1.5), 200)


def fetch_all_sources(plan: dict, source_names: list, per_source_limit,
                      strict: bool = False, deadline=None) -> tuple:
    """Run all fetchers concurrently. per_source_limit may be an int or a dict name->cap."""
    statuses = {}
    papers = []
    available_tasks = []
    for name in source_names:
        st = SourceStatus(name)
        statuses[name] = st
        try:
            fetcher = FETCHER_CLASSES[name]()
        except Exception as e:
            st.status = 'error'
            st.message = str(e)[:160]
            continue
        if not fetcher.is_available():
            st.status = 'skipped'
            st.message = fetcher.unavailable_message()
            continue
        available_tasks.append((name, fetcher))

    if not available_tasks:
        return papers, statuses

    global _ACTIVE_DEADLINE
    _ACTIVE_DEADLINE = deadline

    def _run(name, fetcher):
        st = statuses[name]
        t0 = time.time()
        _THREAD_LOCAL.deadline = deadline
        cap = per_source_limit.get(name, 1500) if isinstance(per_source_limit, dict) else per_source_limit
        try:
            res = fetcher.search(plan, max_results=cap, strict=strict,
                                 deadline=deadline, status=st)
            if st.status in ('pending',):
                st.status = 'ok'
        except Exception as e:
            res = []
            st.status = 'error'
            st.message = str(e)[:160]
        st.elapsed_s = time.time() - t0
        st.fetched = len(res)
        stamp = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        for rec in res:
            rec.setdefault('retrieved_at', stamp)
            rec.setdefault('source_id', name)
        return res

    with ThreadPoolExecutor(max_workers=min(len(available_tasks), 8)) as pool:
        futs = {pool.submit(_run, name, fetcher): name for name, fetcher in available_tasks}
        for fut in as_completed(futs):
            try:
                papers.extend(fut.result() or [])
            except Exception:
                pass
    return papers, statuses


# ---------------------------------------------------------------------------
# Deduplication & merge
# ---------------------------------------------------------------------------
def norm_doi(doi: str) -> str:
    if not doi:
        return ''
    d = str(doi).strip().lower()
    d = re.sub(r'^https?://(dx\.)?doi\.org/', '', d)
    return d.strip().strip('.')


def norm_title(title: str) -> str:
    t = prep_text(title)
    t = re.sub(r'<[^>]+>', ' ', t)
    t = re.sub(r'[^a-z0-9]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def _merge_record(dst: dict, src: dict):
    # merge sources
    for s in src.get('sources', [src.get('source', '')]):
        if s and s not in dst.setdefault('sources', []):
            dst['sources'].append(s)
    if not dst.get('source') and src.get('source'):
        dst['source'] = src['source']
    # prefer the longer abstract
    if len(src.get('abstract') or '') > len(dst.get('abstract') or ''):
        dst['abstract'] = src['abstract']
    for field in ('doi', 'journal', 'year', 'pmid', 'pmcid', 'arxiv_id', 'openalex_id',
                  's2_id', 'publication_type', 'oa_url', 'url'):
        if not dst.get(field) and src.get(field):
            dst[field] = src[field]
    if len(src.get('authors') or []) > len(dst.get('authors') or []):
        dst['authors'] = src['authors']
    # citations: keep max numeric
    def _num(v):
        try:
            return int(float(v))
        except Exception:
            return -1
    if _num(src.get('times_cited')) > _num(dst.get('times_cited')):
        dst['times_cited'] = src['times_cited']
    # keywords / mesh merge
    for kf in ('keywords', 'mesh_terms'):
        if src.get(kf):
            merged = list(dst.get(kf) or [])
            for kw in src[kf]:
                if kw not in merged:
                    merged.append(kw)
            dst[kf] = merged
    if src.get('open_access'):
        dst['open_access'] = True
        if not dst.get('oa_url') and src.get('oa_url'):
            dst['oa_url'] = src['oa_url']


def dedupe_and_merge(records: list) -> list:
    """Union-find style dedupe by DOI and normalized title."""
    parent = []

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    key_to_idx = {}
    for idx, rec in enumerate(records):
        parent.append(idx)
        keys = []
        d = norm_doi(rec.get('doi', ''))
        if d:
            keys.append('doi:' + d)
        t = norm_title(rec.get('title', ''))
        if len(t) >= 20:
            keys.append('title:' + t)
        for k in keys:
            if k in key_to_idx:
                union(key_to_idx[k], idx)
            else:
                key_to_idx[k] = idx

    groups = {}
    order = []
    for idx, rec in enumerate(records):
        root = find(idx)
        if root not in groups:
            groups[root] = dict(rec)
            groups[root]['sources'] = list(rec.get('sources', [rec.get('source', '')]))
            order.append(root)
        else:
            _merge_record(groups[root], rec)
    return [groups[r] for r in order]


# ---------------------------------------------------------------------------
# Relevance scoring
# ---------------------------------------------------------------------------
TIER_LABELS = {
    'A': 'all core concepts in title + facet match',
    'B': 'core concepts matched + facet match',
    'C': 'core concepts matched only',
    'D': 'core concepts in title only (no abstract)',
}


def score_paper(paper: dict, plan: dict, strict: bool = False):
    """Return score dict or None if the paper fails core concept coverage.

    Domain-agnostic: every core concept must occur in title/abstract/keywords;
    intent/concept facets only affect ranking, never eligibility.
    """
    title = prep_text(paper.get('title', ''))
    abstract = prep_text(paper.get('abstract', ''))
    keywords = prep_text(' '.join((paper.get('keywords') or []) + (paper.get('mesh_terms') or [])))
    has_abstract = len(abstract) >= 60

    core_groups = plan['core_groups']
    core_title = 0
    core_abstract = 0
    core_kw = 0
    for g in core_groups:
        rx = g.get('regex')
        if rx is None:
            return None
        if rx.search(title):
            core_title += 1
        elif has_abstract and rx.search(abstract):
            core_abstract += 1
        elif rx.search(keywords):
            core_kw += 1
        else:
            return None  # missing a core concept entirely

    if strict and not has_abstract:
        return None
    if not has_abstract and core_title < len(core_groups):
        # cannot verify core concepts without an abstract
        return None

    facet_hits = []
    facet_score = 0.0
    for f in plan['facet_groups']:
        rx = f['regex']
        weight = f.get('weight', 1.0)
        if rx.search(title):
            facet_hits.append(f['name'])
            facet_score += weight * 1.1
        elif has_abstract and rx.search(abstract):
            facet_hits.append(f['name'])
            facet_score += weight * 1.0
        elif rx.search(keywords):
            facet_hits.append(f['name'])
            facet_score += weight * 0.5
    facet_score *= FACET_MULTIPLIER

    core_score = 4.0 * core_title + 1.5 * core_abstract + 0.8 * core_kw
    if not has_abstract:
        core_score *= 0.75

    try:
        cited = int(float(paper.get('times_cited') or 0))
    except Exception:
        cited = 0
    cite_bonus = min(1.5, math.log1p(max(0, cited)) / 5.0)

    score = round(core_score + facet_score + cite_bonus, 3)

    if not has_abstract:
        tier = 'D'
    elif core_title == len(core_groups) and facet_score >= 0.4:
        tier = 'A'
    elif facet_score >= 0.4:
        tier = 'B'
    else:
        tier = 'C'

    return {
        'score': score,
        'tier': tier,
        'core_title': core_title,
        'core_total': len(core_groups),
        'facet_hits': facet_hits,
        'facet_score': round(facet_score, 2),
        'score_components': {
            'core': round(core_score, 2),
            'facet': round(facet_score, 2),
            'citation_bonus': round(cite_bonus, 2),
        },
        'has_abstract': has_abstract,
    }


def score_and_filter(records: list, plan: dict, strict: bool = False) -> list:
    scored = []
    for rec in records:
        s = score_paper(rec, plan, strict=strict)
        if s is None:
            continue
        rec = dict(rec)
        rec.update(s)
        if rec.get('journal'):
            metrics = get_journal_metrics(rec['journal'])
            if metrics:
                rec['journal_metrics'] = metrics
        scored.append(rec)
    scored.sort(key=lambda r: (-r['score'], -_safe_int(r.get('times_cited')),
                               -(int(r.get('year') or 0) if str(r.get('year', '')).isdigit() else 0)))
    for i, rec in enumerate(scored, 1):
        rec['rank'] = i
    return scored


def _safe_int(v):
    try:
        return int(float(v))
    except Exception:
        return 0


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
def _slug(text: str, max_len: int = 40) -> str:
    s = re.sub(r'[^A-Za-z0-9]+', '_', text).strip('_').lower()
    return (s or 'query')[:max_len]


def pipeline_stats(merged, scored, statuses, plan, target, elapsed, filters=None):
    by_source = {}
    for st in statuses.values():
        d = st.to_dict()
        d['kept'] = sum(1 for r in scored if st.name in (r.get('sources') or []))
        by_source[st.name] = d
    tiers = {}
    for r in scored:
        tiers[r['tier']] = tiers.get(r['tier'], 0) + 1
    facet_cov = {}
    for f in plan['facet_groups']:
        facet_cov[f['name']] = sum(1 for r in scored if f['name'] in (r.get('facet_hits') or []))
    years = {}
    for r in scored:
        y = str(r.get('year') or '')[:4]
        if y.isdigit():
            years[y] = years.get(y, 0) + 1
    journals = {}
    for r in scored:
        j = (r.get('journal') or '').strip()
        if j:
            journals[j] = journals.get(j, 0) + 1
    top_journals = sorted(journals.items(), key=lambda x: -x[1])[:15]
    return {
        'tool': 'sci-research',
        'version': VERSION,
        'target': target,
        'elapsed_s': round(elapsed, 1),
        'raw_records_fetched': len(merged.get('raw', [])),
        'unique_records': len(merged.get('unique', [])),
        'after_core_filter': len(scored),
        'target_met': len(scored) >= target,
        'filters': filters or {},
        'tiers': tiers,
        'facet_coverage': facet_cov,
        'year_distribution': dict(sorted(years.items())),
        'top_journals': top_journals,
        'sources': by_source,
        'plan': plan_to_dict(plan),
    }


def apply_filters(records: list, year_from=None, year_to=None, open_access: bool = False) -> list:
    """Apply optional scholarly filters (publication year range, open-access status)."""
    if not year_from and not year_to and not open_access:
        return records
    out = []
    for rec in records:
        ytxt = str(rec.get('year') or '')[:4]
        y = int(ytxt) if ytxt.isdigit() else None
        if year_from and (y is None or y < int(year_from)):
            continue
        if year_to and (y is None or y > int(year_to)):
            continue
        if open_access and not rec.get('open_access'):
            continue
        out.append(rec)
    return out


def write_outputs(scored, stats, out_dir: Path, top_n: int = 50, write_full_md: bool = False):
    from research_exports import write_all_exports
    out_dir.mkdir(parents=True, exist_ok=True)
    target_set = scored  # all kept results
    # JSON
    with open(out_dir / 'results.json', 'w', encoding='utf-8') as f:
        json.dump({'stats': stats, 'results': target_set}, f, ensure_ascii=False, indent=1)
    # CSV (standard bibliographic fields + provenance + scoring explanation)
    fields = ['rank', 'score', 'tier', 'title', 'authors', 'year', 'journal', 'doi',
              'pmid', 'pmcid', 'arxiv_id', 'url', 'sources', 'times_cited',
              'publication_type', 'open_access', 'oa_url', 'facet_hits',
              'has_abstract', 'abstract']
    with open(out_dir / 'results.csv', 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in target_set:
            w.writerow({
                'rank': r.get('rank', ''),
                'score': r.get('score', ''),
                'tier': r.get('tier', ''),
                'title': r.get('title', ''),
                'authors': '; '.join((r.get('authors') or [])[:8]),
                'year': r.get('year', ''),
                'journal': r.get('journal', ''),
                'doi': r.get('doi', ''),
                'pmid': r.get('pmid', ''),
                'pmcid': r.get('pmcid', ''),
                'arxiv_id': r.get('arxiv_id', ''),
                'url': r.get('url', ''),
                'sources': '; '.join(r.get('sources') or []),
                'times_cited': r.get('times_cited', ''),
                'publication_type': r.get('publication_type', ''),
                'open_access': 'Y' if r.get('open_access') else 'N',
                'oa_url': r.get('oa_url', ''),
                'facet_hits': '; '.join(r.get('facet_hits') or []),
                'has_abstract': 'Y' if r.get('has_abstract') else 'N',
                'abstract': (r.get('abstract') or '')[:2000],
            })
    with open(out_dir / 'stats.json', 'w', encoding='utf-8') as f:
        json.dump(stats, f, ensure_ascii=False, indent=1)

    # Standard reference-manager exports: BibTeX / RIS / CSL-JSON
    export_files = write_all_exports(target_set, out_dir)

    # Markdown
    lines = []
    plan = stats['plan']
    lines.append(f"# Sci Research Results: {plan['raw_query']}")
    lines.append("")
    lines.append(f"- Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- Translated / normalized query: `{plan['translated_query']}`")
    lines.append(f"- Core concepts: " + " AND ".join(f"**{g['name']}**" for g in plan['core_groups']))
    if plan['facet_groups']:
        lines.append(f"- Intent / ranking facets: "
                     + ', '.join(f['name'] if isinstance(f, dict) else str(f) for f in plan['facet_groups']))
    if stats.get('filters'):
        active = {k: v for k, v in stats['filters'].items() if v not in (None, False, '')}
        if active:
            lines.append(f"- Filters: {active}")
    lines.append(f"- Target: {stats['target']} | Kept (core-relevant, unique): **{stats['after_core_filter']}** | "
                 f"Target met: {'YES' if stats['target_met'] else 'NO'}")
    lines.append(f"- Elapsed: {stats['elapsed_s']} s")
    lines.append(f"- Tiers: " + ", ".join(f"{k}={v}" for k, v in sorted(stats['tiers'].items())))
    if stats['facet_coverage']:
        lines.append("- Facet coverage: " + ", ".join(f"{k}={v}" for k, v in stats['facet_coverage'].items()))
    lines.append("- Exports: `results.bib`, `results.ris`, `results.csl.json`, `results.csv`, `results.json`, `manifest.json`")
    lines.append("")
    lines.append("## Source contribution")
    lines.append("")
    lines.append("| Source | Status | Total hits | Fetched | Kept | Time (s) | Note |")
    lines.append("|---|---|---:|---:|---:|---:|---|")
    for name, s in stats['sources'].items():
        lines.append(f"| {name} | {s['status']} | {s['hit_count'] if s['hit_count'] is not None else '-'} | "
                     f"{s['fetched']} | {s['kept']} | {s['elapsed_s']} | {s['message'][:80]} |")
    lines.append("")
    lines.append("## Top journals")
    lines.append("")
    for j, n in stats['top_journals'][:10]:
        lines.append(f"- {j}: {n}")
    lines.append("")
    lines.append(f"## Top {min(top_n, len(scored))} papers")
    lines.append("")
    for r in scored[:top_n]:
        lines.append(f"### {r['rank']}. {r['title']}")
        authors = r.get('authors') or []
        lines.append(f"- **Authors:** {', '.join(authors[:3])}" + (" et al." if len(authors) > 3 else ""))
        lines.append(f"- **Year:** {r.get('year', '')} | **Journal:** {r.get('journal', '')}")
        lines.append(f"- **Score:** {r.get('score')} | **Tier:** {r.get('tier')} | "
                     f"**Facets:** {', '.join(r.get('facet_hits') or []) or '-'} | "
                     f"**Sources:** {', '.join(r.get('sources') or [])}")
        if r.get('doi'):
            lines.append(f"- **DOI:** https://doi.org/{r['doi']}")
        ids = []
        for k in ('pmid', 'pmcid', 'arxiv_id'):
            if r.get(k):
                ids.append(f"{k.upper()}: {r[k]}")
        if ids:
            lines.append("- **IDs:** " + ' | '.join(ids))
        if r.get('open_access'):
            lines.append(f"- **Open access:** yes" + (f" ({r['oa_url']})" if r.get('oa_url') else ''))
        if r.get('url'):
            lines.append(f"- **Link:** {r['url']}")
        if r.get('abstract'):
            lines.append(f"- **Abstract:** {r['abstract'][:400]}...")
        lines.append("")
    if write_full_md:
        for r in scored[top_n:]:
            lines.append(f"### {r['rank']}. {r['title']}")
            lines.append(f"- **Year:** {r.get('year', '')} | **Journal:** {r.get('journal', '')} | **Score:** {r.get('score')} | **Tier:** {r.get('tier')}")
            lines.append(f"- **Link:** {r.get('url', '')}")
            lines.append("")
    with open(out_dir / 'results.md', 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    return {'out_dir': out_dir, 'exports': export_files}


def run_search(query: str, target: int = 1000, source: str = 'all',
               per_source_limit: int = None, out_dir: str = None,
               top: int = 50, strict: bool = False, timeout: float = 420,
               write_full_md: bool = False, expand: bool = True,
               year_from: int = None, year_to: int = None,
               open_access: bool = False, auto_lexicon: bool = False,
               verbose: bool = True) -> dict:
    """End-to-end pipeline. Returns dict with plan, stats, results, out_dir."""
    from research_exports import write_manifest
    t0 = time.time()
    deadline = time.time() + timeout if timeout else None
    plan = build_query_plan(query, expansion_level=1)
    lexicon_preflight = None
    if auto_lexicon:
        try:
            import lexicon_curator
            lexicon_preflight = lexicon_curator.detect_gaps(query)
        except Exception as e:
            lexicon_preflight = {'needs_curation': False, 'error': str(e)[:160]}
    source_names = resolve_source_names(source)
    if per_source_limit is None:
        source_caps = {n: default_source_cap(n, target) for n in source_names}
    elif isinstance(per_source_limit, dict):
        source_caps = per_source_limit
    else:
        source_caps = {n: per_source_limit for n in source_names}

    if verbose:
        print(f"[sci-research v{VERSION}] Query: {query}")
        print(f"  Plan: " + " AND ".join(f"{g['name']}({len(g['query_terms'])} terms)" for g in plan['core_groups'])
              + (f" | facets: {', '.join(f['name'] for f in plan['facet_groups'])}" if plan['facet_groups'] else ""))
        if plan.get('active_domain_packs'):
            print(f"  Lexicon packs: {', '.join(plan['active_domain_packs'])}")
        if lexicon_preflight and lexicon_preflight.get('needs_curation'):
            print(f"  Lexicon preflight: missing technical terms -> {', '.join(lexicon_preflight.get('missing_technical_terms', [])[:8])}")

    raw_records, statuses = fetch_all_sources(plan, source_names, source_caps,
                                               strict=strict, deadline=deadline)
    if verbose:
        for n, st in statuses.items():
            print(f"  - {n:<16} {st.status:<12} fetched={st.fetched:<5} hits={st.hit_count} "
                  f"({st.elapsed_s:.1f}s) {st.message[:60]}")

    unique = dedupe_and_merge(raw_records)
    if year_from or year_to or open_access:
        unique = apply_filters(unique, year_from=year_from, year_to=year_to, open_access=open_access)
    scored = score_and_filter(unique, plan, strict=strict)

    stage2_used = False
    if len(scored) < target and expand and _deadline_left(deadline) > 30:
        stage2_used = True
        plan2 = build_query_plan(query, expansion_level=2)
        # only sources supporting boolean query benefit from synonym expansion
        expand_sources = [s for s in source_names if s in (
            'europepmc', 'pubmed', 'openalex', 'wos', 'scopus', 'arxiv')]
        if verbose:
            print(f"  Stage 2 expansion: only {len(scored)}/{target} kept; re-querying "
                  f"{len(expand_sources)} source(s) with extended synonyms")
        raw2, statuses2 = fetch_all_sources(plan2, expand_sources, source_caps,
                                             strict=strict, deadline=deadline)
        for n, st2 in statuses2.items():
            if n in statuses:
                st = statuses[n]
                st.fetched += st2.fetched
                st.elapsed_s += st2.elapsed_s
                if st2.status == 'error' and st.status == 'ok':
                    st.message = (st.message + ' | stage2: ' + st2.message)[:160]
            else:
                statuses[n] = st2
        raw_records = raw_records + raw2
        unique = dedupe_and_merge(raw_records)
        if year_from or year_to or open_access:
            unique = apply_filters(unique, year_from=year_from, year_to=year_to, open_access=open_access)
        scored = score_and_filter(unique, plan, strict=strict)

    elapsed = time.time() - t0
    merged_bundle = {'raw': raw_records, 'unique': unique}
    filters = {'year_from': year_from, 'year_to': year_to, 'open_access': bool(open_access)}
    stats = pipeline_stats(merged_bundle, scored, statuses, plan, target, elapsed, filters=filters)
    stats['stage2_expansion_used'] = stage2_used

    if out_dir is None:
        out_dir = Path.cwd() / 'sci_research_results' / _slug(plan['translated_query'] or query)
    else:
        out_dir = Path(out_dir)
    write_info = write_outputs(scored, stats, out_dir, top_n=top, write_full_md=write_full_md)

    manifest_meta = {
        'tool': 'sci-research',
        'version': VERSION,
        'query': query,
        'translated_query': plan['translated_query'],
        'plan': plan_to_dict(plan),
        'lexicon': {
            'active_domain_packs': plan.get('active_domain_packs', []),
            'auto_preflight': lexicon_preflight,
        },
        'parameters': {
            'target': target, 'source': source, 'strict': bool(strict),
            'timeout': timeout, 'expand': bool(expand),
            'year_from': year_from, 'year_to': year_to, 'open_access': bool(open_access),
            'top': top,
        },
        'filters': filters,
        'summary': {
            'unique_records': stats['unique_records'],
            'after_core_filter': stats['after_core_filter'],
            'target_met': stats['target_met'],
            'elapsed_s': stats['elapsed_s'],
        },
    }
    manifest_files = ['results.json', 'results.csv', 'results.md', 'stats.json',
                      'results.bib', 'results.ris', 'results.csl.json']
    write_manifest(out_dir, manifest_meta, manifest_files)

    if verbose:
        print(f"  => unique={len(unique)} | core-relevant={len(scored)} | target={target} | "
              f"{'TARGET MET' if len(scored) >= target else 'SHORT'} | {elapsed:.1f}s")
        print(f"  => outputs: {out_dir}")
        top5 = scored[:5]
        if top5:
            print("  Top 5:")
            for r in top5:
                print(f"    [{r['rank']}] ({r['score']}) {r['title'][:90]} ({r['year']})")

    return {'plan': plan, 'stats': stats, 'results': scored, 'out_dir': str(out_dir),
            'exports': write_info.get('exports', {})}


# ---------------------------------------------------------------------------
# Backward compatible markdown formatter
# ---------------------------------------------------------------------------
def format_markdown(paper: dict, index: int) -> str:
    metrics = paper.get('journal_metrics', get_journal_metrics(paper.get('journal', '')))
    status_icon = ''
    if metrics:
        if metrics.get('is_nature_science_advmat'):
            status_icon = " **Priority journal**"
        elif metrics.get('is_top_journal'):
            status_icon = " **High-impact journal**"
    source_label = (paper.get('source') or 'unknown').upper()
    lines = [
        f"### {index}. {paper['title']}{status_icon}",
        f"- **Authors:** {', '.join((paper.get('authors') or [])[:3])}" + (" et al." if len(paper.get('authors') or []) > 3 else ""),
        f"- **Year:** {paper.get('year', '')} | **Source:** {source_label}",
    ]
    if paper.get('journal'):
        lines.append(f"- **Journal:** {paper['journal']}")
    if metrics:
        lines.append(f"- **Metrics:** JCR {metrics.get('jcr_partition', 'N/A')} | IF {metrics.get('impact_factor', 'N/A')} | {metrics.get('chinese_partition', 'N/A')}")
    if paper.get('times_cited') not in ('', None):
        lines.append(f"- **Times Cited:** {paper['times_cited']}")
    lines.append(f"- **Link:** {paper.get('url', '')}")
    if paper.get('abstract'):
        lines.append(f"- **Abstract:** {paper['abstract'][:300]}...")
    return "\n".join(lines)


def dedupe_results(results: list) -> list:
    seen = set()
    out = []
    for paper in results:
        key = (paper.get('source', ''), paper.get('url', ''), paper.get('doi', ''),
               paper.get('title', '').strip().lower())
        if key in seen:
            continue
        seen.add(key)
        out.append(paper)
    return out


def main():
    configure_windows_console()
    parser = argparse.ArgumentParser(description=f'Sci Research Tool v{VERSION}')
    parser.add_argument('query', help='Search query (any language, e.g. English/Chinese/Russian/German/French)')
    parser.add_argument('--target', '--limit', dest='target', type=int, default=1000,
                        help='Target number of relevant papers to retrieve (default: 1000)')
    parser.add_argument('--source', default='all',
                        help='all | comma list: ' + ', '.join(FETCHER_CLASSES) + ' | springer')
    parser.add_argument('--source-limit', type=int, default=None,
                        help='Max records fetched per source (default: source-specific multiple of target)')
    parser.add_argument('--out-dir', default=None,
                        help='Output directory (results.json/csv/md/bib/ris/csl.json, stats.json, manifest.json)')
    parser.add_argument('--output', default=None, help='(compat) Markdown summary output path')
    parser.add_argument('--top', type=int, default=50, help='Number of entries in markdown summary')
    parser.add_argument('--full-md', action='store_true', help='Write all entries into results.md')
    parser.add_argument('--strict', action='store_true', help='Require abstract for every kept paper')
    parser.add_argument('--timeout', type=float, default=420, help='Overall time budget in seconds')
    parser.add_argument('--no-expand', action='store_true', help='Disable stage-2 synonym expansion')
    parser.add_argument('--year-from', type=int, default=None, help='Keep papers published in/after this year')
    parser.add_argument('--year-to', type=int, default=None, help='Keep papers published in/before this year')
    parser.add_argument('--open-access', action='store_true', help='Keep only open-access records')
    parser.add_argument('--auto-lexicon', action='store_true',
                        help='Run deterministic lexicon-gap preflight and report missing technical terms')
    parser.add_argument('--library', default=str(LIBRARY_PATH), help='Path to library cache JSON')
    parser.add_argument('--no-cache', action='store_true', help='Skip writing search results to library cache')
    args = parser.parse_args()

    out_dir = Path(args.out_dir) if args.out_dir else None
    res = run_search(
        args.query, target=args.target, source=args.source,
        per_source_limit=args.source_limit, out_dir=out_dir,
        top=args.top, strict=args.strict, timeout=args.timeout,
        write_full_md=args.full_md, expand=not args.no_expand,
        year_from=args.year_from, year_to=args.year_to, open_access=args.open_access,
    )

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        src_md = Path(res['out_dir']) / 'results.md'
        out_path.write_text(src_md.read_text(encoding='utf-8'), encoding='utf-8')
        print(f"Markdown summary saved to {out_path}")

    if not args.no_cache and res['results']:
        try:
            PaperLibrary(args.library).extend_papers(res['results'][:200])
        except Exception as e:
            print(f"Warning: library cache update failed: {e}")

    if not res['results']:
        print("No results found.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())