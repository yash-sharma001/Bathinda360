"""Seed command.

    python -m app.seed.run            # reference data + demo dataset (if no users yet)
    python -m app.seed.run --reset    # DEVELOPMENT ONLY: wipe all data, then seed
    python -m app.seed.run --reference-only
"""

import argparse
import sys

from sqlalchemy import select, text

from app.core.config import get_settings
from app.core.database import Base, SessionLocal
from app.models import User
from app.seed import demo
from app.seed.reference import ensure_reference_data


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--reference-only", action="store_true")
    args = parser.parse_args()
    settings = get_settings()

    with SessionLocal() as db:
        if args.reset:
            if settings.environment not in ("development", "test"):
                print("Refusing to reset outside development/test.", file=sys.stderr)
                return 2
            tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
            db.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
            db.commit()
            print("All tables truncated.")
        ensure_reference_data(db)
        db.commit()
        print("Reference data ensured.")
        if args.reference_only:
            return 0
        if db.scalar(select(User.id).limit(1)):
            print("Users already exist; skipping demo dataset (use --reset to rebuild).")
            _sync_knowledge(db)
            return 0
        if not settings.demo_mode:
            print("DEMO_MODE is false; not loading the fictional demo dataset.")
            return 0
        counts = demo.run(db)
        db.commit()
        print(f"Demo dataset loaded: {counts}. All records are fictional and flagged is_demo=true.")
        _sync_knowledge(db)
    return 0


def _sync_knowledge(db) -> None:
    """Keep the built-in knowledge-base sources (RAG) in step with the database."""
    from app.rag.index import sync_system_sources

    res = sync_system_sources(db)
    db.commit()
    print(f"Knowledge base synced: {res}")


if __name__ == "__main__":
    raise SystemExit(main())
