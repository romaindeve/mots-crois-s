"""Grilles du livre : lecture de data/grilles.json et découpage en mots.

Une grille est un tableau de lignes de même longueur, « # » pour une case noire.
Les mots horizontaux sont numérotés en chiffres romains (lignes), les verticaux en
chiffres arabes (colonnes), puis par lettre (a, b, c…) dans la ligne ou la colonne.
"""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

FICHIER_GRILLES = Path(__file__).resolve().parent.parent / "data" / "grilles.json"

_ROMAINS = [(10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
_LETTRES = "abcdefghijklmnopqrstuvwxyz"

Case = tuple[int, int]


def romain(n: int) -> str:
    s = ""
    for valeur, chiffre in _ROMAINS:
        while n >= valeur:
            s += chiffre
            n -= valeur
    return s


def _sans_accents(texte: str) -> str:
    decompose = unicodedata.normalize("NFD", texte)
    return "".join(ch for ch in decompose if not unicodedata.combining(ch))


def normaliser(valeur: str | None) -> str:
    """Mot tapé : sans accents, en majuscules, lettres seulement."""
    s = _sans_accents(str(valeur or "")).upper().replace("Œ", "OE").replace("Æ", "AE")
    return "".join(ch for ch in s if "A" <= ch <= "Z")


@dataclass(frozen=True)
class Mot:
    dir: str  # "H" ou "V"
    cle: str  # ex. "H:II:b"
    label: str  # ex. "II. b."
    ref: str  # ex. "Horizontalement II. b."
    cells: tuple[Case, ...]
    reponse: str


@dataclass
class Grille:
    n: int
    rows: int
    cols: int
    sol: list[str]
    mots: dict[str, list[Mot]]
    par_case: dict[Case, dict[str, Mot | None]]
    cases: list[Case] = field(default_factory=list)

    @property
    def blanches(self) -> int:
        return len(self.cases)

    def mot(self, cle: str) -> Mot | None:
        for liste in self.mots.values():
            for m in liste:
                if m.cle == cle:
                    return m
        return None


def construire(brut: dict) -> Grille:
    n = brut.get("n") if isinstance(brut, dict) else None
    solution = brut.get("solution") if isinstance(brut, dict) else None
    if not isinstance(n, int) or isinstance(n, bool) or not isinstance(solution, list) or not solution:
        raise ValueError("champs n / solution manquants")
    sol = ["".join(_sans_accents(str(l)).upper().split()) for l in solution]
    rows, cols = len(sol), len(sol[0])
    if any(len(l) != cols or not l or any(not ("A" <= ch <= "Z" or ch == "#") for ch in l) for l in sol):
        raise ValueError("lignes de longueurs différentes ou caractères invalides")

    mots: dict[str, list[Mot]] = {"H": [], "V": []}
    par_case: dict[Case, dict[str, Mot | None]] = {}
    cases: list[Case] = []
    for r in range(rows):
        for c in range(cols):
            if sol[r][c] != "#":
                cases.append((r, c))
                par_case[(r, c)] = {"H": None, "V": None}

    for d in ("H", "V"):
        n_a, n_b = (rows, cols) if d == "H" else (cols, rows)

        def pos(a: int, b: int, d: str = d) -> Case:
            return (a, b) if d == "H" else (b, a)

        for a in range(n_a):
            idx = 0
            b = 0
            while b < n_b:
                r, c = pos(a, b)
                if sol[r][c] == "#":
                    b += 1
                    continue
                e = b
                while e < n_b and sol[pos(a, e)[0]][pos(a, e)[1]] != "#":
                    e += 1
                if e - b > 1:
                    cells = tuple(pos(a, i) for i in range(b, e))
                    num = romain(a + 1) if d == "H" else str(a + 1)
                    lettre = _LETTRES[idx] if idx < len(_LETTRES) else str(idx + 1)
                    mot = Mot(
                        dir=d,
                        cle=f"{d}:{num}:{lettre}",
                        label=f"{num}. {lettre}.",
                        ref=f"{'Horizontalement' if d == 'H' else 'Verticalement'} {num}. {lettre}.",
                        cells=cells,
                        reponse="".join(sol[rr][cc] for rr, cc in cells),
                    )
                    mots[d].append(mot)
                    for case in cells:
                        par_case[case][d] = mot
                    idx += 1
                b = e
    return Grille(n=n, rows=rows, cols=cols, sol=sol, mots=mots, par_case=par_case, cases=cases)


@lru_cache(maxsize=1)
def toutes_les_grilles(chemin: str = str(FICHIER_GRILLES)) -> tuple[Grille, ...]:
    """Grilles valides, triées par numéro. Une grille invalide est ignorée."""
    try:
        brut = json.loads(Path(chemin).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ()
    grilles = []
    for g in brut if isinstance(brut, list) else []:
        try:
            grilles.append(construire(g))
        except ValueError:
            continue
    return tuple(sorted(grilles, key=lambda g: g.n))


def get_grille(n: int) -> Grille | None:
    return next((g for g in toutes_les_grilles() if g.n == n), None)
