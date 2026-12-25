"""Base SQLite locale : indices écrits par l'IA (partagés) et progression par profil.

Remplace le Postgres du backend Node et le localStorage de la tablette.
Le chemin du fichier se règle avec LACLOS_DB (par défaut data/laclos.db).
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Iterator, TypeVar

T = TypeVar("T")

CHEMIN_PAR_DEFAUT = Path(__file__).resolve().parent.parent / "data" / "laclos.db"

# Chaîne de migrations : chacune est appliquée une fois, dans l'ordre (table schema_migrations).
MIGRATIONS: list[tuple[int, str]] = [
    (
        1,
        """
        CREATE TABLE IF NOT EXISTS indices (
            n        INTEGER NOT NULL,
            cle      TEXT    NOT NULL,
            reponse  TEXT    NOT NULL,
            indice1  TEXT    NOT NULL,
            indice2  TEXT    NOT NULL,
            maj      TEXT    NOT NULL DEFAULT (datetime('now')),
            PRIMARY KEY (n, cle, reponse)
        );
        CREATE TABLE IF NOT EXISTS progression (
            profil   TEXT    NOT NULL,
            n        INTEGER NOT NULL,
            etat     TEXT    NOT NULL,
            maj      TEXT    NOT NULL DEFAULT (datetime('now')),
            PRIMARY KEY (profil, n)
        );
        """,
    ),
]

VIDE: dict = {"l": {}, "h": {}, "done": False}


def chemin_base() -> Path:
    return Path(os.environ.get("LACLOS_DB") or CHEMIN_PAR_DEFAUT)


@contextmanager
def connexion(chemin: Path | None = None) -> Iterator[sqlite3.Connection]:
    p = chemin or chemin_base()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=10)
    try:
        con.execute("PRAGMA journal_mode=WAL")
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def migrer(chemin: Path | None = None) -> None:
    with connexion(chemin) as con:
        con.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(version INTEGER PRIMARY KEY, applique TEXT NOT NULL DEFAULT (datetime('now')))"
        )
        faites = {v for (v,) in con.execute("SELECT version FROM schema_migrations")}
        for version, sql in MIGRATIONS:
            if version in faites:
                continue
            con.executescript(sql)
            con.execute("INSERT INTO schema_migrations (version) VALUES (?)", (version,))


# --- Indices (partagés entre tous les profils) ---


def lire_indices(n: int, chemin: Path | None = None) -> dict[str, list[str]]:
    """Indices déjà écrits pour une grille, clé `cle|reponse`."""
    with connexion(chemin) as con:
        rows = con.execute("SELECT cle, reponse, indice1, indice2 FROM indices WHERE n=?", (n,)).fetchall()
    return {f"{cle}|{rep}": [i1, i2] for cle, rep, i1, i2 in rows}


def lire_indice(n: int, cle: str, reponse: str, chemin: Path | None = None) -> list[str] | None:
    with connexion(chemin) as con:
        row = con.execute(
            "SELECT indice1, indice2 FROM indices WHERE n=? AND cle=? AND reponse=?", (n, cle, reponse)
        ).fetchone()
    return list(row) if row else None


def ecrire_indice(n: int, cle: str, reponse: str, indices: list[str], chemin: Path | None = None) -> None:
    with connexion(chemin) as con:
        con.execute(
            "INSERT INTO indices (n, cle, reponse, indice1, indice2) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (n, cle, reponse) DO UPDATE SET indice1=excluded.indice1, "
            "indice2=excluded.indice2, maj=datetime('now')",
            (n, cle, reponse, indices[0], indices[1]),
        )


# --- Progression (par profil). Forme : {"l": {"r,c": "A"}, "h": {"H:II:b": 1|2}, "done": bool} ---


def _propre(e: object) -> dict:
    if not isinstance(e, dict):
        return {"l": {}, "h": {}, "done": False}
    return {"l": dict(e.get("l") or {}), "h": dict(e.get("h") or {}), "done": bool(e.get("done"))}


def lire_progression(profil: str, chemin: Path | None = None) -> dict[int, dict]:
    with connexion(chemin) as con:
        rows = con.execute("SELECT n, etat FROM progression WHERE profil=?", (profil,)).fetchall()
    out: dict[int, dict] = {}
    for n, etat in rows:
        try:
            out[n] = _propre(json.loads(etat))
        except json.JSONDecodeError:
            continue
    return out


def ecrire_progression(profil: str, n: int, etat: dict, chemin: Path | None = None) -> None:
    with connexion(chemin) as con:
        con.execute(
            "INSERT INTO progression (profil, n, etat) VALUES (?, ?, ?) "
            "ON CONFLICT (profil, n) DO UPDATE SET etat=excluded.etat, maj=datetime('now')",
            (profil, n, json.dumps(_propre(etat), ensure_ascii=False)),
        )


def modifier_progression(profil: str, n: int, modif: Callable[[dict], T], chemin: Path | None = None) -> T:
    """Lit, modifie et réécrit l'état d'une grille dans une seule transaction.

    `modif` reçoit l'état courant, le change sur place et peut renvoyer une valeur.
    BEGIN IMMEDIATE empêche deux sessions du même profil de s'écraser mutuellement.
    """
    with connexion(chemin) as con:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute("SELECT etat FROM progression WHERE profil=? AND n=?", (profil, n)).fetchone()
        try:
            e = _propre(json.loads(row[0])) if row else _propre(None)
        except json.JSONDecodeError:
            e = _propre(None)
        resultat = modif(e)
        con.execute(
            "INSERT INTO progression (profil, n, etat) VALUES (?, ?, ?) "
            "ON CONFLICT (profil, n) DO UPDATE SET etat=excluded.etat, maj=datetime('now')",
            (profil, n, json.dumps(_propre(e), ensure_ascii=False)),
        )
    return resultat


def etat(progression: dict[int, dict], n: int) -> dict:
    return _propre(progression.get(n))


def commencee(e: dict) -> bool:
    return bool(e["l"]) or bool(e["h"])
