"""Tune retrieval on dev, rejection on dev and diagnostic questions. Test on short only."""
from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict
from statistics import mean

from .search import ALGORITHMS, DIRECTORY, Index, RRF_OFFSET

CONFIG = DIRECTORY / 'settings.json'


def read_set(name):
    with (DIRECTORY / f'{name}.csv').open(encoding='utf-8-sig', newline='') as file:
        cases = list(csv.DictReader(file))
    if len({r['query'] for r in cases}) != len(cases) or len({r['id'] for r in cases}) != len(cases):
        raise ValueError('问题或编号重复')
    return cases


def summarize(results, methods=ALGORITHMS):
    known = [x for x in results if x['target']]
    unknown = [x for x in results if not x['target']]
    metrics = {}
    for mode in methods:
        positions = [row['ranks'][mode].index(row['target']) + 1
                     if row['target'] in row['ranks'][mode] else 0 for row in known]
        metrics[mode] = {
            'top1':sum(rank == 1 for rank in positions),
            'top3':sum(1 <= rank <= 3 for rank in positions),
            'mrr5':round(mean(1/rank if rank else 0 for rank in positions), 5),
        }
    return {'known':len(known), 'unknown':len(unknown), 'metrics': metrics,
            'correctly_rejected':sum(x['rejected'] for x in unknown),
            'wrongly_rejected':sum(x['rejected'] for x in known),
            'delivered_top1':sum(not x['rejected'] and x['ranks'][methods[-1]][:1] == [x['target']]
                                 for x in known),
            'delivered_top3':sum(not x['rejected'] and x['target'] in x['ranks'][methods[-1]][:3]
                                 for x in known)}


def score_set(index, rows):
    for row in rows:
        if row['target'] and row['target'] not in index.by_id:
            raise ValueError(f"题目 {row['id']} 指向缺失卡片")
    return [(row, index.score(row['query'])) for row in rows]


def rank_set(index, scores, weight, threshold):
    results = []
    for row, score in scores:
        ranks = {key:[index.cards[i].id for i in order[:5]]
                 for key,order in score.rankings(weight).items()}
        best = float(score.semantic.max())
        results.append({**row, 'ranks':ranks, 'score':round(best, 6), 'rejected':best < threshold})
    return results


def calibrate(index):
    samples = score_set(index, read_set('dev'))
    candidates = []
    # Preference for equal weights on a tie, then lower semantic weight.
    for weight in (0.5, 0.25, 0.75):
        observed = summarize(rank_set(index, samples, weight, 0), ALGORITHMS[:3])
        quality = observed['metrics']['fusion']['mrr5']
        candidates.append({'weight':weight, 'mrr5':quality})
    weight = max(candidates, key=lambda s:s['mrr5'])['weight']
    choices = []
    for i in range(30, 91):
        threshold = i/100
        measures = summarize(rank_set(index, samples, weight, threshold), ALGORITHMS[:3])
        true_positive = 1 - measures['wrongly_rejected']/measures['known']
        true_negative = measures['correctly_rejected']/measures['unknown']
        choices.append(((true_positive + true_negative)/2, threshold))
    accuracy, threshold = max(choices, key=lambda pair:pair[0])
    return {'weight':weight, 'threshold':threshold, 'rrf_offset':RRF_OFFSET,
            'candidates':candidates, 'dev_balanced_accuracy':round(accuracy, 5),
            'dev':summarize(rank_set(index, samples, weight, threshold), ALGORITHMS[:3])}


def settings():
    return json.loads(CONFIG.read_text(encoding='utf8'))


def candidates(index, rows, weight):
    output = []
    for row in rows:
        if row['target'] and row['target'] not in index.by_id:
            raise ValueError(f"目标卡片不存在：{row['id']}")
        output.append({**row, **index.candidates(row['query'], weight)})
    return output


def tune_gate(index):
    # The first evaluation showed false accepts for related, out-of-scope queries.
    # Reclassify it as diagnostic. short.csv is never read by either calibration stage.
    config = settings()
    rows = candidates(index, read_set('dev') + read_set('holdout'), config['weight'])
    known = [row['logit'] for row in rows if row['target']]
    unknown = [row['logit'] for row in rows if not row['target']]
    choices = []
    for cut in (n / 4 for n in range(-48, 25)):
        acceptance = mean(v >= cut for v in known)
        rejection = mean(v < cut for v in unknown)
        choices.append(((acceptance + rejection)/2, cut))
    accuracy, cut = max(choices, key=lambda pair:pair[0])
    return {'min_logit': cut, 'gate_dev_balanced_accuracy':round(accuracy, 5),
            'gate_dev_size':len(rows)}


def evaluate(index, selected='short'):
    config = settings()
    if config['rrf_offset'] != RRF_OFFSET:
        raise ValueError('参数文件和检索实现不一致')
    cases = read_set(selected)
    if selected == 'short':
        dev_queries = {x['query'] for x in read_set('dev') + read_set('holdout')}
        if any(x['query'] in dev_queries for x in cases):
            raise ValueError('有完全相同的问题跨越调参与评测集')
    rows = candidates(index, cases, config['weight'])
    for row in rows:
        row['rejected'] = row['logit'] < config['min_logit']
        row['cosine_rejected'] = row['score'] < config['threshold']
    baseline = summarize([{**r, 'rejected':r['cosine_rejected']} for r in rows], ALGORITHMS[:3])
    return {'config':config, 'cards':[asdict(card) for card in index.cards], 'set':selected,
            'baseline':baseline, **summarize(rows), 'rows':rows}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--calibrate', action='store_true', help='只读取开发集，并在终端显示候选参数')
    parser.add_argument('--tune-gate', action='store_true', help='仅用开发集和首轮诊断集选取重排分数阈值')
    parser.add_argument('--diagnostic', action='store_true', help='回放第一轮长问题诊断集')
    parser.add_argument('--ask', help='使用固定参数查询本地笔记')
    args = parser.parse_args()
    index = Index()
    if args.calibrate:
        report = calibrate(index)
    elif args.tune_gate:
        report = tune_gate(index)
    elif args.ask:
        report = index.search(args.ask, settings())
    else:
        summary = evaluate(index, 'holdout' if args.diagnostic else 'short')
        report = {k:v for k,v in summary.items() if k not in ('cards', 'rows', 'config')}
    print(json.dumps(report, ensure_ascii=False, indent=2))
