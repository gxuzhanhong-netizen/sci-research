# 开源同义词 / 术语扩展模型调研

用于学术检索中的同义词扩展、术语归一和跨语言映射，可选的开源资源如下（使用前请在模型卡确认最新许可证）：

| 模型/资源 | 类型 | 语言 | 许可证 | 适用场景 |
|---|---|---|---|---|
| `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | 句子向量（ONNX 可量化） | 50+ | Apache-2.0 | 已集成：多语言 OOV 回退与歧义词上下文消歧；体积小、CPU 可跑 |
| `BAAI/bge-m3` | 多语言检索向量 | 100+ | MIT | 高质量跨语言检索/相似度，但模型较大（可用量化版） |
| `sentence-transformers/LaBSE` | 双语/多语言句子向量 | 109 | Apache-2.0 | 跨语言术语对齐与召回，模型约 1.8 GB |
| `ConceptNet Numberbatch` | 多语言词向量（带同义/反义知识图谱） | 多语言 | CC BY-SA 4.0 | 词级同义词扩展，适合与受控词表组合 |
| fastText (`cc.en.300`, `cc.zh.300`) / gensim Word2Vec/FastText | 词向量（subword） | 157/多语言 | 代码 MIT；预训练向量 CC BY-SA 3.0 | 词级近邻扩展、缩写/词形变体；可用领域语料自行训练 |
| `allenai/specter2` | 学术论文句子向量 | 英文 | Apache-2.0 | 论文/摘要级相似度与相关工作扩展 |
| `microsoft/BiomedNLP-PubMedBERT-base-uncased-abstract-fulltext` | 生物医学 BERT | 英文 | MIT（以模型卡为准） | 生物医学/环境健康术语相似度（需句向量适配） |
| Princeton WordNet / Open Multilingual WordNet | 同义词集（非向量） | 英/多语言 | WordNet / CC BY 3.0 | 高精度同义词替换，适合作为向量扩展的过滤器 |

## 建议

1. **词级同义词扩展**：优先用 `ConceptNet Numberbatch` 或领域语料训练的 fastText/Word2Vec 取 top-k 近邻，再加阈值与学科过滤，避免把近邻噪声当同义词。
2. **跨语言 / 句级语义**：继续使用已集成的 `paraphrase-multilingual-MiniLM-L12-v2`；若追求更强多语言召回可换 `bge-m3`（注意内存和推理时间）。
3. **不要直接自动扩展所有词**：先用离线评测集（如 `benchmarks/cases.json`）测 P@100/P@1000 和核心相关率，再决定是否启用扩展；否则容易引入主题漂移。
4. 任何新增模型文件保持不入 Git，按 `multilingual/INSTALL.md` 的方式本地下载/量化。
