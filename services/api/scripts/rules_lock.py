"""
Record the rulebooks as released.

    docker compose exec api python scripts/rules_lock.py

Run after changing a rulebook. It refuses when a released rule was edited
without a higher version, was removed instead of retired, or when rules changed
under the same rulebook version. Otherwise it rewrites rules.lock.json, which
the tests compare the rulebooks with.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.rules.library import LOCK_FILE, check_lock, lock_state, read_books, validate  # noqa: E402


def main() -> int:
    books = read_books()
    errors = [e for book in books for e in validate(book)]
    lock = json.loads(LOCK_FILE.read_text(encoding="utf-8")) if LOCK_FILE.exists() else {}
    known = [b for b in books if b.get("id") in lock]
    errors += [e for e in check_lock(known, lock) if "out of date" not in e]
    if errors:
        print("Not recorded:")
        for error in errors:
            print("  " + error)
        return 1
    LOCK_FILE.write_text(json.dumps(lock_state(books), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Recorded {sum(len(b['rules']) for b in books)} rules in {len(books)} rulebook(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
