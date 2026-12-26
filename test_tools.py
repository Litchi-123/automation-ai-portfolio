"""Real client-server MCP protocol checks over local pipes + parameterized tool & audit tests."""
import asyncio
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import tools_mcp

HERE = Path(__file__).resolve().parent


async def check_server(audit_file: Path):
    env = {**os.environ, 'MCP_AUDIT_LOG': str(audit_file)}
    program = HERE / 'tools_mcp.py'
    params = StdioServerParameters(command=sys.executable, args=['-X', 'utf8', str(program)], env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as client:
            await client.initialize()
            tools = await client.list_tools()
            assert {t.name for t in tools.tools} == {'search_notes', 'compare_step', 'sync_overview'}

            async def run(name, args):
                result = await client.call_tool(name, args)
                assert not result.isError, result.content
                return result.structuredContent or json.loads(result.content[0].text)

            # 1. Normal retrieval hit
            found = await run('search_notes', {'question': '只想在本机打包笔记，不上传，用哪个选项？'})
            assert not found['rejected'] and found['evidence'][0]['id'] == 'K07'

            # 2. Insufficient evidence rejection
            missing = await run('search_notes', {'question': '食堂端午节有几种口味的粽子？'})
            assert missing['rejected'] and not missing['evidence']

            # 3. Invalid empty query rejected by Pydantic Field(min_length=1)
            empty_q = await client.call_tool('search_notes', {'question': ''})
            assert empty_q.isError

            # 4. Ops sync overview
            metrics = await run('sync_overview', {})
            assert metrics['run_count'] == 47
            assert metrics['export_count'] == 46 and metrics['upload_count'] == 2

            # 5-7. Control step cases: equivalent scaling, direct feedthrough, static gain
            for cid in ('C02', 'C29', 'C39'):
                comp = await run('compare_step', {'case_id': cid})
                assert not comp['legacy_ok'] and comp['ok']

            # 8-9. Invalid case_id rejected by Pydantic Field(pattern=...)
            for bad_id in ('C00', 'C41'):
                invalid = await client.call_tool('compare_step', {'case_id': bad_id})
                assert invalid.isError

    # Verify JSONL audit log recorded all 6 executed tool calls
    records = [json.loads(line) for line in audit_file.read_text(encoding='utf-8').splitlines() if line.strip()]
    assert len(records) == 6
    assert records[2]['summary'] == {'run_count': 47, 'export_count': 46}
    assert all(set(record['args']) == {'question_length'} for record in records[:2])
    assert [r['summary']['rejected'] for r in records[:2]] == [False, True]
    assert [r['tool'] for r in records] == [
        'search_notes', 'search_notes', 'sync_overview',
        'compare_step', 'compare_step', 'compare_step',
    ]
    assert all(r['ok'] is True and isinstance(r['latency_ms'], (int, float)) and r['latency_ms'] >= 0 for r in records)
    print('MCP stdio: 3 tools, 9 protocol calls & 6 JSONL audit entries verified')


def test_stdio_roundtrip(tmp_path):
    asyncio.run(asyncio.wait_for(check_server(tmp_path / 'calls.jsonl'), timeout=120))


@pytest.mark.parametrize('case_id,expect_legacy_ok', [
    ('C01', False),
    ('C02', False),
    ('C03', True),
    ('C29', False),
    ('C39', False),
])
def test_compare_step_direct_cases(monkeypatch, case_id, expect_legacy_ok):
    monkeypatch.setenv('MCP_AUDIT_LOG', 'off')
    res = tools_mcp.compare_step(case_id)
    assert res['id'] == case_id
    assert res['ok'] is True
    assert res['legacy_ok'] is expect_legacy_ok


@pytest.mark.parametrize('question,expect_rejected', [
    ('只想在本机打包笔记，不上传，用哪个选项？', False),
    ('食堂端午节有几种口味的粽子？', True),
])
def test_search_notes_direct_cases(monkeypatch, question, expect_rejected):
    monkeypatch.setenv('MCP_AUDIT_LOG', 'off')
    res = tools_mcp.search_notes(question)
    assert res['rejected'] is expect_rejected
    if expect_rejected:
        assert not res['evidence']
    else:
        assert len(res['evidence']) >= 1


def test_sync_overview_direct(monkeypatch):
    monkeypatch.setenv('MCP_AUDIT_LOG', 'off')
    res = tools_mcp.sync_overview()
    assert res['export_count'] == 46
    assert res['upload_count'] == 2


if __name__ == '__main__':
    with TemporaryDirectory() as folder:
        test_stdio_roundtrip(Path(folder))
