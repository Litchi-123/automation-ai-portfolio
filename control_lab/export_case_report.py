"""Generate QA case categorization CSV and structured Defect Report from results/control.csv."""
from collections import defaultdict
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTROL_CSV = ROOT / 'results' / 'control.csv'
OUT_CSV = ROOT / 'results' / 'control_case_categories.csv'
OUT_MD = ROOT / 'control_lab' / 'BUG_REPORT_AND_CASES.md'


def generate():
    with CONTROL_CSV.open('r', encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))

    fieldnames = [
        '用例编号', '测试类别', '用例名称', '分子系数', '分母系数',
        '采样点数', '旧版通过', '旧版最大误差', '新版通过', '新版最大误差',
    ]
    with OUT_CSV.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({
                '用例编号': r['id'], '测试类别': r['group'], '用例名称': r['name'],
                '分子系数': r['num'], '分母系数': r['den'], '采样点数': r['samples'],
                '旧版通过': r['legacy_ok'], '旧版最大误差': r['legacy_error'] or '缺失(点数不足)',
                '新版通过': r['ok'], '新版最大误差': r['error'],
            })

    by_group = defaultdict(list)
    for r in rows:
        by_group[r['group']].append(r)

    total = len(rows)
    total_pts = sum(int(r['samples']) for r in rows)
    legacy_pass = sum(1 for r in rows if r['legacy_ok'] == 'True')
    new_pass = sum(1 for r in rows if r['ok'] == 'True')
    worst_new = max(float(r['error']) for r in rows)
    by_id = {r['id']: r for r in rows}
    c02, c03 = by_id['C02'], by_id['C03']
    direct = by_group['直接通路']
    static = [by_id['C39'], by_id['C40']]

    def result(group):
        passed = sum(r['ok'] == 'True' for r in group)
        worst = max(float(r['error']) for r in group)
        return f"通过 {passed}/{len(group)} 组，最大绝对误差约为 `{worst:.3g}`。"

    lines = [
        '# 控制系统阶跃响应回归测试：缺陷报告与用例分类表',
        '',
        '本表根据 [逐组结果](../results/control.csv) 生成。回归脚本按原版与修订版分别计算误差，分类脚本读取已导出的结果表。',
        '',
        '## 1. 回归总览',
        '',
        f'- **用例总数**：{total} 组（共 {total_pts:,} 个采样点，判定标准：整条曲线最大绝对误差 <= 10^-6）',
        '- **独立参考基准**：`python-control`（状态空间 / 传递函数参考解）',
        f'- **旧版通过数**：{legacy_pass}/{total}',
        f'- **修订版通过数**：{new_pass}/{total}，最大绝对误差 `{worst_new:.2e}`',
        '',
        f'## 2. {total} 组用例分类统计',
        '',
        '| 测试类别 | 用例数 | 采样点数 | 旧版通过 | 修订版通过 | 典型编号 |',
        '| --- | ---: | ---: | ---: | ---: | --- |',
    ]
    for grp, items in by_group.items():
        pts = sum(int(x['samples']) for x in items)
        lp = sum(1 for x in items if x['legacy_ok'] == 'True')
        np_ = sum(1 for x in items if x['ok'] == 'True')
        ids = f"{items[0]['id']}-{items[-1]['id']}" if len(items) > 1 else items[0]['id']
        lines.append(f'| {grp} | {len(items)} | {pts:,} | {lp}/{len(items)} | {np_}/{len(items)} | {ids} |')

    lines += [
        '',
        f'完整 {total} 组明细见 [`results/control_case_categories.csv`](../results/control_case_categories.csv)。',
        '',
        '## 3. 缺陷复现与回归记录',
        '',
        '### BUG-01：分子与分母归一化不一致导致幅值偏差',
        '- **复现用例**：`C02`（`[1]/[0.5, 1]`）与 `C03`（`[2]/[1, 2]`），数学上完全等价。',
        f"- **旧版实际表现**：`C02` 4 秒末值为 `{float(c02['old_final']):.6f}`，`C03` 4 秒末值为 `{float(c03['old_final']):.6f}`，C02 的输出约为 C03 的一半。仅比较相对误差带下的调节时间可能遗漏该偏差。",
        '- **根因**：旧版先将分母首项归一为 1，随后用这个 1 去除分子，导致分子的缩放遗漏。',
        f"- **修复与回归结果**：归一化系数后，`C02` 末值为 `{float(c02['new_final']):.6f}`，`C03` 末值为 `{float(c03['new_final']):.6f}`，与解析解 1−exp(−2t) 相符。相对参考曲线的最大绝对误差分别为 `{float(c02['error']):.2e}` 与 `{float(c03['error']):.2e}`。",
        '',
        '### BUG-02：同阶分子系统缺失直接通路（D 项）',
        '- **复现用例**：`C29`（一阶同阶）、`C30`（二阶同阶）、`C31`（全通环节）、`C32`（等价常数）。',
        f"- **旧版实际表现**：{sum(r['legacy_ok'] == 'False' for r in direct)}/{len(direct)} 组未通过。以 C29 为例，零初始状态下 t=0⁺ 的期望输出为 {float(by_id['C29']['initial']):g}，旧版未保留直接通路。",
        '- **根因**：旧版仅处理严格真分式（分子阶次 < 分母阶次），未分离直接传递项 `D = b_n / a_n`。',
        '- **修复与回归结果**：取最高次系数比作为 D，将各低阶输出系数调整为 bᵢ−D·aᵢ，并在输出时加入 D。' + result(direct),
        '',
        '### BUG-03：零阶分母（静态增益）仅输出单点而非完整时间网格',
        '- **复现用例**：`C39`（静态增益 `[3]/[2]`）、`C40`（负静态增益 `[-1]/[2]`）。',
        f"- **旧版实际表现**：只返回零时刻单点。C39 和 C40 各需 {int(static[0]['samples']):,} 个采样点，旧版因长度不符记为失败。",
        '- **根因**：零阶状态空间分支直接返回单值，未按采样网格输出常数响应序列。',
        '- **修复与回归结果**：在完整时间网格输出常数响应。' + result(static),
        '',
        '## 4. 复跑命令',
        '',
        '```bash',
        'python -m control_lab.regression',
        'python -m pytest -q control_lab',
        '```',
        '',
        '在根目录准备好检索模型后，运行 `python build.py` 刷新实验数据，再运行 `python -m control_lab.export_case_report` 生成本报告。',
        '本次对照使用完整时间序列。异常系数、非法步长和最后一个非整步间隔由 pytest 另行检查。',
        '',
        '[计算方法](README.md) · [旧版实现](legacy.cjs) · [修订版](step.cjs)',
    ]
    OUT_MD.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'Generated {OUT_CSV.name} ({total} cases) and {OUT_MD.name}')


if __name__ == '__main__':
    generate()
