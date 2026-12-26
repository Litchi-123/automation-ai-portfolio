"""Run small upstream examples independently of the portfolio inputs."""
import duckdb
import numpy as np
from rank_bm25 import BM25Okapi

from control_lab.regression import benchmark


def verify():
    # https://github.com/dorianbrown/rank_bm25#initializing
    corpus = [
        'Hello there good man!',
        'It is quite windy in London',
        'How is the weather today?',
    ]
    scores = BM25Okapi([line.split() for line in corpus]).get_scores('windy London'.split())
    np.testing.assert_allclose(scores, [0, 0.93729472, 0], rtol=0, atol=1e-8)
    print('rank_bm25 · windy London:', scores)

    # A simple independent check of the CSV and window semantics used by ops/cohorts.sql.
    with duckdb.connect(':memory:') as db:
        statuses = db.sql("""
            SELECT id, status, lag(status) OVER (ORDER BY id)
            FROM (VALUES (1, 'failed'), (2, 'uploaded'), (3, 'skipped')) AS events(id, status)
            ORDER BY id
        """).fetchall()
    assert statuses == [(1, 'failed', None), (2, 'uploaded', 'failed'), (3, 'skipped', 'uploaded')]
    print('DuckDB · lag:', statuses)

    case = benchmark()['cases'][0]
    assert case['id'] == 'C01' and case['ok']
    print('python-control · C01 max absolute error:', case['error'])


if __name__ == '__main__':
    verify()
