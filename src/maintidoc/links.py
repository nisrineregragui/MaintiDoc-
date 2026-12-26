"""Liaison d'un compte Discord à un compte MaintiDoc par code à usage unique."""
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


class Links:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self.codes = path, {}  # codes en mémoire : perdus au redémarrage, sans gravité
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS links(chat_id INTEGER PRIMARY KEY, username TEXT)")

    def new_code(self, username: str) -> str:
        self.codes = {c: v for c, v in self.codes.items() if v[0] != username and v[1] > time.time()}
        code = "".join(secrets.choice(ALPHABET) for _ in range(8))
        self.codes[code] = (username, time.time() + 600)
        return code

    def link(self, chat_id: int, code: str) -> str | None:
        username, expires = self.codes.pop(code.strip().upper(), (None, 0))
        if not username or expires < time.time():
            return None
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR REPLACE INTO links VALUES(?,?)", (chat_id, username))
        return username

    def user(self, chat_id: int) -> str | None:
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT username FROM links WHERE chat_id=?", (chat_id,)).fetchone()
        return row[0] if row else None
