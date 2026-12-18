"""Create and check a consistent SQLite backup while the collector is running."""

import sqlite3, sys, os
from pathlib import Path
from datetime import datetime, timezone

if __name__ == "__main__":
    source = Path(os.getenv("DATA_DIR", "data")) / "atlas.db"
    target = (
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else source.with_name(
            "backup-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ".db"
        )
    )
    if target.exists():
        raise SystemExit("Target already exists")
    if not source.is_file():
        raise SystemExit("Atlas database missing")
    db = sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
    copy = sqlite3.connect(target)
    try:
        db.backup(copy, pages=256, sleep=0.1)
        if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit("Backup could not be verified")
    finally:
        copy.close()
        db.close()
    print("Verified database backup", target)
