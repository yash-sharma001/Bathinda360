"""Retrieval evaluation: does the right document come back for typical questions?

Run:  python -m app.rag.evaluate            (prints hit@1, hit@3 and MRR over the built-in question set)
The same check is available to administrators from the Knowledge base screen.
"""

from __future__ import annotations

import json
import sys

from sqlalchemy.orm import Session

from app.rag import retrieve

# (question, acceptable document titles). Titles match the built-in system sources.
GOLD: list[tuple[str, list[str]]] = [
    ("How do I pay my property tax?", ["Official Bathinda services and where to go"]),
    ("Where can I get a birth certificate?", ["How to use Bathinda 360", "Official Bathinda services and where to go"]),
    ("What should I do in an emergency like a fire?", ["How to use Bathinda 360"]),
    ("What happens after I report a complaint?", ["How to use Bathinda 360"]),
    ("How long does it take to fix a broken streetlight?", ["Complaint categories and resolution deadlines"]),
    ("Which department handles garbage collection?", ["Departments and what they handle", "Complaint categories and resolution deadlines"]),
    ("Who can see my phone number when I file a complaint?", ["How to use Bathinda 360"]),
    ("How do I stop WhatsApp messages?", ["How to use Bathinda 360"]),
    ("Is the BDA part of the Municipal Corporation?", ["Official Bathinda services and where to go", "How to use Bathinda 360"]),
    ("How do I confirm that my complaint has been fixed?", ["How to use Bathinda 360"]),
    ("Can I sign in with an OTP on my mobile?", ["How to use Bathinda 360"]),
    ("Where do I find councillors and tenders?", ["Official Bathinda services and where to go"]),
]


def run(db: Session, audiences: list[str] | None = None, k: int = 5) -> dict:
    rows = []
    hits1 = hits3 = 0
    rr_total = 0.0
    for q, expected in GOLD:
        passages = retrieve.search(db, q, audiences=audiences or ["PUBLIC"], k=k)
        titles: list[str] = []
        for p in passages:
            if p.title not in titles:
                titles.append(p.title)
        rank = next((i + 1 for i, t in enumerate(titles) if t in expected), None)
        hits1 += rank == 1
        hits3 += bool(rank and rank <= 3)
        rr_total += 1 / rank if rank else 0
        rows.append({"question": q, "expected": expected, "retrieved": titles[:3], "rank": rank})
    n = len(GOLD)
    return {"questions": n, "hit_at_1": round(hits1 / n, 3), "hit_at_3": round(hits3 / n, 3), "mrr": round(rr_total / n, 3),
            "mode": "hybrid" if retrieve.embeddings.enabled() else "full-text", "rows": rows}


if __name__ == "__main__":
    from app.core.database import SessionLocal

    with SessionLocal() as db:
        report = run(db)
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))
    for r in report["rows"]:
        mark = "OK " if r["rank"] and r["rank"] <= 3 else "MISS"
        print(f"{mark} rank={r['rank']}  {r['question']}  ->  {r['retrieved']}")
    sys.exit(0 if report["hit_at_3"] >= 0.8 else 1)
