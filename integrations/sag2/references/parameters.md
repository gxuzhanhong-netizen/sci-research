# sag2-cli 参数与行为（本地构建版 v0.3.0 实测核对）

本文档对应当前技能内置的 `bin/sag2-cli`（源码提交 `9f932623f735ab691f00cfef865c0aa75a9ddea7`）。升级二进制后，先运行 `scripts/sag2 <command> --help` 核对帮助文本。

## 命令总览

| 命令 | 用途 |
|---|---|
| `build` | 将 JSONL 文件或 UTF-8 目录构建为单个 SQLite FTS5 索引 |
| `update` | 对 `build --incremental` 生成的增量索引做目录级差异更新 |
| `search` | 对单个索引执行 BM25 检索（可选 `--judge oracle` 完整循环） |
| `explore` | 找出与某个已索引文档最相关的文档（TF-IDF 余弦，最多 5 条边） |
| `read` | 按索引中记录的路径读取源文件片段，支持分页 |
| `grep` | 在索引记录的源文件内做字面量检索（非正则），支持上下文与分页 |
| `verify` | 回放仓库 golden 测试（需要 `golden/` 与可选参考脚本；日常检索不需要） |

`sag2-cli` 没有 `--version`；用 `scripts/sag2 --help` 或本文件记录溯源。

## build

```bash
scripts/sag2 build --input <jsonl|dir> --output <index> [options]
```

| 参数 | 说明 |
|---|---|
| `--input` | 必填。JSONL 文件（每行 `{"title","text","path"?,"idx"?}`）或 UTF-8 文件目录 |
| `--output` | 必填。输出索引文件；不能指向目录 |
| `--profile` | 默认 `sag2-zh-v1`（中文与英文都用它）；其他语言用 `multilingual-v1-<lang>`，支持：`ru, ar, hi, el, vi, pl, th, ja, ko, de, fr, it, es, ro, nl, sv, da, nb, pt, cs, sr, et, hu, fi, tr, mt, bg, uk, he`。不存在 `multilingual-v1-en`/`-zh`；`ja` 需启用 `lindera` 构建并配 `--dict-dir` |
| `--dict-dir` | 词典目录；非词典 profile 传入会被拒绝 |
| `--chunk-chars` | 分块目标字符数，默认 `2200`，最小 `2` |
| `--index-workers` | 索引构建工作线程数；默认机器可用并行度、上限 16；只影响吞吐与峰值内存，不改变写入行或排序 |
| `--force` | 允许向已有非 SAG2 的 SQLite 数据库追加 SAG2 表；默认拒绝且不改文件 |
| `--swap` | 先写到目标旁的临时文件再原子重命名；失败时旧索引保持完整（POSIX 可替换被占用文件） |
| `--walk-policy` | 目录输入选择器：跳过点目录，只保留已知文本/代码/配置扩展名，并应用 `.gitignore`/`.sagignore`；JSONL 输入不可用 |
| `--skip-invalid` | 目录输入时跳过不可读/非法 UTF-8 文件并计入指纹；JSONL 不可用 |
| `--chunk-profile` | 逗号分隔：`tables`、`formulas`、`bounded`、`resources`，或别名 `structured`（tables+formulas）、`all`；默认认证布局 |
| `--source-dir` | 构建 contentless 索引：只存路径与 sha256、不存 chunk 文本；JSONL 每行必须有 `path` |
| `--incremental` | 仅目录输入；构建可被 `update` 增量更新的 contentless 索引（`source_files` + `contentless_delete=1`）；不能与 `--source-dir`、`--walk-policy`、`--skip-invalid` 同用 |

要点：

- 默认构建是 materialised 索引（存储完整文档/分块文本）；`--incremental` 和 `--source-dir` 是 contentless 索引，检索/读取时必须传同一个源目录 `--source-dir`。
- 已有非 SAG2 SQLite 文件会被拒绝（退出码 3），除非用户明确要求并传 `--force`；被拒绝时原文件逐字节不变。
- 目录输入会按路径列表生成语料指纹；带 `--walk-policy` 或 `--skip-invalid` 的索引不能用 `update`，需要重建。

## search

```bash
scripts/sag2 search --index <path> --query <text> [options]
```

