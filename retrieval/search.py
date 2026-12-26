"""Keyword and semantic search over short Markdown sections with provenance."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import re
import unicodedata

import numpy as np
from rank_bm25 import BM25Okapi

from .encoder import Encoder, Reranker

DIRECTORY = Path(__file__).resolve().parent
ALGORITHMS = ('bm25', 'bge', 'fusion', 'rerank')
RRF_OFFSET = 20


@dataclass(frozen=True)
class Card:
    id: str
    topic: str
    title: str
    source: str
    text: str

    def document(self):
        return f'{self.topic} · {self.title}。{self.text}'


def read_notes(folder=DIRECTORY / 'notes'):
    cards = []
    seen = set()
    for file in sorted(Path(folder).glob('*.md')):
        for section in re.split(r'^## ', file.read_text(encoding='utf-8-sig'), flags=re.M)[1:]:
            header, attribution, body = section.strip().split('\n', 2)
            label, title = header.strip().split(maxsplit=1)
            if label in seen or not attribution.startswith('> ') or not body.strip():
                raise ValueError(f'卡片编号重复或正文/来源不全：{label}')
            seen.add(label)
            cards.append(Card(label, file.stem, title, attribution[2:].strip(), body.strip()))
    if not cards:
        raise ValueError('笔记中没有可索引的二级标题')
    return sorted(cards, key=lambda c: c.id)


def lexemes(text):
    """Overlapping Chinese bigrams; preserve technical terms, names and decimal numbers."""
    normal = unicodedata.normalize('NFKC', text).lower()
    words = []
    for span in re.findall(r'[\u3400-\u9fff]+|[a-z][a-z0-9_]*|\d+(?:\.\d+)?', normal):
        if '\u3400' <= span[0] <= '\u9fff' and len(span) > 1:
            words.extend(span[i:i+2] for i in range(len(span)-1))
        else:
            words.append(span)
    return words


def ranked(scores):
    return np.argsort(-scores, kind='stable')


def query_terms(query):
    if not query.strip() or len(query.strip()) > 200:
        raise ValueError('请用 1 至 200 个字符描述问题。')
    terms = lexemes(query)
    if not terms:
        raise ValueError('请提供中文、英文或数字关键词。')
    return terms


def fuse(lexical, semantic, weight):
    # Documents with zero token hits have no lexical rank. Never reward their file order.
    scores = np.zeros(len(semantic), dtype=float)
    for source, fraction, lexical_only in [(lexical, 1-weight, True), (semantic, weight, False)]:
        order = ranked(source)
        if lexical_only:
            order = order[source[order] > 0]
        for rank, idx in enumerate(order, 1):
            scores[idx] += fraction / (RRF_OFFSET + rank)
    return scores


@dataclass
class Similarity:
    lexical: np.ndarray
    semantic: np.ndarray

    def rankings(self, weight):
        order = ranked(self.lexical)
        return {'bm25':order[self.lexical[order] > 0], 'bge':ranked(self.semantic),
                'fusion':ranked(fuse(self.lexical, self.semantic, weight))}


class Index:
    def __init__(self, cards=None):
        self.cards = read_notes() if cards is None else cards
        self.by_id = {c.id:c for c in self.cards}
        docs = [card.document() for card in self.cards]
        self.encoder = Encoder()
        self.reranker = Reranker()
        if any(len(self.encoder.tokenizer.encode(text).ids) >= 512 for text in docs):
            raise ValueError('有卡片过长，请拆成较短的小节以保留完整含义。')
        self.vectors = self.encoder.encode(docs)
        self.bm25 = BM25Okapi([lexemes(s) for s in docs])

    def score(self, query):
        query = query.strip()
        terms = query_terms(query)
        vec = self.encoder.encode([query], query=True)[0]
        return Similarity(self.bm25.get_scores(terms), self.vectors @ vec)

    def candidates(self, query, weight):
        scores = self.score(query)
        ranks = scores.rankings(weight)
        shortlist = ranks['fusion'][:5]
        logits = self.reranker.logits(query.strip(), [self.cards[i].document() for i in shortlist])
        ranks['rerank'] = shortlist[ranked(logits)]
        return {
            'query': query.strip(), 'score': float(scores.semantic.max()),
            'logit': float(logits.max()),
            'ranks': {key:[self.cards[i].id for i in order[:5]] for key, order in ranks.items()},
        }

    def search(self, query, settings, limit=3):
        if not 1 <= limit <= 5:
            raise ValueError('返回条数范围为 1 至 5。')
        row = self.candidates(query, settings['weight'])
        row['rejected'] = row['logit'] < settings['min_logit']
        row['evidence'] = [] if row['rejected'] else [
            asdict(self.by_id[k]) for k in row['ranks']['rerank'][:limit]]
        return row
