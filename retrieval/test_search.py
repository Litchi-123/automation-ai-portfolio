from collections import Counter

import numpy as np
import pytest

from retrieval.evaluate import read_set, summarize
from retrieval.search import ALGORITHMS, lexemes, query_terms, read_notes, Similarity


def test_queries_and_source_labels():
    cards = read_notes()
    assert len(cards) == 48 and len({c.topic for c in cards}) == 6
    questions = set()
    for name, total, count in [('dev',32,24), ('holdout',60,48), ('short',64,48)]:
        rows = read_set(name)
        assert len(rows) == total
        assert not questions.intersection(row['query'] for row in rows)
        questions.update(row['query'] for row in rows)
        targets = [row['target'] for row in rows if row['target']]
        assert len(targets) == count
        if name != 'dev':
            assert Counter(targets) == Counter(c.id for c in cards)


def test_zero_hits_do_not_create_keyword_rank():
    order = Similarity(np.zeros(3), np.array([0.2,0.3,0.9])).rankings(0.25)
    assert order['bm25'].size == 0
    assert order['fusion'].tolist() == [2,1,0]
    assert lexemes('调节时间 ＰＤＦ 14.20') == ['调节','节时','时间','pdf','14.20']


def test_ranking_before_gate_is_distinct_from_evidence_delivered():
    rows = [{'target':'a','rejected':True,'ranks':{k:['a'] for k in ALGORITHMS}},
            {'target':'c','rejected':False,'ranks':{k:['b','c'] for k in ALGORITHMS}},
            {'target':'','rejected':True,'ranks':{k:['a','b'] for k in ALGORITHMS}}]
    m = summarize(rows)
    assert m['delivered_top1'] == 0
    assert m['metrics']['rerank'] == {'top1':1,'top3':2,'mrr5':0.75}
    assert (m['delivered_top3'],m['correctly_rejected'],m['wrongly_rejected']) == (1,1,1)


def test_invalid_question_before_inference():
    for question in ('', '  ', '？！', '数' * 201):
        with pytest.raises(ValueError):
            query_terms(question)
