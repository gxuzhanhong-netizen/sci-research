# SCI Research Beta 基准测试报告

- 生成时间（UTC）：2026-12-31T20:56:39Z
- 基线：`sci-research` v4.0.0
- 候选：`sci-research-beta` v4.1.0-beta.1
- 总体结论：**通过**

## 结果总览

| 检查项 | 结果 | 关键指标 |
|---|---|---|
| v4 核心文件一致性 | PASS | 54/54 个文件 SHA-256 完全一致 |
| 查询规划一致性（10 个基准用例） | PASS | 10/10 输出完全一致；beta 1.947s |
| 引用预算规划一致性 | PASS | 20 组 genre×cites 输出完全一致 |
| 文献库导出（BibTeX/RIS/CSL） | PASS | 3 种格式摘要一致=True |
| 离线测试套件 | PASS | 基线 32 项 / 5.952s（OK）；beta 36 项 / 8.426s（OK） |
| PDF 提取（文本/表格/无文本拦截） | PASS | 文本元素 2，表格 1 个，空白扫描件被拦截=True |
| SAG2 多跳 fixture | PASS | hop1=True hop2=True explore=True read=True |
| SAG2 真实文献库规模测试 | PASS | 2773 条记录，建索引 1.589s，索引 8.95 MB，中位检索 [0.104, 0.103, 0.099] s，update=OK |

## 详细数据

### PDF 提取

- `text`: rc=0, ok=True, text_elements=2, tables=0, md_chars=143, time=0.931s
- `table`: rc=0, ok=True, text_elements=18, tables=1, md_chars=261, time=0.939s
- `blank`: rc=1, ok=False, text_elements=0, tables=0, md_chars=0, time=0.86s
- `sample_pdf`: rc=0, ok=True, text_elements=20, tables=0, md_chars=513, time=1.002s, pages=2

### SAG2 真实文献库（fuelcell/demo 语料）

- 导出：2773 篇，0.403s（rc=0）
- 建索引：1.589s，索引 8.95 MB，documents=2773, chunks=6049
- 检索延迟中位数（3 次）：[0.104, 0.103, 0.099] s；命中数：[10, 10, 10]
- 读取首条命中：ok=True；增量 update：rc=0，新文档可检索=True，耗时 0.511s

### 测试套件

- 基线：----------------------------------------------------------------------
Ran 32 tests in 5.191s

OK
- 候选：----------------------------------------------------------------------
Ran 36 tests in 7.461s

OK
