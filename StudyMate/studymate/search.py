"""Page-constrained passage search and an extractive, citation-preserving study guide."""

from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache
from http.client import HTTPException
from threading import Lock

import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.preprocessing import normalize

from . import models
from .storage import connect, load_pages

STOP = set(ENGLISH_STOP_WORDS) | {
    "tell",
    "explain",
    "describe",
    "compare",
    "define",
    "give",
    "examples",
    "example",
    "differ",
    "difference",
    "differences",
    "means",
    "mean",
    "does",
    "like",
    "use",
    "used",
    "uses",
    "notes",
    "important",
    "main",
    "key",
    "according",
    "happen",
    "happens",
    "document",
    "page",
    "study",
    "help",
    "understand",
    "exactly",
    "work",
    "works",
}
TOKEN = re.compile(r"\b[\w][\w-]*\b", re.UNICODE)


def terms(text):
    return [w for w in TOKEN.findall(text.casefold()) if len(w) > 1 and w not in STOP]


def sentences(text):
    lines = re.split(r"(?<=[.!?。！？])\s+|\s+[•▪]\s+", text)
    for line in lines:
        words = line.split()
        for start in range(0, len(words), 90):
            piece = " ".join(words[start : start + 90])
            if re.search(r"\w{2,}", piece):
                yield piece


def ref(page):
    return {k: page[k] for k in ("doc", "name", "page", "title")}


def segments(page):
    lines = list(sentences(page["body"]))
    left = 0
    while left < len(lines):
        end, count = left + 1, len(lines[left].split())
        while end < len(lines) and count < 52 and count + len(lines[end].split()) <= 100:
            count += len(lines[end].split())
            end += 1
        yield dict(ref(page), text=" ".join(lines[left:end]))
        if end >= len(lines):
            break
        left = max(left + 1, end - 1)


def projection(matrix, vec):
    return (matrix @ vec.T).toarray().ravel()


