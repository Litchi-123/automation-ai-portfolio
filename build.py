"""Recompute experiment tables and metrics from the same code used by the tests."""
import csv
import io
import json
import os
import tempfile
from pathlib import Path

from control_lab.regression import benchmark
from ops.analysis import analyze
from retrieval.evaluate import Index, evaluate

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / 'results'


def publish(target, text):
    target.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False, mode='w',
                                     encoding='utf-8', newline='') as file:
        temp = Path(file.name)
        file.write(text)
    try:
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)


def table(rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
    return '\ufeff' + buf.getvalue()


def experiments():
    print('1/3 · 用 python-control 对照阶跃响应', flush=True)
    control = benchmark()
    if control['count'] != control['after']:
        raise ValueError('存在超出误差阈值的修订版算例，请核对运行结果。')
    print('2/3 · 复核日志日统计与执行状态', flush=True)
    ops = analyze()
    print('3/3 · 在 CPU 上复算 64 道短问与首轮诊断问题', flush=True)
    index = Index()
    retrieval = evaluate(index)
    diagnostic = evaluate(index, 'holdout')
    retrieval['diagnostic'] = {k:v for k,v in diagnostic.items() if k not in ['cards','rows','config']}
    return {'retrieval':retrieval, 'control':control, 'ops':ops}


def export_results(data):
    control_rows = [{k:v for k,v in row.items() if k != 'curve'} for row in data['control']['cases']]
    publish(REPORTS/'control.csv', table(control_rows))
    query_rows = []
    for row in data['retrieval']['rows']:
        flat = {k:v for k,v in row.items() if k != 'ranks'}
        for method, order in row['ranks'].items():
            flat[method] = ' '.join(order)
        query_rows.append(flat)
    publish(REPORTS/'queries.csv', table(query_rows))
    publish(REPORTS/'daily.csv', table(data['ops']['daily']))
    brief = {name:{k:v for k,v in result.items() if k not in ('cards','cases','rows','events','daily','guide')}
             for name,result in data.items()}
    publish(REPORTS/'metrics.json', json.dumps(brief, ensure_ascii=False, indent=2))
    print('匹配首位 / 可答总数', retrieval_stat(data), '· 回归通过', data['control']['after'],
          '· 导出', data['ops']['export_count'])


def retrieval_stat(data):
    r = data['retrieval']
    return f"{r['metrics']['rerank']['top1']}/{r['known']}"


if __name__ == '__main__':
    results = experiments()
    export_results(results)
