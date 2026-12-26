"""Generate DuckDB SQL status breakdown CSV and FAQ/SOP from the bundled execution records."""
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
        '# 个人知识库同步｜状态报表与排查指引',
        '',
        f"样本来自个人 Obsidian 至 NotebookLM 同步工具，覆盖 {summary['first_date']} 至 {summary['last_date']}。"
        f"共 {total_runs} 次执行，{summary['export_count']} 次有本地导出完成记录，"
        f"{summary['upload_count']} 次收到新增上传成功返回。",
        '',
        f"{summary['multiple_days']} 个日期有多次执行。按每天首次成功导出计，"
        f"另有 {summary['repeat_exports']} 次同日追加导出，文件内容可能已变化。",
        '',
        '## 执行状态',
        '',
        '每次执行只计一个状态，占比以全部执行次数为分母。提示和验收条件是设计建议。',
        '',
        '| 状态 | 次数 | 占比 | 建议提示 | 验收条件 |',
        '| --- | ---: | ---: | --- | --- |',
    ]
    for status, runs, pct in rows:
        label, tip, check = GUIDE[status]
        md_lines.append(f'| {label} | {runs} | {pct}% | {tip} | {check} |')

    md_lines += [
        '',
        '[脱敏事件表](data/events.csv) · [含状态代码的汇总表](../results/ops_feedback_summary.csv)',
        '',
        '## 基于日志场景整理的 FAQ 与排查步骤',
        '',
        '### 本地文件已生成，为什么云端没有新来源？',
        '',
        '若日志显示 Edge 调试端口未开启，自动上传会跳过。先核对本地文件，再检查浏览器连接和云端来源。'
        '区分连接未就绪与主动选择仅导出到本地。',
        '',
        '### 上传返回失败，是否要重新导出？',
        '',
        '保留已有文件并查看该次执行的具体报错。先核对云端是否已存在目标版本，再决定是否重试。'
        '若工具支持独立上传，可复用已确认完整的文件。脱敏状态仅能确认失败发生在哪一步。',
        '',
        '### 同名跳过能证明云端内容已更新吗？',
        '',
        '同名只表示命中了名称检查。核对本地和云端的版本、时间及内容，确认差异后再按工具支持的方式处理。',
        '',
        '### 只有开始事件，或者没有上传终态，应该如何记录？',
        '',
        '仅有开始事件时先查任务是否仍在运行及本地文件是否存在。导出已完成但上传结果缺失时，'
        '保留本地完成状态，将云端标为待核实。可继续核查任务中断或日志缺行的可能性。',
        '',
        '## 验收建议',
        '',
        '分开展示本地文件和云端来源的状态。只在明确收到新增上传成功事件时计入新增，'
        '同名跳过、上传跳过和结果待核实分别显示。',
        '',
        '从项目根目录运行 `python -m ops.generate_faq_report` 刷新报表，运行 `python -m pytest -q ops` 核对统计逻辑。',
    ]
    OUT_MD.write_text('\n'.join(md_lines) + '\n', encoding='utf-8')
    print(f'Generated {OUT_CSV.name} ({len(rows)} statuses, {total_runs} runs) and {OUT_MD.name}')


if __name__ == '__main__':
    generate()
