"""Generate source-backed cards. Learn from prior outcomes only, in time order."""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
import time
import uuid
from collections import defaultdict

from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .search import ref, sentences, terms
from .storage import activity

DAY = 86400
SUBJECT = re.compile(
    r"^(?:(?:A|An|The)\s+)?([\w-]+(?:\s+[\w-]+){0,3}?)\s+"
    r"(?:is|are|happens|occurs|refers|represents|uses|helps|supplies|predicts|"
    r"measures|controls|combines|groups|assigns|looks|can reduce|updates|divides|"
    r"applies|stores|provides|describes|defines|means|subtracts|converts|allows|requires)\b",
    re.IGNORECASE,
)
SKIP = {
    "it",
    "these",
    "there",
    "its",
    "they",
    "this",
    "that",
    "you",
    "he",
    "she",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "their",
    "if",
    "both",
    "however",
    "when",
    "then",
    "your",
    "also",
}


def make_cards(index):
    vocab = index.word.vocabulary_
    idf = index.word.idf_
    result, used = [], set()
    for page in index.pages:
        rows = []
        for text in sentences(page["body"]):
            if not 6 <= len(text.split()) <= 46 or "____" in text:
                continue
            subject = SUBJECT.match(text)
            if subject and subject[1].lower().split()[0] not in SKIP and terms(subject[1]):
                answer = subject[1]
                priority = 2
            else:
                options = [
                    t
                    for t in dict.fromkeys(terms(text))
                    if t.isalpha() and len(t) > 4 and t in vocab and t not in SKIP
                ]
                if not options:
                    continue
                title = set(terms(page["title"]))
                word = max(options, key=lambda t: (int(t in title), idf[vocab[t]], len(t)))
                answer = re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", text, re.IGNORECASE)
                if not answer:
                    continue
                answer = answer[0]
                priority = 1
            key = answer.casefold()
            if (page["doc"], page["page"], key) in used:
                continue
            used.add((page["doc"], page["page"], key))
            prompt = re.sub(
                r"(?<!\w)" + re.escape(answer) + r"(?!\w)", "____", text, flags=re.IGNORECASE
            )
            uid = hashlib.sha256(f"{page['doc']}|{page['page']}|{text}".encode()).hexdigest()[:24]
            rows.append(
                dict(
                    ref(page),
                    id=uid,
                    prompt=prompt,
                    answer=answer,
                    text=text,
                    quality=priority,
                    topic=page["title"] or f"Page {page['page']}",
                )
            )
        result.extend(sorted(rows, key=lambda r: -r["quality"])[:10])
    return result


class Memory:
    def __init__(self):
        self.count = self.right = self.streak = 0
        self.last = self.due = self.seconds = 0

    def record(self, row):
        self.count += 1
        self.right += row["correct"]
        self.streak = (self.streak + 1) if row["correct"] else 0
        self.last = row["stamp"]
        self.seconds = row["seconds"]
        self.due = self.last + (
            min(30, 2 ** min(5, self.streak - 1)) * DAY if self.streak else 600
        )

    @property
    def estimate(self):
        return (self.right + 1) / (self.count + 2)


def features(card, topic, now, mode):
    gap = max(0, now - card.last) / DAY if card.count else 0
    return [
        math.log1p(card.count),
        card.estimate,
        topic.estimate,
        min(8, card.streak),
        math.log1p(gap),
        math.log1p(card.seconds),
        float(mode == "flash"),
    ]


