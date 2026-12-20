"""Small, inspectable page-retrieval benchmark, independent of your study database."""

import argparse
import csv
from pathlib import Path
from statistics import mean

from studymate.documents import extract
from studymate.search import Index
from studymate.storage import DEMO


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pdf", type=Path, default=DEMO)
    ap.add_argument("--labels", type=Path, default=DEMO.with_name("questions.csv"))
    ap.add_argument(
        "--semantic", action="store_true", help="Also run the local Ollama embedding model"
    )
    args = ap.parse_args()
    pages, _ = extract(args.pdf.name, args.pdf.read_bytes())
    index = Index([dict(p, doc="pdf", name=args.pdf.name) for p in pages])
    with args.labels.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows or any(int(r["page"]) not in {p["page"] for p in pages} for r in rows):
        ap.error("Provide labels for readable PDF pages, numbered from 1.")
    print(f"{args.pdf.name} | {len(pages)} readable pages | {len(rows)} questions")
    modes = [("Word TF-IDF", {"baseline": True}), ("Word + character", {})]
    if args.semantic:
        modes.append(("Plus embeddings", {"semantic": True}))
    for name, opts in modes:
        ranks = []
        print("\n" + name)
        for row in rows:
            hits, warning = index.rank(row["question"], k=3, **opts)
            if warning:
                raise SystemExit(
                    "Embedding service unavailable. No semantic score was calculated."
                )
            predicted = [h["page"] for h in hits]
            goal = int(row["page"])
            rank = predicted.index(goal) + 1 if goal in predicted else 0
            ranks.append(rank)
            if rank != 1:
                print(f"  Expected {goal}, retrieved {predicted} | {row['question']}")
        print(
            f"  Hit@1 {mean(r == 1 for r in ranks):.1%}   "
            f"Hit@3 {mean(r > 0 for r in ranks):.1%}   "
            f"MRR@3 {mean(1 / r if r else 0 for r in ranks):.3f}"
        )


if __name__ == "__main__":
    main()
