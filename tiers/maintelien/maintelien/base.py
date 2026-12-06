"""Base SQLite du système : documents, pages et fragments des TM, ordres de travail et liens.

Les tables machines et fiches seront ajoutées avec leurs modules.
La table liens garde, pour chaque OT, les liens de référence (origine « gold ») et ceux
proposés par le système (origine « modele »).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from maintelien.chunking import Fragment
from maintelien.ingest import Page

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (id TEXT PRIMARY KEY, tm TEXT, titre TEXT, sha256 TEXT, machine_ids TEXT);
CREATE TABLE IF NOT EXISTS pages (doc_id TEXT, page INTEGER, page_tm TEXT, texte TEXT, PRIMARY KEY (doc_id, page));
CREATE TABLE IF NOT EXISTS chunks (id TEXT PRIMARY KEY, strategie TEXT, doc_id TEXT, page_debut INTEGER,
                                   page_fin INTEGER, texte TEXT);
CREATE TABLE IF NOT EXISTS work_orders (ot_id TEXT PRIMARY KEY, fecha TEXT, machine_id TEXT, texto TEXT,
                                        prioridad TEXT, estado TEXT, requiere_cadenassage INTEGER,
                                        genere TEXT, entree_source TEXT, jeu TEXT);
CREATE TABLE IF NOT EXISTS liens (ot_id TEXT, type TEXT, cible TEXT, score REAL, origine TEXT,
                                  CHECK (origine IN ('gold', 'modele')));
CREATE INDEX IF NOT EXISTS liens_ot ON liens (ot_id, origine);
"""
ORIGINES = ("gold", "modele")


def ouvrir(chemin: Path) -> sqlite3.Connection:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(chemin)
    con.executescript(SCHEMA)
    return con


def enregistrer_document(con: sqlite3.Connection, source: dict, pages: list[Page]) -> None:
    con.execute("INSERT OR REPLACE INTO documents VALUES (?, ?, ?, ?, ?)",
                (source["id"], source["tm"], source["titre"], source["sha256"], source["machine_ids"]))
    con.execute("DELETE FROM pages WHERE doc_id = ?", (source["id"],))
    con.executemany("INSERT INTO pages VALUES (?, ?, ?, ?)", [(p.doc_id, p.page, p.page_tm, p.texte) for p in pages])


def enregistrer_fragments(con: sqlite3.Connection, strategie: str, fragments: list[Fragment]) -> None:
    con.executemany(
        "INSERT OR REPLACE INTO chunks VALUES (?, ?, ?, ?, ?, ?)",
        [(f"{strategie}:{f.id}", strategie, f.doc_id, f.page_debut, f.page_fin, f.texte) for f in fragments],
    )


def pages_du_document(con: sqlite3.Connection, doc_id: str) -> list[Page]:
    lignes = con.execute("SELECT doc_id, page, texte, page_tm FROM pages WHERE doc_id = ? ORDER BY page", (doc_id,))
    return [Page(doc_id=d, page=p, texte=t, page_tm=tm) for d, p, t, tm in lignes]


def enregistrer_ots(con: sqlite3.Connection, ots: list[dict], jeu: str) -> None:
    con.executemany(
        "INSERT OR REPLACE INTO work_orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(o["ot_id"], o["fecha"], o["machine_id"], o["texto"], o["prioridad"], o["estado"],
          int(o["requiere_cadenassage"]), o.get("genere", ""), o.get("entree_source", ""), jeu) for o in ots],
    )


def enregistrer_liens(con: sqlite3.Connection, liens: list[dict]) -> None:
    """Remplace les liens des OT concernés, pour chaque origine présente."""
    for ot_id, origine in {(l["ot_id"], l["origine"]) for l in liens}:
        if origine not in ORIGINES:
            raise ValueError(f"origine inconnue : {origine!r}")
        con.execute("DELETE FROM liens WHERE ot_id = ? AND origine = ?", (ot_id, origine))
    con.executemany("INSERT INTO liens VALUES (?, ?, ?, ?, ?)",
                    [(l["ot_id"], l["type"], l["cible"], l["score"], l["origine"]) for l in liens])


def liens_de(con: sqlite3.Connection, ot_id: str, origine: str | None = None) -> list[dict]:
    sql, params = "SELECT ot_id, type, cible, score, origine FROM liens WHERE ot_id = ?", [ot_id]
    if origine:
        sql += " AND origine = ?"
        params.append(origine)
    cles = ("ot_id", "type", "cible", "score", "origine")
    return [dict(zip(cles, r)) for r in con.execute(sql + " ORDER BY rowid", params)]