| 参数 | 说明 |
|---|---|
| `--index` | 必填，索引文件 |
| `--query` | 必填；一个完整问题/检索式（不要把多个独立问题硬塞成一次查询） |
| `--query-mode` | `lexical`（默认，字节认证）或 `phrase3`（可选，增加查询端短语词项，不改变索引） |
| `--judge` | 省略时仅 BM25；`oracle` 运行完整扩展—评判循环，使用内置确定性 fixture judge，不联网 |
| `--limit` | 返回候选数，默认 `10` |
| `--dict-dir` | 词典索引的词典目录 |
| `--source-dir` | contentless 索引的源目录；materialised 索引忽略该参数 |
| `--path` | 限定某个源路径或目录前缀，可重复；仅 contentless 索引 |
| `--exclude` | 按 glob 排除源路径，可重复（`*` 不跨 `/`，`**` 跨目录）；仅 contentless 索引 |
| `--with-line-columns` | 追加命中首个 span 的 1-based 行列号；文本模式为第五列，JSON 增加 `line`/`column` |
| `--json` | 输出单个紧凑 JSON：顶层 `index/profile/mode/judge/limit/hits`，命中含 `document_id/title/score/jev_score/fusion_score/path/start_char/end_char/sha256` |

说明：文本命中行形如 `<rank>\tdoc=<document_id>\tscore=<score>\t<title>`；引用时只用本次检索真实打印的 `doc=` 与标题。检索是只读操作，不会写入索引。

## explore / read / grep

```bash
scripts/sag2 explore --index <path> --document <id> [--limit <n>] [--source-dir <dir>]
scripts/sag2 read    --index <path> --path <file> [--offset <n>] [--length <n>] [--source-dir <dir>] [--json]
scripts/sag2 grep    --index <path> --query <text> [--path <p>] [--pattern <glob>] [--case-sensitive] \
                     [--context-lines <n>] [--offset <n>] [--length <n>] [--word] [--whole-line] [--json]
```

- `explore`：基于标题/标题层级加权的 TF-IDF 词项画像余弦相似度；`--limit` 默认 5 且最多 5；结果缓存到 `<index>.explore.json` 旁车文件，不改索引本体。
- `read`：`--path` 必须是索引 `source_files` 中唯一命中的文件，不能是目录前缀；`--offset` 为 Unicode 码点偏移（默认 0），`--length` 默认 2000、上限 10000；`--json` 返回 `content/has_more/next_offset/total_characters/version`。
- `grep`：`--query` 按字面量匹配（不是正则）；`--case-sensitive` 关闭默认的大小写不敏感；`--word` 等价 grep -w，`--whole-line` 等价 grep -x；`--context-lines` 默认 2；`--offset` 默认 0，`--length` 默认 50；单次响应有 2000 码点的匹配+上下文上限，`has_more`/`truncated` 指示截断。
- `read`/`grep` 依赖索引里的 `source_files` 路径映射，操作 contentless 索引（`build --incremental` 或 `build --source-dir`）时传 `--source-dir`；源文件被改动或删除后会因 sha256 校验失败而报错，而不是返回陈旧文本。

## update

```bash
scripts/sag2 update --index <inc.sqlite> --input <dir> [options]
```

- 只能用于 `build --incremental` 生成的增量索引；逐文件比较 sha256：新增分配新 id，修改在原 id 下重分块，删除移除，未变跳过，并在一个事务中更新统计与语料指纹；失败回滚，旧索引保持完整。
- `--profile`、`--chunk-chars`、`--chunk-profile` 必须与建索引时一致（profile 与 chunk profile 默认读取索引记录，不一致会报错）；`--index-workers` 只影响构建吞吐。
- 输入遍历等同不带 `--walk-policy` 的目录构建，要求所有文件可读且为合法 UTF-8；带 `--walk-policy`/`--skip-invalid` 建的索引不能 update，应重建。
- 输出会给出 `added/updated/removed/unchanged` 计数；`search` 仍必须带 `--source-dir`。

## 退出码、环境与资源

| 项 | 说明 |
|---|---|
| 退出码 `0` | 成功 |
| 退出码 `2` | `verify` 的 golden 对比失败 |
| 退出码 `3` | 用法错误、打开失败或构建失败（类型化错误，不 panic） |
| `SAG2_DICT_DIR` | 需要词典的 profile 的环境词典目录 |
| `SAG2_LOG` | `off/error/warn/info/debug/trace`；未设置/拼错按 `warn` |

资源提示（来自源码注释与实测）：

- 纯 CPU、零 GPU；构建时每个 worker 都会增加峰值内存（Peak RSS），`--index-workers` 默认取可用逻辑 CPU 数并封顶 16；内存受限时调低（如 1 或 2），代价是构建变慢。worker 超过逻辑 CPU 数通常因线程竞争而退化。
- 产物大小几乎全由 `index.sqlite`（SQLite FTS5 + SAG2 表）与语料规模决定；本机构建出的 `sag2-cli` 可执行文件约 24 MB（含 SQLite 与运行时），无网络依赖。
- `oracle` judge 是确定性 fixture，用于完整 SAG2 循环演示/测试，不代表真实大模型判断；真实部署需要实现 `Judge`/`Transport` 或走 HTTP（见 `references/rust-library.md`）。
