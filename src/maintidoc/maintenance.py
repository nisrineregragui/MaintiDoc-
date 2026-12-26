"""Service de maintenance simulé : historique et tickets fictifs dans SQLite, avec contrôles côté serveur."""
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .approval import content_hash, read_token
from .auth import USERS
from .catalogue import load_equipment
from .config import Settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, equipment_id TEXT, date TEXT, description TEXT);
CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY, equipment_id TEXT, title TEXT, description TEXT,
  status TEXT DEFAULT 'ouvert', created_by TEXT, created_at TEXT, draft_id TEXT UNIQUE);
"""
HISTORY = [  # données fictives
    ("POMPE-01", "2026-09-14", "Contrôle vibratoire, rien à signaler."),
    ("POMPE-01", "2026-11-03", "Remplacement de la garniture mécanique."),
    ("POMPE-02", "2026-10-20", "Vidange de la chambre d'huile."),
    ("POMPE-03", "2026-08-02", "Alignement de l'accouplement."),
    ("POMPE-04", "2026-12-01", "Contrôle de la température des paliers."),
    ("COMP-01", "2026-10-11", "Remplacement du filtre à air."),
    ("COMP-02", "2026-11-25", "Contrôle du liquide de refroidissement."),
    ("COMP-03", "2026-07-08", "Première vidange après rodage."),
]


class Refused(Exception):
    """Refus volontairement peu détaillé : ne révèle pas l'existence d'un équipement."""


class MaintenanceService:
    def __init__(self, s: Settings, path: Path):
        self.s, self.path = s, path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._db()) as db, db:
            db.executescript(SCHEMA)
            if not db.execute("SELECT 1 FROM history").fetchone():
                db.executemany("INSERT INTO history(equipment_id, date, description) VALUES(?,?,?)", HISTORY)
                db.execute("INSERT INTO tickets(equipment_id, title, description, created_by, created_at) VALUES(?,?,?,?,?)",
                           ("COMP-01", "Fuite d'air au raccord", "Fuite légère entendue côté sortie (ticket fictif).", "karim", "2026-12-18T09:00:00+00:00"))

    def _db(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def _check(self, username: str | None, equipment_id: str) -> None:
        user, eq = USERS.get(username or ""), load_equipment().get(equipment_id)
        if not user or not eq or not eq.visible_to(user.groups):
            raise Refused("Équipement introuvable ou accès refusé")

    def history(self, username: str | None, equipment_id: str) -> list[dict]:
        self._check(username, equipment_id)
        with closing(self._db()) as db:
            return [dict(r) for r in db.execute("SELECT date, description FROM history WHERE equipment_id=? ORDER BY date DESC LIMIT 10", (equipment_id,))]

    def open_tickets(self, username: str | None, equipment_id: str) -> list[dict]:
        self._check(username, equipment_id)
        with closing(self._db()) as db:
            return [dict(r) for r in db.execute(
                "SELECT id, title, description, created_by, created_at FROM tickets WHERE equipment_id=? AND status='ouvert' ORDER BY id DESC LIMIT 10", (equipment_id,))]

    def create_ticket(self, username: str | None, equipment_id: str, title: str, description: str, token: str) -> dict:
        self._check(username, equipment_id)
        if not 5 <= len(title) <= 120 or not 5 <= len(description) <= 2000:
            raise Refused("Titre ou description invalide")
        data = read_token(self.s, token, "approbation")
        if not data or data["sub"] != username or data["hash"] != content_hash(equipment_id, title, description):
            raise Refused("Approbation absente, expirée ou différente du contenu présenté")
        with closing(self._db()) as db, db:
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            cur = db.execute("INSERT OR IGNORE INTO tickets(equipment_id, title, description, created_by, created_at, draft_id) VALUES(?,?,?,?,?,?)",
                             (equipment_id, title, description, username, now, data["jti"]))
            row = db.execute("SELECT id, equipment_id, title, created_at FROM tickets WHERE draft_id=?", (data["jti"],)).fetchone()
        return {**dict(row), "created": cur.rowcount == 1}
