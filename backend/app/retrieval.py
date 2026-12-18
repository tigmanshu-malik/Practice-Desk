"""Hybrid retrieval: BM25 keyword ranking fused with embedding similarity (reciprocal rank fusion).

Authorization happens before ranking: callers pass only chunks from documents that are Ready,
published at the chunk's generation, and inside a workspace the user may read.
"""
import json
import math
import re
from collections import Counter

STOP = set("what is the a an of for in to who which how does do and are was were please tell me about "
           "on by with from at as this that these those be it its or any all there".split())


def tokens(text):
    return [t for t in re.findall(r"\w+", text.lower()) if t not in STOP]


def bm25(question, rows, k1=1.4, b=0.75):
    query = set(tokens(question))
    if not query or not rows:
        return {}
    docs = [Counter(tokens(r["chunk_text"])) for r in rows]
    avg = sum(sum(d.values()) for d in docs) / len(docs) or 1
    df = Counter(t for d in docs for t in set(d) if t in query)
    scores = {}
    for row, d in zip(rows, docs):
        length = sum(d.values()) or 1
        score = 0.0
        for term in query:
            tf = d.get(term)
            if tf:
                idf = math.log(1 + (len(docs) - df[term] + 0.5) / (df[term] + 0.5))
                score += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * length / avg))
        if score > 0:
            scores[row["id"]] = score
    return scores


def cosine_scores(query_vector, rows, model):
    scores = {}
    if query_vector is None:
        return scores
    for row in rows:
        raw = row.get("embedding_json")
        if not raw:
            continue
        stored = json.loads(raw)
        if stored.get("model") != model or len(stored["v"]) != len(query_vector):
            continue
        scores[row["id"]] = sum(a * b for a, b in zip(query_vector, stored["v"]))
    return scores


def fuse(rankings, k=60):
    fused = Counter()
    for scores, weight in rankings:
        ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
        for position, (chunk_id, _) in enumerate(ordered):
            fused[chunk_id] += weight / (k + position + 1)
    return fused


def search(question, rows, query_vector=None, model=None, top_k=8, min_vector_score=0.35):
    lexical = bm25(question, rows)
    semantic = cosine_scores(query_vector, rows, model)
    # Only let semantic similarity contribute when it is meaningfully related.
    semantic = {cid: s for cid, s in semantic.items() if s >= min_vector_score}
    fused = fuse([(lexical, 1.0), (semantic, 1.0)])
    by_id = {r["id"]: r for r in rows}
    ranked = sorted(fused.items(), key=lambda kv: (-kv[1], kv[0]))[:top_k]
    return [dict(by_id[cid], score=round(score, 5), lexical=round(lexical.get(cid, 0), 4),
                 semantic=round(semantic.get(cid, 0), 4)) for cid, score in ranked]
