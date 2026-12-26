"""把 kb-sync 文本日志整理成可分享、可复算的运营事件。"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable


DATA_PATH = Path(__file__).with_name("data") / "events.csv"
CSV_FIELDS = ("date", "run", "exported", "notes", "status")
LOG_NAME_RE = re.compile(r"^sync-(\d{4})(\d{2})(\d{2})\.log$")
START_MARKER = "知识库同步开始"
EXPORT_RE = re.compile(r'\{\s*"ok"\s*:\s*true\s*,\s*"notes"\s*:\s*(\d+)')


def _classify(segment: str, notes: int | None) -> str:
    if notes is None:
        return "incomplete"
    # Later completion events take precedence over failed intermediate attempts.
    for line in reversed(segment.splitlines()):
        if "source already present, skip upload" in line:
            return "duplicate_skipped"
        if "[nlm] upload finished: true" in line:
            return "upload_success"
        if "结果: ok=False" in line or '"ok":false' in line:
            return "upload_failed"
        if "Edge 调试端口未开启" in line:
            return "browser_disconnected"
        if "已指定 -NoUpload" in line:
            return "local_export_only"
    return "upload_outcome_missing"


def parse_logs(log_dir: str | Path) -> list[dict[str, object]]:
    """按执行开始标记解析日志，一次真实执行只生成一条脱敏事件。"""
    events: list[dict[str, object]] = []
    for log_path in sorted(Path(log_dir).glob("sync-*.log")):
        match = LOG_NAME_RE.match(log_path.name)
        if not match:
            continue
        year, month, day = match.groups()
        date = f"{year}-{month}-{day}"
        lines = log_path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        starts = [index for index, line in enumerate(lines) if START_MARKER in line]
        for run_index, start in enumerate(starts, start=1):
            end = starts[run_index] if run_index < len(starts) else len(lines)
            segment = "\n".join(lines[start:end])
            notes_match = EXPORT_RE.search(segment)
            notes = int(notes_match.group(1)) if notes_match else None
            events.append(
                {
                    "date": date,
                    "run": run_index,
                    "exported": notes is not None,
                    "notes": notes,
                    "status": _classify(segment, notes),
                }
            )
    return events


def write_events(events: Iterable[dict[str, object]], output: str | Path) -> None:
    """写出仅含业务字段的 UTF-8 CSV。"""
    output_path = Path(output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for event in events:
            row = dict(event)
            row["exported"] = "1" if event["exported"] else "0"
            row["notes"] = "" if event["notes"] is None else event["notes"]
            writer.writerow(row)


def load_events(csv_path: str | Path = DATA_PATH) -> list[dict[str, object]]:
    """读取附带的脱敏事件样本。"""
    events: list[dict[str, object]] = []
    with Path(csv_path).open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            events.append(
                {
                    "date": row["date"],
                    "run": int(row["run"]),
                    "exported": row["exported"] == "1",
                    "notes": int(row["notes"]) if row["notes"] else None,
                    "status": row["status"],
                }
            )
    return events


def summarize(events: Iterable[dict[str, object]] | None = None) -> dict[str, object]:
    """返回可 JSON 序列化的同步运营指标，无参数时复算附带样本。"""
    event_list = list(load_events() if events is None else events)
    status_counts = Counter(str(event["status"]) for event in event_list)
    daily_events: dict[str, list[dict[str, object]]] = defaultdict(list)
    for event in event_list:
        daily_events[str(event["date"])].append(event)

    daily = []
    for date in sorted(daily_events):
        rows = daily_events[date]
        exported = [row for row in rows if row["exported"]]
        daily.append(
            {
                "date": date,
                "exports": len(exported),
                "uploads": sum(row["status"] == "upload_success" for row in rows),
                "max_notes": max((int(row["notes"]) for row in exported), default=0),
                "duplicates": sum(row["status"] == "duplicate_skipped" for row in rows),
                "incomplete": sum(row["status"] == "incomplete" for row in rows),
            }
        )

    dates = sorted(daily_events)
    return {
        "run_count": len(event_list),
        "first_date": dates[0] if dates else None,
        "last_date": dates[-1] if dates else None,
        "export_count": sum(bool(event["exported"]) for event in event_list),
        "active_days": sum(day["exports"] > 0 for day in daily),
        "observed_days": len(daily),
        "max_notes": max(
            (int(event["notes"]) for event in event_list if event["notes"] is not None),
            default=0,
        ),
        "upload_count": status_counts["upload_success"],
        "upload_failure_count": status_counts["upload_failed"],
        "duplicate_count": status_counts["duplicate_skipped"],
        "incomplete_count": status_counts["incomplete"],
        "browser_disconnected_count": status_counts["browser_disconnected"],
        "statuses": dict(sorted(status_counts.items())),
        "daily": daily,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="复算脱敏的 kb-sync 运营指标")
    parser.add_argument("--logs", type=Path, help="可选的原始 sync-*.log 目录")
    parser.add_argument("--output", type=Path, help="将脱敏事件写入 CSV")
    args = parser.parse_args(argv)

    events = parse_logs(args.logs) if args.logs else load_events()
    if args.output:
        write_events(events, args.output)
    print(json.dumps(summarize(events), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
