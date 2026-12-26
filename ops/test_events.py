from pathlib import Path

from ops.events import parse_logs, summarize


def test_bundled_metrics_match_source_evidence():
    result = summarize()

    assert (result["first_date"], result["last_date"]) == ("2026-11-14", "2026-12-25")
    assert result["export_count"] == 46
    assert result["active_days"] == 33
    assert result["max_notes"] == 39
    assert result["upload_count"] == 2
    assert result["duplicate_count"] == 1
    assert result["incomplete_count"] == 1
    assert result["browser_disconnected_count"] == 32
    assert result["daily"] == sorted(result["daily"], key=lambda row: row["date"])


def test_parser_keeps_runs_separate_and_retries_inside_run(tmp_path: Path):
    log = tmp_path / "sync-20261224.log"
    log.write_text(
        "\n".join(
            [
                "[10:00:00] ================ 知识库同步开始 ================",
                '{"ok":true,"notes":7}',
                "[10:00:02] [nlm] retry failed: temporary error",
                "[10:00:03] [nlm] upload finished: true",
                "[11:00:00] ================ 知识库同步开始 ================",
            ]
        ),
        encoding="utf-8",
    )

    assert parse_logs(tmp_path) == [
        {"date": "2026-12-24", "run": 1, "exported": True, "notes": 7, "status": "upload_success"},
        {"date": "2026-12-24", "run": 2, "exported": False, "notes": None, "status": "incomplete"},
    ]
