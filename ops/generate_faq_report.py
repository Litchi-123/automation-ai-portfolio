"""Generate DuckDB SQL status breakdown CSV and 1-page FAQ/SOP doc from the 47 personal sync runs."""
import csv
from pathlib import Path
import duckdb
from ops.analysis import GUIDE, analyze
from ops.events import DATA_PATH

ROOT = Path(__file__).resolve().parent.parent
OUT_CSV = ROOT / 'results' / 'ops_feedback_summary.csv'
OUT_MD = ROOT / 'ops' / 'FAQ_AND_SOP.md'


def generate():
    summary = analyze(DATA_PATH)
    with duckdb.connect(':memory:') as db:
        rows = db.execute("""
            SELECT status,
                   count(*) AS runs,
                   round(count(*) * 100.0 / sum(count(*)) OVER (), 1) AS pct
            FROM read_csv(?, header = true, columns = {
                'date':'VARCHAR', 'run':'INTEGER', 'exported':'INTEGER', 'notes':'INTEGER', 'status':'VARCHAR'
            })
            GROUP BY status
            ORDER BY runs DESC, status ASC
        """, [str(DATA_PATH)]).fetchall()

    fieldnames = ['状态代码', '中文状态', '执行次数', '占比(%)', '建议界面提示', '排查与验收条件']
    with OUT_CSV.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for status, runs, pct in rows:
            label, tip, check = GUIDE.get(status, (status, '-', '-'))
            w.writerow({
                '状态代码': status, '中文状态': label, '执行次数': runs,
                '占比(%)': pct, '建议界面提示': tip, '排查与验收条件': check,
            })

    total_runs = sum(r[1] for r in rows)
    md_lines = [
        '# 个人知识库同步流程 FAQ 与排查 SOP',
        '',
        '> **数据口径声明**：本文档基于个人 Obsidian -> NotebookLM 导出脚本的 **47 次脱敏执行日志**（`ops/data/events.csv`），由 `ops/generate_faq_report.py` 通过 DuckDB SQL 自动统计生成，非线上多用户产品数据。',
        '',
        '## 1. 47 次执行状态分布（DuckDB SQL 统计）',
        '',
        f"- **总执行次数**：{total_runs} 次 | **本地导出成功**：{summary['export_count']} 次 | **新增上传成功**：{summary['upload_count']} 次 | **多次执行日期**：{summary['multiple_days']} 天 | **同日重复导出**：{summary['repeat_exports']} 次",
        '',
        '| 状态代码 | 中文状态 | 次数 | 占比 | 建议用户提示 | 验收条件 |',
        '| --- | --- | ---: | ---: | --- | --- |',
    ]
    for status, runs, pct in rows:
        label, tip, check = GUIDE.get(status, (status, '-', '-'))
        md_lines.append(f'| `{status}` | {label} | {runs} | {pct}% | {tip} | {check} |')

    md_lines += [
        '',
        '完整 CSV 报表见 [`results/ops_feedback_summary.csv`](../results/ops_feedback_summary.csv)。',
        '',
        '## 2. 高频问题 FAQ（按出现频次排序）',
        '',
        '### Q1：为什么提示“导出成功”，但 NotebookLM 里没有看到新文件？（`browser_disconnected`，32 次，68.1%）',
        '- **原因**：本地 Markdown 打包已完成，但执行时浏览器未连接或未登录，流程自动跳过上传步骤。',
        '- **处理 SOP**：1) 确认本地导出目录已生成最新文件；2) 打开并登录浏览器会话；3) 仅执行“重新上传”步骤，无需重复导出。',
        '',
        '### Q2：上传返回失败怎么办？需要重新导出笔记吗？（`upload_failed`，10 次，21.3%）',
        '- **原因**：网络抖动或页面状态异常导致上传接口报错，本地文件通常已完整生成。',
        '- **处理 SOP**：1) 保留已有导出包；2) 查看失败日志中的具体报错；3) 直接重试上传并核对返回状态，避免同日重复导出。',
        '',
        '### Q3：提示“同名跳过”是否意味着云端已经是最新版本？（`duplicate_skipped`，1 次，2.1%）',
        '- **原因**：云端已存在同名来源，脚本为避免重复创建而跳过。',
        '- **处理 SOP**：核对本地文件修改时间与云端版本是否一致；若同日修改过内容，需先覆盖或重命名后再上传，且“跳过”不计入新增上传数。',
        '',
        '### Q4：日志里看不到上传结束记录，或只有开始记录怎么办？（`upload_outcome_missing` / `incomplete`，各 1 次）',
        '- **原因**：进程中断或脚本未写入结构化终态事件。',
        '- **处理 SOP**：绝不默认按“成功”统计；检查本地文件是否存在及云端是否已入库，并在脚本中补齐结构化结束日志。',
        '',
        '## 3. 核心体验改进建议',
        '',
        '- **拆清两段式状态提示**：界面与日志必须明确区分 **“本地已产出”** 与 **“云端已更新”**，避免用户误以为导出成功即同步完成。',
        '- **复跑命令**：`python -m ops.generate_faq_report` 与 `pytest ops/ -v`',
    ]
    OUT_MD.write_text('\n'.join(md_lines) + '\n', encoding='utf-8')
    print(f'Generated {OUT_CSV.name} ({len(rows)} statuses, {total_runs} runs) and {OUT_MD.name}')


if __name__ == '__main__':
    generate()
