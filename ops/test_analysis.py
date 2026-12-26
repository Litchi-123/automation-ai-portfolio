from ops.analysis import analyze
from ops.events import parse_logs, write_events


def test_behavior_classification_and_rollup(tmp_path):
    log = tmp_path / 'sync-20261225.log'
    log.write_text('''知识库同步开始
{"ok":false,"notes":8}
知识库同步开始
{"ok":true,"notes":9}
已指定 -NoUpload
知识库同步开始
{"ok":true,"notes":10}
结果: ok=False
知识库同步开始
{"ok":true,"notes":10}
[nlm] upload finished: true
知识库同步开始
{"ok":true,"notes":10}
[nlm] source already present, skip upload
结果: ok=True
''', encoding='utf-8')
    records = parse_logs(tmp_path)
    assert [r['status'] for r in records] == [
        'incomplete', 'local_export_only', 'upload_failed', 'upload_success', 'duplicate_skipped']
    output = tmp_path / 'example.csv'
    write_events(records, output)
    result = analyze(output)
    assert result['export_count'] == 4
    assert result['same_day_recovery'] == 1
    assert result['daily'][0]['final_status'] == 'duplicate_skipped'


def test_daily_sql_cross_check():
    report = analyze()
    assert len(report['events']) == sum(report['statuses'].values()) == 47
    assert sum(d['failures'] for d in report['daily']) == 10
    assert report['repeat_exports'] == 13
    assert report['daily'][0]['uploads'] == 1
    assert report['daily'][0]['final_status'] == 'browser_disconnected'
