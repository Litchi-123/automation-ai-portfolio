# 自动化与 AI 实验项目

四个模块围绕同一组学习资料和个人工具记录展开。控制系统模块对照两版阶跃响应，检索模块返回带来源的笔记片段，日志模块核对导出与上传状态。三个模块的查询和计算能力通过本地 MCP 工具调用。

## 模块与结果

| 模块 | 验证内容 | 随附样本结果 |
| --- | --- | --- |
| [控制系统](control_lab/README.md) | 在同一时间网格对照 JavaScript 与 python-control | 40 组算例，21/40 → 40/40 |
| [中文笔记检索](retrieval/README.md) | 48 条笔记、64 道合成短问 | 拦截前首位命中 44/48 → 45/48，正确拦截 9/16 → 14/16 |
| [MCP 工具](tools_mcp.py) | stdio 客户端、参数校验与执行日志 | 9 次请求，3 次在校验阶段被拒，6 条执行记录 |
| [同步分析](ops/README.md) | 个人日志、DuckDB 日聚合与状态核对 | 47 次执行，46 次有本地导出完成记录 |

[实验汇总](results/metrics.json) · [逐组结果](results/control.csv) · [逐题结果](results/queries.csv) · [同步日表](results/daily.csv)

## 快速开始

在项目根目录使用 PowerShell。建议使用 Python 3.13，确保终端可以运行 Node.js 18 或更高版本。安装依赖和首次获取模型需要联网。

```powershell
py -3.13 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py -X utf8 -m retrieval.encoder --prepare
& $py -X utf8 verify_all.py
```

准备脚本将两个固定版本的量化 ONNX 模型和分词器下载到 `.model/`，共约 321 MB。完整评测和 MCP 检索测试都需要这些文件。模型准备完成后可在本机 CPU 上离线复算。

`verify_all.py` 先检查上游示例，再运行 `build.py` 刷新控制、同步、检索结果及汇总表。随后核对短问指标和误例编号，重建控制缺陷报告与同步报表，最后执行 pytest。固定样本的预期结果用于发现行为变化，改动语料或配置后请通过逐题表分析差异。

### 分项运行

沿用上述 PowerShell 窗口中的 `$py`。只看控制或同步模块时，安装 Python 依赖后即可执行前三条命令。

```powershell
& $py -X utf8 -m control_lab.regression
& $py -X utf8 -m ops.analysis
& $py -X utf8 -m pytest -q control_lab ops
& $py -X utf8 -m retrieval.evaluate
& $py -X utf8 -m pytest -q
```

`build.py` 更新 `results/control.csv`、`queries.csv`、`daily.csv` 和 `metrics.json`。分类表与 FAQ 分别由 `python -m control_lab.export_case_report` 和 `python -m ops.generate_faq_report` 生成。随附审计样本独立保存。

## 结果解读

### 两种写法为什么得到不同的阶跃响应？

C02 与 C03 表示同一传递函数。旧版先对分母归一化，再用已经变为 1 的首项处理分子。第 4 秒的输出分别为 0.499832、0.999665。修订后两者均为 0.999665。40 组算例覆盖 117,040 个参考采样点，按各组全曲线最大绝对误差 ≤ 10⁻⁶ 判定，修订版最大误差约 4.07×10⁻¹⁰。

[缺陷复现与用例分类](control_lab/BUG_REPORT_AND_CASES.md) · [逐组分类表](results/control_case_categories.csv)

### 排名与最终返回有什么差异？

| 指标 | 融合排序＋向量阈值 | 重排＋重排分数阈值 |
| --- | ---: | ---: |
| 拦截前首位命中 | 44/48 | 45/48 |
| 拦截前前三命中 | 48/48 | 47/48 |
| 实际返回首位命中 | 40/48 | 43/48 |
| 实际返回前三含目标 | 43/48 | 44/48 |
| 资料不足时正确拦截 | 9/16 | 14/16 |
| 存在目标却被误拦 | 5/48 | 4/48 |

两套方案的排序方式和拦截规则同时变化。重排后 S43 的目标从第二位退至第五位，S55 与 S58 的目标升至首位却被拦截。短问由 AI 辅助编写，和调参数据共享笔记与问题意图。结果反映这批样本上的差异。

[参数选择与误例](retrieval/README.md) · [配置](retrieval/settings.json) · [笔记来源](retrieval/notes/)

### MCP 工具与审计

在客户端中指定虚拟环境的 Python 解释器，启动参数为 `-X utf8` 和 `tools_mcp.py` 的绝对路径，传输方式为 stdio。三个工具只读取业务样本或执行复算。

| 工具 | 输入 | 返回 |
| --- | --- | --- |
| `search_notes` | 1–200 字符，须有有效关键词 | 查询、是否拦截、至多 3 条原文 |
| `compare_step` | C01–C40 | 指定算例及两版误差、通过状态 |
| `sync_overview` | 无 | 执行、导出、上传和异常状态汇总 |

[协议测试](test_tools.py)中，空查询、C00 和 C41 在调用工具函数前被 Pydantic 拦截。进入工具的 6 次执行包含 2 次检索、3 次复算、1 次同步统计。资料不足可以是一次正常执行，业务判断见 `summary.rejected`。

[固定审计样本](results/mcp_audit.jsonl)来自合成测试请求。运行日志默认写入 `.runtime/mcp_audit.jsonl`，查询参数只保存字符数，错误仅保存异常类型。环境变量 `MCP_AUDIT_LOG` 可指定其他路径或设为 `off`。pytest 使用独立临时文件。

### 本地导出与云端同步

个人工具在 2026-11-14 至 2026-12-25 共执行 47 次，其中 46 次完成本地导出。32 次因浏览器未就绪跳过上传，10 次上传返回失败，2 次收到新增上传成功事件，其余为同名跳过、缺少上传终态或缺少导出完成记录，各 1 次。日志中的成功事件只说明脚本收到了成功返回。

[脱敏事件](ops/data/events.csv) · [统计口径](ops/README.md) · [FAQ 与排查指引](ops/FAQ_AND_SOP.md)

## 依赖与来源

| 依赖 | 用途 |
| --- | --- |
| [python-control 0.10.2](https://github.com/python-control/python-control/blob/0.10.2/examples/secord-matlab.py) | 质量、阻尼、弹簧参考算例及阶跃响应 |
| [rank_bm25](https://github.com/dorianbrown/rank_bm25) | 关键词排序，独立样例见 [check_upstream.py](check_upstream.py) |
| [BGE 中文向量](https://huggingface.co/BAAI/bge-small-zh-v1.5) · [BGE 重排](https://huggingface.co/BAAI/bge-reranker-base) | 使用 Xenova 发布的量化资源，版本与下载路径见 [encoder.py](retrieval/encoder.py) |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | stdio 服务、客户端与参数校验 |
| [DuckDB](https://github.com/duckdb/duckdb) | 读取脱敏数据，按日期聚合及核对执行顺序 |

项目使用个人学习材料与脱敏执行样本。新增代码、合成题和验证流程的设计与实现使用了 AI 辅助。
