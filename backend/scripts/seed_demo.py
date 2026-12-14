"""CLI wrapper: python3 backend/scripts/seed_demo.py"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import get_db, init_db  # noqa: E402
from app.models import Hotspot, Script, Topic  # noqa: E402
from app.seed import seed  # noqa: E402


def main() -> None:
    init_db()
    db = next(get_db())
    try:
        created = seed(db)
        totals = (
            db.query(Hotspot).count(),
            db.query(Topic).count(),
            db.query(Script).count(),
        )
    finally:
        db.close()
    print(
        f"seeded: {created['hotspots']} hotspots, {created['topics']} topics, "
        f"{created['scripts']} scripts (totals {totals[0]}/{totals[1]}/{totals[2]})"
    )


if __name__ == "__main__":
    main()