class Index:
    def __init__(self, pages):
        self.pages = pages
        self.chunks = [part for page in pages for part in segments(page)]
        if not self.chunks:
            raise ValueError("No searchable text found.")
        self.texts = [(p["title"] + " " + p["text"]).strip() for p in self.chunks]
        self.word = TfidfVectorizer(
            ngram_range=(1, 2), sublinear_tf=True, max_features=70000, dtype=np.float32
        )
        self.char = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(3, 5),
            max_features=85000,
            sublinear_tf=True,
            dtype=np.float32,
        )
        self.words = self.word.fit_transform(self.texts)
        self.chars = self.char.fit_transform(self.texts)
        self.dense = None
        self.lock = Lock()
        self.guides = {}

    def rank(self, question, semantic=False, baseline=False, k=4):
        query = " ".join(terms(question)) or question.strip()
        scores = projection(self.words, self.word.transform([query]))
        note = ""
        if not baseline:
            chars = projection(self.chars, self.char.transform([query]))
            scores = 0.68 * scores + 0.32 * chars
        if semantic:
            try:
                with self.lock:
                    if self.dense is None:
                        self.dense = models.embeddings(self.texts)
                sims = self.dense @ models.embeddings([question], query=True)[0]
                scores = 0.55 * scores + 0.45 * np.maximum(0, sims - 0.45)
            except (OSError, HTTPException, KeyError, ValueError, TypeError, IndexError):
                note = "Embedding search is unavailable. Used word and character search."
        out, seen = [], set()
        for pos in np.argsort(-scores, kind="stable"):
            item = self.chunks[pos]
            key = item["doc"], item["page"]
            if key in seen:
                continue
            if scores[pos] < 0.034:
                break
            if out and scores[pos] < out[0]["score"] * 0.28:
                break
            seen.add(key)
            hit = dict(item, score=round(float(scores[pos]), 5))
            if not baseline:
                parts = [item["text"]]
                for j in (pos - 1, pos + 1):
                    if 0 <= j < len(scores) and scores[j] > 0.24 * scores[pos]:
                        near = self.chunks[j]
                        if (near["doc"], near["page"]) == key:
                            parts.insert(0 if j < pos else len(parts), near["text"])
                hit["text"] = " ".join(dict.fromkeys(s for part in parts for s in sentences(part)))
            out.append(hit)
            if len(out) == k:
                break
        return out, note

    def excerpts(self, query, sources):
        rows = [(i, line) for i, s in enumerate(sources, 1) for line in sentences(s["text"])]
        if not rows:
            return []
        key = " ".join(terms(query)) or query
        texts = [s for _, s in rows]
        word_scores = projection(self.word.transform(texts), self.word.transform([key]))
        char_scores = projection(self.char.transform(texts), self.char.transform([key]))
        scores = 0.66 * word_scores + 0.34 * char_scores
        words = set(terms(query))
        comparison = re.search(r"\b(differ\w*|compar\w*|versus|vs)\b", query, re.IGNORECASE)
        for j, (i, line) in enumerate(rows):
            scores[j] += 0.14 * sources[i - 1]["score"]
            scores[j] += 0.08 * len(words & set(terms(line))) / max(1, len(words))
            if comparison and set(terms(line)[:1]) & words:
                scores[j] += 0.5
            if i > 1 and sources[i - 1]["score"] < 0.55 * sources[0]["score"]:
                scores[j] *= 0.4
        selected, covered = [], set()
        for idx in np.argsort(-scores):
            i, line = rows[idx]
            if scores[idx] < max(0.055, scores.max() * 0.40):
                break
            tokens = set(terms(line))
            if selected and (
                not tokens - covered or (len(selected) >= 2 and not (tokens & words) - covered)
            ):
                continue
            selected.append({"text": line, "ref": i, "quote": line})
            covered |= tokens
            if len(selected) == 3:
                break
        return sorted(
            selected, key=lambda x: (x["ref"], sources[x["ref"] - 1]["text"].find(x["text"]))
        )

    def answer(self, question, semantic=False, generate=False):
        hits, warning = self.rank(question, semantic)
        method = "Source excerpts"
        claims = []
        if hits and generate:
            try:
                claims = models.generate(question, hits)
                method = "Local AI"
            except (OSError, HTTPException, KeyError, ValueError, TypeError, IndexError):
                warning += " Could not verify a generated response. Showing excerpts instead."
        if hits and method == "Source excerpts":
            claims = self.excerpts(question, hits)
        return {"claims": claims, "evidence": hits, "mode": method, "warning": warning.strip()}

    def guide(self, limit):
        if limit not in self.guides:
            self.guides[limit] = self._summarize(limit)
        return self.guides[limit]

    def _summarize(self, limit):
        # Pool each page independently, then cover pages across the whole selection.
        candidates = []
        for page in self.pages:
            lines = [s for s in sentences(page["body"]) if len(s.split()) >= 5]
            if not lines:
                continue
            matrix = self.word.transform(lines)
            center = normalize(np.asarray(matrix.mean(axis=0)))[0]
            relevance = np.asarray(matrix @ center).ravel()
            relevance[0] += 0.24
            if page["title"]:
                relevance += 0.32 * projection(matrix, self.word.transform([page["title"]]))
            relevance += np.array(
                [
                    0.09 if re.search(r"\b(is|are|refers to|measures|means)\b", s) else 0
                    for s in lines
                ]
            )
            # Maximal marginal relevance discourages near duplicates within a page.
            overlap = np.zeros(len(lines))
            chosen = []
            for _ in range(min(3, len(lines))):
                pos = int(np.argmax(relevance - 0.48 * overlap))
                if overlap[pos] > 0.84:
                    break
                chosen.append(lines[pos])
                relevance[pos] = -10
                overlap = np.maximum(overlap, projection(matrix, matrix[pos]))
            candidates.append([(page, line) for line in chosen])
        if len(candidates) > limit:
            candidates = [
                candidates[i] for i in np.linspace(0, len(candidates) - 1, limit, dtype=int)
            ]
        result, seen = [], set()
        for rank in range(3):
            for group in candidates:
                if rank < len(group) and len(result) < limit:
                    page, line = group[rank]
                    if line.casefold() not in seen:
                        seen.add(line.casefold())
                        result.append(dict(ref(page), text=line))
        return sorted(result, key=lambda r: (r["name"], r["page"]))

    def prompts(self):
        if (
            len({p["doc"] for p in self.pages}) == 1
            and self.pages[0]["name"] == "Machine Learning Essentials.pdf"
        ):
            return [
                "How do precision and recall differ?",
                "What can reduce overfitting?",
                "Why does feature scaling matter for clustering?",
            ]
        suggestions = []
        for p in self.pages:
            if p["title"] and len(p["title"].split()) <= 7:
                suggestions.append("Explain " + p["title"].strip(".?!") + ".")
            if len(suggestions) >= 3:
                break
        top = Counter(terms(" ".join(self.texts[:70]))).most_common(10)
        for word, _ in top:
            if len(word) > 3 and not any(word in s.lower() for s in suggestions):
                suggestions.append(f"What do my notes say about {word}?")
        return suggestions[:3]


@lru_cache(maxsize=2)
def get_index(ids: tuple[str, ...]):
    with connect() as db:
        pages = load_pages(db, ids)
    return Index(pages)
