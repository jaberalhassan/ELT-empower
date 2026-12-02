"""BM25 retrieval over APPROVED chunks only (for teachers). Hybrid (BM25 + multilingual
embeddings + reranker) is the production design; this prototype is lexical + a bilingual glossary."""
import math, re
from collections import Counter, defaultdict
from .textutil import tokenize, norm_ar
from .taxonomy import GLOSSARY

K1, B = 1.4, 0.75


_GLOSS_N = {norm_ar(k): v for k, v in GLOSSARY.items()}


def _variants(w):
    n = norm_ar(w)
    vs = {n}
    if len(n) > 4 and n.startswith('و'):
        vs.add(n[1:]); vs.add(norm_ar(n[1:]))
        if n[1:].startswith('ال'):
            vs.add(n[3:])
    return vs


def expand_query(q: str):
    """Arabic question -> tokens over English guide vocabulary (+ the original tokens)."""
    toks = tokenize(q)
    extra = []
    for w in re.findall(r'[\u0600-\u06FF]+', q):
        done = False
        for v in _variants(w):
            for key, en in _GLOSS_N.items():
                if v == key or (len(key) >= 4 and v.startswith(key)) or (len(v) >= 4 and key.startswith(v)):
                    extra += tokenize(en); done = True
            if done: break
    return toks, extra


class Index:
    def __init__(self, conn, statuses=('approved', 'approved_seed')):
        ph = ','.join('?' * len(statuses))
        rows = conn.execute(f'SELECT id, text, doc_id, section_id, page, version FROM chunks WHERE status IN ({ph})', statuses).fetchall()
        self.rows = {r['id']: dict(r) for r in rows}
        self.tf = {}
        self.df = Counter()
        self.len = {}
        for r in rows:
            c = Counter(tokenize(r['text']))
            self.tf[r['id']] = c
            self.len[r['id']] = sum(c.values()) or 1
            for t in c:
                self.df[t] += 1
        self.N = max(len(rows), 1)
        self.avg = sum(self.len.values()) / self.N if rows else 1

    def idf(self, t):
        n = self.df.get(t, 0)
        return math.log(1 + (self.N - n + 0.5) / (n + 0.5))

    def search(self, q, k=5, doc_id=None, section_id=None):
        toks, extra = expand_query(q)
        qterms = Counter(toks)
        for t in extra:
            qterms[t] += 0.6  # glossary-expanded terms weigh less than literal ones
        res = []
        known = {t: w for t, w in qterms.items() if self.df.get(t)}
        denom = sum(w * self.idf(t) for t, w in known.items()) or 1.0
        for cid, tf in self.tf.items():
            r = self.rows[cid]
            if doc_id and r['doc_id'] != doc_id: continue
            if section_id and r['section_id'] != section_id: continue
            s = 0.0; hit = 0.0
            for t, w in qterms.items():
                f = tf.get(t, 0)
                if not f: continue
                hit += qterms[t] * self.idf(t)
                s += w * self.idf(t) * (f * (K1 + 1)) / (f + K1 * (1 - B + B * self.len[cid] / self.avg))
            if s > 0:
                res.append((s, hit / denom, cid))
        res.sort(reverse=True)
        out, seen = [], set()
        for s_, cov, cid in res:
            key = re.sub(r'\W+', '', self.rows[cid]['text'][:160].lower())
            if key in seen: continue
            seen.add(key)
            out.append(dict(score=s_, coverage=cov, chunk_id=cid, **self.rows[cid]))
            if len(out) >= k: break
        return out
