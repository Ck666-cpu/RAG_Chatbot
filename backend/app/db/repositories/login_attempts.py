"""
Brute-force protection for /auth/login.

State lives in SQLite (not process memory) so it holds across uvicorn workers
and restarts. A key is locked for LOGIN_LOCKOUT_SECONDS after
LOGIN_MAX_ATTEMPTS failures inside LOGIN_WINDOW_SECONDS.
"""
import time

from app.core.config import settings
from app.db.sqlite import db


class LoginAttemptsRepository:
    def seconds_locked(self, key: str) -> int:
        now = time.time()
        with db() as conn:
            row = conn.execute("SELECT locked_until FROM login_attempts WHERE key=?", (key,)).fetchone()
        if row and row["locked_until"] > now:
            return int(row["locked_until"] - now) + 1
        return 0

    def record_failure(self, key: str) -> None:
        now = time.time()
        with db() as conn:
            row = conn.execute(
                "SELECT failures, window_start FROM login_attempts WHERE key=?", (key,)
            ).fetchone()
            if not row or now - row["window_start"] > settings.LOGIN_WINDOW_SECONDS:
                failures, window_start = 1, now
            else:
                failures, window_start = row["failures"] + 1, row["window_start"]

            locked_until = now + settings.LOGIN_LOCKOUT_SECONDS if failures >= settings.LOGIN_MAX_ATTEMPTS else 0
            conn.execute(
                """
                INSERT INTO login_attempts (key, failures, window_start, locked_until)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    failures=excluded.failures,
                    window_start=excluded.window_start,
                    locked_until=excluded.locked_until
                """,
                (key, 0 if locked_until else failures, now if locked_until else window_start, locked_until),
            )

    def reset(self, key: str) -> None:
        with db() as conn:
            conn.execute("DELETE FROM login_attempts WHERE key=?", (key,))
