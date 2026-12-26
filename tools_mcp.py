"""Read-only MCP adapter with Pydantic validation and JSONL call audit logging.
The local stdio process never scans the user's notebook."""
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import json
import os
from pathlib import Path
import time

from mcp.server.fastmcp import FastMCP
from pydantic import Field

# On Windows, initialize SciPy before the SDK starts its blocking stdio reader.
from control_lab.regression import cases, compare_case, run_js
from ops.analysis import analyze
from retrieval.evaluate import settings
from retrieval.search import Index

HERE = Path(__file__).resolve().parent
TZ_SH = timezone(timedelta(hours=8))

server = FastMCP('automation-notes', log_level='WARNING')


def _audit_path() -> Path | None:
    raw = os.environ.get('MCP_AUDIT_LOG', '').strip()
    if raw.lower() == 'off':
        return None
    return Path(raw) if raw else (HERE / '.runtime' / 'mcp_audit.jsonl')


def _record_audit(tool: str, args: dict, ok: bool, latency_ms: float, summary: dict | None = None, error: str | None = None):
    path = _audit_path()
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        'ts': datetime.now(TZ_SH).isoformat(timespec='seconds'),
        'tool': tool,
        'args': args,
        'ok': ok,
        'latency_ms': round(latency_ms, 2),
    }
    if summary is not None:
        entry['summary'] = summary
    if error is not None:
        entry['error'] = error
    with path.open('a', encoding='utf-8') as f:
        f.write(json.dumps(entry, ensure_ascii=False) + '\n')


@lru_cache(maxsize=1)
def index():
    return Index()


@server.tool()
def search_notes(question: str = Field(min_length=1, max_length=200)) -> dict:
    """查找项目笔记中可核对的原文。证据不足时返回空列表。"""
    t0 = time.perf_counter()
    try:
        found = index().search(question, settings())
        res = {'query': found['query'], 'rejected': found['rejected'], 'evidence': found['evidence']}
        _record_audit(
            'search_notes',
            {'question_length': len(question)},
            True,
            (time.perf_counter() - t0) * 1000,
            summary={'rejected': res['rejected'], 'evidence_count': len(res['evidence'])},
        )
        return res
    except Exception as exc:
        _record_audit('search_notes', {'question_length': len(question)}, False,
                      (time.perf_counter() - t0) * 1000, error=type(exc).__name__)
        raise


@server.tool()
def sync_overview() -> dict:
    """从随附的脱敏样本复算导出、上传、跳过、缺失及失败记录。"""
    t0 = time.perf_counter()
    try:
        res = {k: v for k, v in analyze().items() if k not in ('events', 'guide', 'daily')}
        _record_audit(
            'sync_overview',
            {},
            True,
            (time.perf_counter() - t0) * 1000,
            summary={'run_count': res['run_count'], 'export_count': res['export_count']},
        )
        return res
    except Exception as exc:
        _record_audit('sync_overview', {}, False, (time.perf_counter() - t0) * 1000, error=type(exc).__name__)
        raise


@server.tool()
def compare_step(case_id: str = Field(pattern=r'^C(0[1-9]|[12][0-9]|3[0-9]|40)$')) -> dict:
    """按 C01 至 C40 的编号重新计算单个控制算例，返回完整网格的最大绝对误差。"""
    t0 = time.perf_counter()
    try:
        item = next(c for c in cases() if c['id'] == case_id)
        result = compare_case(item, run_js([item])[0])
        res = {key: value for key, value in result.items() if key != 'curve'}
        _record_audit(
            'compare_step',
            {'case_id': case_id},
            True,
            (time.perf_counter() - t0) * 1000,
            summary={'case_id': case_id, 'ok': res['ok'], 'legacy_ok': res['legacy_ok']},
        )
        return res
    except Exception as exc:
        _record_audit('compare_step', {'case_id': case_id}, False, (time.perf_counter() - t0) * 1000,
                      error=type(exc).__name__)
        raise


if __name__ == '__main__':
    server.run(transport='stdio')
