"""Journal de session : TEXTE SEULEMENT (équipement, fiche, confirmations, étapes), effaçable.

Aucune image ni aucun son n'est enregistré (Loi 25 du Québec ; PLAN, 5.4). Par défaut le
journal est en mémoire ; un chemin SQLite le rend persistant sur le serveur.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path


class Journal:
    def __init__(self, chemin: Path | str = ":memory:"):
        self.con = sqlite3.connect(str(chemin), check_same_thread=False)
        self.con.execute("CREATE TABLE IF NOT EXISTS evenements (horodatage TEXT, session TEXT, genre TEXT, "
                         "machine_id TEXT, details TEXT)")

    def noter(self, session: str, genre: str, machine_id: str | None = None, **details) -> None:
        self.con.execute("INSERT INTO evenements VALUES (?, ?, ?, ?, ?)",
                         (datetime.now().isoformat(timespec="seconds"), session, genre, machine_id,
                          json.dumps(details, ensure_ascii=False)))
        self.con.commit()

    def evenements(self, session: str | None = None) -> list[dict]:
        req = "SELECT horodatage, session, genre, machine_id, details FROM evenements"
        lignes = self.con.execute(req + (" WHERE session = ?" if session else ""), (session,) if session else ())
        return [{"horodatage": h, "session": s, "genre": g, "machine_id": m, **json.loads(d)} for h, s, g, m, d in lignes]

    def effacer(self, session: str | None = None) -> None:
        self.con.execute("DELETE FROM evenements" + (" WHERE session = ?" if session else ""), (session,) if session else ())
        self.con.commit()