class Planner:
    def __init__(self, history):
        self.cards, self.topics = defaultdict(Memory), defaultdict(Memory)
        X, y = [], []
        for row in history:
            card = self.cards[row["card"]]
            topic = self.topics[(row["doc"], row["topic"])]
            X.append(features(card, topic, row["stamp"], row["mode"]))
            y.append(row["correct"])
            card.record(row)
            topic.record(row)
        self.model = None
        if len(y) >= 24 and min(sum(y), len(y) - sum(y)) >= 4:
            self.model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=300))
            self.model.fit(X, y)

    def choose(self, cards, mode, limit, focus, due_only):
        now = time.time()
        pool, X = [], []
        for item in cards:
            state = self.cards[item["id"]]
            topic = self.topics[(item["doc"], item["topic"])]
            if focus and focus != (item["doc"], item["topic"]):
                continue
            if due_only and (not state.count or state.due > now):
                continue
            pool.append(item)
            X.append(features(state, topic, now, mode))
        if not pool:
            return []
        risks = (
            self.model.predict_proba(X)[:, 0]
            if self.model is not None
            else [1 - (0.45 * x[1] + 0.55 * x[2]) for x in X]
        )
        ranked = []
        for item, risk in zip(pool, risks):
            state = self.cards[item["id"]]
            # A due card comes first, followed by new material, then early review.
            tier = 2 if state.count and state.due <= now else (1 if not state.count else 0)
            weight = tier * 4 + float(risk) + item["quality"] * 0.34 + random.random() * 0.24
            ranked.append((weight, item))
        chosen = []
        counts = defaultdict(int)
        while ranked and len(chosen) < limit:
            best = max(
                range(len(ranked)),
                key=lambda i: (
                    ranked[i][0] - 0.55 * counts[ranked[i][1]["doc"], ranked[i][1]["topic"]]
                ),
            )
            _, item = ranked.pop(best)
            counts[item["doc"], item["topic"]] += 1
            chosen.append(item)
        return chosen


def deal(db, ids, index, mode, limit, focus, due_only):
    cards = make_cards(index)
    planner = Planner(activity(db, ids))
    selected = planner.choose(cards, mode, limit, focus, due_only)
    questions = []
    subjects = {r["answer"] for r in cards if r["quality"] == 2}
    for item in selected:
        token = uuid.uuid4().hex
        options = []
        if mode == "quiz":
            others = {}
            for row in cards:
                option = row["answer"]
                if (
                    option.casefold() in item["text"].casefold()
                    or item["answer"].casefold() in option.casefold()
                ):
                    continue
                others[option.casefold()] = option
            # Prefer choices with the same capitalization as the missing term.
            choices = list(others.values())
            random.shuffle(choices)
            choices.sort(
                key=lambda s: (s[0].isupper() != item["answer"][0].isupper(), s not in subjects)
            )
            if len(choices) >= 2:
                options = [item["answer"], *choices[:3]]
                random.shuffle(options)
        solution = {
            k: v
            for k, v in item.items()
            if k in ("answer", "text", "page", "name", "doc", "title")
        }
        db.execute(
            "INSERT INTO challenges VALUES(?,?,?,?,?,?,?)",
            (
                token,
                item["doc"],
                item["id"],
                item["topic"],
                mode,
                json.dumps(solution),
                time.time(),
            ),
        )
        questions.append({"token": token, "prompt": item["prompt"], "options": options})
    return questions


def grade(db, token, answer, rating, seconds):
    db.execute("BEGIN IMMEDIATE")
    row = db.execute("SELECT * FROM challenges WHERE id=?", (token,)).fetchone()
    if not row:
        raise ValueError("That question is no longer available. Start a new session.")
    result = json.loads(row["solution"])
    if row["mode"] == "flash" and rating is None:
        return result
    if row["mode"] == "quiz" and not answer.strip():
        raise ValueError("Choose or type an answer first.")
    correct = (
        rating
        if row["mode"] == "flash"
        else " ".join(answer.casefold().split()) == " ".join(result["answer"].casefold().split())
    )
    db.execute(
        "INSERT OR IGNORE INTO attempts VALUES(?,?,?,?)",
        (token, int(correct), time.time(), min(600, seconds)),
    )
    recorded = db.execute("SELECT correct FROM attempts WHERE id=?", (token,)).fetchone()[0]
    return dict(result, correct=bool(recorded))


def overview(db, ids):
    rows = activity(db, ids)
    planner = Planner(rows)
    topics = [
        {"doc": doc, "title": title, "count": t.count, "right": t.right, "estimate": t.estimate}
        for (doc, title), t in planner.topics.items()
    ]
    topics.sort(key=lambda r: r["estimate"])
    quiz = [r for r in rows if r["mode"] == "quiz"]
    due = sum(1 for c in planner.cards.values() if c.due <= time.time())
    return {
        "quiz": len(quiz),
        "right": sum(r["correct"] for r in quiz),
        "cards": len(rows) - len(quiz),
        "due": due,
        "topics": topics,
        "model": bool(planner.model),
        "recent": rows[-10:][::-1],
        "activity": [r["stamp"] for r in rows if r["stamp"] > time.time() - 8 * DAY],
    }
