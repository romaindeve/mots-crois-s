"""Règles du jeu, sans interface : chaque action renvoie le nouvel état de la grille.

État d'une grille : {"l": {"r,c": "A"}, "h": {"H:II:b": 1|2}, "done": bool}
  l : lettres écrites dans la grille ; h : niveau d'indice demandé par mot (1 moyen, 2 simple).
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from dataclasses import dataclass

from .grille import Grille, Mot, normaliser


def cle_case(r: int, c: int) -> str:
    return f"{r},{c}"


def cle_indice(mot: Mot) -> str:
    return f"{mot.cle}|{mot.reponse}"


def appliquer(g: Grille, e: dict, modif: Callable[[dict], None]) -> tuple[dict, bool]:
    """Applique une modification ; renvoie (nouvel état, grille tout juste terminée)."""
    suivant = copy.deepcopy(e)
    modif(suivant)
    nouveau = False
    if not suivant["done"] and len(suivant["l"]) >= g.blanches:
        suivant["done"] = True
        nouveau = True
    return suivant, nouveau


def ecrire_positions(g: Grille, mot: Mot, positions: list[int]) -> Callable[[dict], None]:
    def f(s: dict) -> None:
        for i in positions:
            r, c = mot.cells[i]
            s["l"][cle_case(r, c)] = g.sol[r][c]

    return f


def ecrire_mot(g: Grille, mot: Mot) -> Callable[[dict], None]:
    return ecrire_positions(g, mot, list(range(len(mot.cells))))


def tout_devoiler(g: Grille) -> Callable[[dict], None]:
    def f(s: dict) -> None:
        for r, c in g.cases:
            s["l"][cle_case(r, c)] = g.sol[r][c]
        s["done"] = True

    return f


def augmenter_indice(mot: Mot) -> Callable[[dict], None]:
    def f(s: dict) -> None:
        s["h"][mot.cle] = min(2, int(s["h"].get(mot.cle, 0)) + 1)

    return f


def choisir_case(
    g: Grille, case: tuple[int, int], sens: str, case_actuelle: tuple[int, int] | None
) -> tuple[str, Mot | None]:
    """Mot choisi par un clic sur une case : (sens, mot), ou (sens, None) hors de tout mot.

    Garde le sens en cours si la case y a un mot, sinon prend l'autre sens (comme l'original).
    Un nouveau clic sur la case déjà choisie change de sens quand elle a un mot dans les deux.
    """
    mots = g.par_case.get(case)
    if not mots:  # case noire ou hors grille
        return sens, None
    autre = "V" if sens == "H" else "H"
    if case == case_actuelle and mots[sens] and mots[autre]:
        return autre, mots[autre]
    if mots[sens]:
        return sens, mots[sens]
    if mots[autre]:
        return autre, mots[autre]
    return sens, None


def lettres_du_mot(mot: Mot, e: dict) -> str:
    """Motif du mot tel qu'il est rempli, « · » pour une case vide."""
    return "".join(e["l"].get(cle_case(r, c), "·") for r, c in mot.cells)


def mot_complet(mot: Mot, e: dict) -> bool:
    return all(cle_case(r, c) in e["l"] for r, c in mot.cells)


def libelle_indice(niveau: int) -> str:
    return "Un indice" if niveau == 0 else "Un indice plus simple" if niveau == 1 else "Dévoiler le mot"


@dataclass
class Verdict:
    statut: str  # "vide" | "longueur" | "juste" | "faux"
    saisie: str
    justes: list[int]
    message: str


def verifier(mot: Mot, saisie: str) -> Verdict:
    v = normaliser(saisie)
    a = mot.reponse
    if not v:
        return Verdict("vide", v, [], "Écrivez votre mot avec le clavier.")
    if len(v) != len(a):
        s = "s" if len(v) > 1 else ""
        return Verdict("longueur", v, [], f"Votre mot a {len(v)} lettre{s}, celui-ci en demande {len(a)}.")
    if v == a:
        return Verdict("juste", v, list(range(len(a))), "Bravo, c'est juste !")
    justes = [i for i, ch in enumerate(v) if ch == a[i]]
    message = "Pas tout à fait… "
    if justes:
        message += "Les lettres en vert sont bien placées : elles sont ajoutées à la grille. "
    message += "Vous pouvez réessayer."
    return Verdict("faux", v, justes, message)
