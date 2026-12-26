"""Cross-check the daily SQL rollup against the event parser and produce product notes."""
import json
from pathlib import Path

import duckdb

from .events import DATA_PATH, load_events, summarize


# Each entry is a plain-language UI label, a user action and a reproducible acceptance check.
GUIDE = {
    'browser_disconnected': ('浏览器未就绪', '本地文件已生成。连接浏览器后再核对云端来源。',
                             '分别展示本地导出完成与上传已跳过，允许核对本地产物。'),
    'upload_failed': ('上传返回失败', '先保留导出文件，查看错误后再上传。',
                      '若工具支持单独上传，可复用已有文件。重试后检查返回状态。'),
    'upload_success': ('新增上传成功', '本次新增上传已返回成功，可在云端确认内容。',
                       '只在明确出现新增上传成功事件时增加计数。'),
    'duplicate_skipped': ('同名跳过', '云端已有同名来源，请先核实是否为最新内容。',
                          '同日两次导出内容不同时，提示核对版本，跳过上传不计为新增。'),
    'upload_outcome_missing': ('缺少上传终态', '已有本地文件，云端结果需要核实。',
                               '写入结构化结束事件，缺少记录时将状态标为待核实。'),
    'local_export_only': ('仅本地模式', '已按设置跳过云端上传。', '明确区分主动离线与浏览器未就绪。'),
    'incomplete': ('无导出完成记录', '检查是否生成实际文件，避免把启动记作完成。',
                   '只出现开始事件时归入待查，不计入完成导出。'),
}


def analyze(source=DATA_PATH):
    events = load_events(source)
    totals = summarize(events)
    query = Path(__file__).with_name('cohorts.sql').read_text(encoding='utf-8')
    with duckdb.connect(':memory:') as db:
        cursor = db.execute(query, [str(source)])
        fields = [f[0] for f in cursor.description]
        days = [dict(zip(fields, row, strict=True)) for row in cursor.fetchall()]
    for row, check in zip(days, totals['daily'], strict=True):
        if any(row[key] != check[key] for key in ('date', 'exports', 'uploads', 'duplicates', 'incomplete')):
            raise ValueError(f"每日聚合与事件口径不一致：{row['date']}")
    return {**totals, 'daily':days, 'events':events, 'guide':GUIDE,
            'multiple_days':sum(d['runs'] > 1 for d in days),
            'repeat_exports':sum(max(d['exports']-1, 0) for d in days),
            'same_day_recovery':sum(d['next_run_recovery'] for d in days)}


if __name__ == '__main__':
    print(json.dumps({k: v for k, v in analyze().items() if k not in ('daily', 'guide', 'events')},
                     ensure_ascii=False, indent=2))
