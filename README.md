# 自动化与 AI 实测项目

本仓库包含四个可复现模块：中文笔记混合检索、MCP 只读工具与调用审计、控制系统阶跃响应回归测试，以及基于 DuckDB 的同步日志分析。

## 模块

| 目录 / 文件 | 内容 |
| --- | --- |
| `retrieval/` | BM25、BGE 向量、加权排序融合与交叉编码重排。48 条带来源笔记，64 道合成短问。 |
| `tools_mcp.py`、`test_tools.py` | 3 个只读 MCP 工具（`search_notes`、`compare_step`、`sync_overview`），Pydantic 输入校验，JSONL 调用审计。 |
| `control_lab/` | 阶跃响应原版与修订版，对照 python-control。40 组算例、117,040 个采样点。 |
| `ops/` | 47 次脱敏执行记录的状态归类、DuckDB 日聚合、FAQ 与排查说明。 |
| `results/` | 指标、逐题记录、算例结果、调用审计与状态报表。 |
| `verify_all.py` | 一键执行上游校验、报表生成和全部 pytest。 |

## 复现

建议使用 Python 3.13，并确保 Node.js 可从终端运行。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -X utf8 verify_all.py
```

`verify_all.py` 依次运行：

1. `check_upstream.py`：rank_bm25、DuckDB 窗口函数和 python-control 的独立基准。
2. `python -m control_lab.export_case_report`：生成 40 组算例分类表与缺陷记录。
3. `python -m ops.generate_faq_report`：用 DuckDB 汇总同步状态并生成 FAQ。
4. `python -m pytest -v`：全量回归。

检索模型不包含在仓库中。需要交互检索时，先下载固定版本的本地模型：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m retrieval.encoder --prepare
.\.venv\Scripts\python.exe -X utf8 -m retrieval.evaluate
```

`build.py` 复算并写出 `results/` 中的 CSV 与 `metrics.json`。MCP 服务用 `tools_mcp.py` 以 stdio 启动。

## 实测记录

### 阶跃响应

40 组连续时间、单输入单输出算例共 117,040 点。每组比较整个时间网格，最大绝对误差阈值为 10⁻⁶。原版通过 21 组，修订后通过 40 组，最大全程误差约 4.07×10⁻¹⁰。在 C02 与 C03 中，理论上相同的传递函数在旧版 t=4 s 分别输出 0.499832 和 0.999665，修订结果都为 0.999665。

[分组、根因和验收方法](control_lab/README.md) · [缺陷记录与用例分类](control_lab/BUG_REPORT_AND_CASES.md) · [逐组 CSV](results/control.csv)

### 笔记检索

48 条带来源笔记用中文二元分词做 BM25 检索，用 BGE 得到向量，通过加权 RRF 融合，再用交叉编码器对前五个候选重排。Fusion 中关键词权重为 0.75，语义权重为 0.25。使用 32 道开发题和 60 道长诊断题选择参数，随后用 64 道不同表述的合成短问检查同一批笔记。

| 指标 | 融合排序及向量阈值 | 重排及重排分数阈值 |
| --- | ---: | ---: |
| 阈值前首位命中 | 44 / 48 | 45 / 48 |
| 应用阈值后前三条含目标 | 43 / 48 | 44 / 48 |
| 资料不足时正确拦截 | 9 / 16 | 14 / 16 |
| 有目标原文却被误拦 | 5 / 48 | 4 / 48 |

[逐题 CSV](results/queries.csv) · [笔记及来源](retrieval/notes/) · [实际配置](retrieval/settings.json)

### 同步分析

从 2026 年 11 月 14 日至 12 月 25 日的记录提取 47 次执行，确认 46 次完成本地导出。六类状态包括浏览器未就绪 32 次、上传返回失败 10 次、新增上传 2 次、同名跳过 1 次、缺少上传终态 1 次和未见导出完成 1 次。DuckDB 使用 `lag` 与 `row_number` 核对当日相邻状态和最后一次执行。

[口径与复算方法](ops/README.md) · [FAQ](ops/FAQ_AND_SOP.md) · [脱敏记录](ops/data/events.csv) · [逐日 CSV](results/daily.csv)

### MCP 工具

本地 stdio 客户端调用 `search_notes`、`compare_step` 和 `sync_overview`。输入由 Pydantic 字段约束校验，调用写入 `results/mcp_audit.jsonl`。

## 依赖参考

| 项目 | 用途 |
| --- | --- |
| [python-control](https://github.com/python-control/python-control) | C01 用质量、阻尼和刚度建立独立参考。 |
| [rank_bm25](https://github.com/dorianbrown/rank_bm25) | `check_upstream.py` 复验 `windy London` 查询分数。 |
| [BGE 中文向量模型](https://huggingface.co/BAAI/bge-small-zh-v1.5) · [重排模型](https://huggingface.co/BAAI/bge-reranker-base) | 固定版本量化模型，通过 ONNX Runtime 在 CPU 推理。 |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | 本地 stdio 服务和客户端。 |
| [DuckDB](https://github.com/duckdb/duckdb) | 从脱敏 CSV 复算日指标。 |
