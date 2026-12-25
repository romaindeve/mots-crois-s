"""Tests de la grille, des règles du jeu, de la base SQLite et de la couche IA (client simulé)."""

from __future__ import annotations

import json
from types import SimpleNamespace

import anthropic
import httpx2 as httpx
import pytest

from laclos import base, ia
from laclos.grille import construire, normaliser, romain, toutes_les_grilles
from laclos.jeu import (
    appliquer,
    augmenter_indice,
    ecrire_mot,
    lettres_du_mot,
    libelle_indice,
    tout_devoiler,
    verifier,
)

PETITE = {"n": 99, "solution": ["CHAT", "O#RA", "LAIT"]}


# --- Grille ------------------------------------------------------------------


def test_romain_et_normaliser():
    assert [romain(i) for i in (1, 4, 9, 14, 19, 20)] == ["I", "IV", "IX", "XIV", "XIX", "XX"]
    assert normaliser(" Cœur  d'été ") == "COEURDETE"
    assert normaliser(None) == ""


def test_construire_numerote_les_mots():
    g = construire(PETITE)
    assert (g.rows, g.cols, g.blanches) == (3, 4, 11)
    assert [(m.cle, m.reponse) for m in g.mots["H"]] == [("H:I:a", "CHAT"), ("H:II:a", "RA"), ("H:III:a", "LAIT")]
    assert [(m.cle, m.reponse) for m in g.mots["V"]] == [
        ("V:1:a", "COL"),
        ("V:3:a", "ARI"),
        ("V:4:a", "TAT"),
    ]
    assert g.mot("H:II:a").ref == "Horizontalement II. a."
    assert g.par_case[(0, 1)]["V"] is None  # « H » de CHAT : aucun mot vertical (case seule)


@pytest.mark.parametrize(
    "brut",
    [{}, {"n": 1}, {"n": "1", "solution": ["AB"]}, {"n": 1, "solution": ["AB", "A"]}, {"n": 1, "solution": ["A1"]}],
)
def test_construire_refuse_une_grille_invalide(brut):
    with pytest.raises(ValueError):
        construire(brut)


def test_grilles_du_livre():
    grilles = toutes_les_grilles()
    assert [g.n for g in grilles] == sorted(g.n for g in grilles)
    assert len(grilles) >= 1
    for g in grilles:
        for m in g.mots["H"] + g.mots["V"]:
            assert len(m.reponse) >= 2 and "#" not in m.reponse


# --- Règles du jeu -------------------------------------------------------------


def test_verifier():
    m = construire(PETITE).mot("H:I:a")
    assert verifier(m, "").statut == "vide"
    assert verifier(m, "chats").statut == "longueur"
    assert verifier(m, "Chât").statut == "juste"
    v = verifier(m, "CHOU")
    assert (v.statut, v.justes) == ("faux", [0, 1])


def test_indices_puis_grille_terminee():
    g = construire(PETITE)
    e = {"l": {}, "h": {}, "done": False}
    m = g.mot("H:I:a")
    e, _ = appliquer(g, e, augmenter_indice(m))
    e, _ = appliquer(g, e, augmenter_indice(m))
    e, _ = appliquer(g, e, augmenter_indice(m))
    assert e["h"][m.cle] == 2
    assert [libelle_indice(i) for i in (0, 1, 2)] == ["Un indice", "Un indice plus simple", "Dévoiler le mot"]

    e, fini = appliquer(g, e, ecrire_mot(g, m))
    assert lettres_du_mot(m, e) == "CHAT" and not fini
    for w in g.mots["H"] + g.mots["V"]:
        e, fini = appliquer(g, e, ecrire_mot(g, w))
        if fini:
            break
    assert fini and e["done"]


def test_terminer_ne_celebre_pas_deux_fois():
    g = construire(PETITE)
    e, nouveau = appliquer(g, {"l": {}, "h": {}, "done": False}, tout_devoiler(g))
    assert e["done"] and not nouveau  # tout_devoiler marque la grille finie lui-même


# --- Base SQLite -------------------------------------------------------------


def test_base(tmp_path):
    db = tmp_path / "t.db"
    base.migrer(db)
    base.migrer(db)  # idempotent
    assert base.lire_indice(1, "H:I:a", "CHAT", db) is None
    base.ecrire_indice(1, "H:I:a", "CHAT", ["Félin.", "Il miaule."], db)
    base.ecrire_indice(1, "H:I:a", "CHAT", ["Félin domestique.", "Il miaule."], db)
    assert base.lire_indices(1, db) == {"H:I:a|CHAT": ["Félin domestique.", "Il miaule."]}

    etat = {"l": {"0,0": "C"}, "h": {"H:I:a": 1}, "done": False}
    base.ecrire_progression("Mamie", 1, etat, db)
    assert base.lire_progression("Mamie", db) == {1: etat}
    assert base.lire_progression("Papi", db) == {}
    assert base.commencee(base.etat(base.lire_progression("Mamie", db), 1))
    assert not base.commencee(base.etat({}, 2))


# --- Couche IA (aucun appel réseau) ---------------------------------------------


class FauxClient:
    def __init__(self, reponse=None, erreur=None):
        self.appels = []
        self._reponse, self._erreur = reponse, erreur
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.appels.append(kwargs)
        if self._erreur:
            raise self._erreur
        return self._reponse


def _message(obj, stop_reason="end_turn"):
    texte = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=texte)],
    )


def _erreur_http(cls, status):
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("erreur", response=httpx.Response(status, request=req), body=None)


def test_ia_appelle_sonnet_5_5_avec_sortie_structuree(monkeypatch):
    monkeypatch.delenv("LACLOS_MODEL", raising=False)
    c = FauxClient(_message({"moyen": "félin de salon", "simple": "« il fait miaou »"}))
    assert ia.ecrire_indices("CHAT", "H", client=c) == ["Félin de salon.", "Il fait miaou."]
    appel = c.appels[0]
    assert appel["model"] == "claude-sonnet-5-5"
    assert appel["output_config"]["format"]["schema"] == ia.SCHEMA
    assert appel["fallbacks"] == "default"
    assert "horizontal" in appel["messages"][0]["content"]


def test_ia_modele_modifiable(monkeypatch):
    monkeypatch.setenv("LACLOS_MODEL", "claude-opus-5-5")
    c = FauxClient(_message({"moyen": "Félin.", "simple": "Miaou."}))
    ia.ecrire_indices("CHAT", "V", client=c)
    assert c.appels[0]["model"] == "claude-opus-5-5"


@pytest.mark.parametrize(
    "reponse, code",
    [
        (_message({"moyen": "Un chat.", "simple": "Miaou."}), "indisponible"),  # l'indice donne la réponse
        (_message({"moyen": "", "simple": "Miaou."}), "indisponible"),
        (_message("pas du json"), "indisponible"),
        (_message({"moyen": "x", "simple": "y"}, stop_reason="refusal"), "indisponible"),
    ],
)
def test_ia_rejette_les_mauvaises_reponses(reponse, code):
    with pytest.raises(ia.ErreurIA) as exc:
        ia.ecrire_indices("CHAT", "H", client=FauxClient(reponse))
    assert exc.value.code == code


@pytest.mark.parametrize(
    "erreur, code",
    [
        (_erreur_http(anthropic.RateLimitError, 429), "quota"),
        (_erreur_http(anthropic.AuthenticationError, 401), "acces"),
        (_erreur_http(anthropic.InternalServerError, 500), "indisponible"),
        (TypeError("Could not resolve authentication method"), "acces"),
    ],
)
def test_ia_traduit_les_erreurs(erreur, code):
    with pytest.raises(ia.ErreurIA) as exc:
        ia.ecrire_indices("CHAT", "H", client=FauxClient(erreur=erreur))
    assert exc.value.code == code
    assert exc.value.message == ia.MESSAGES[code]


def test_modifier_progression_est_atomique(tmp_path):
    db = tmp_path / "t.db"
    base.migrer(db)

    def ajouter(cle):
        def f(e):
            e["l"][cle] = "A"
            return len(e["l"])

        return f

    assert base.modifier_progression("P", 3, ajouter("0,0"), db) == 1
    assert base.modifier_progression("P", 3, ajouter("0,1"), db) == 2
    assert base.lire_progression("P", db)[3]["l"] == {"0,0": "A", "0,1": "A"}

    def echoue(e):
        e["l"]["9,9"] = "Z"
        raise RuntimeError("boum")

    with pytest.raises(RuntimeError):
        base.modifier_progression("P", 3, echoue, db)
    assert "9,9" not in base.lire_progression("P", db)[3]["l"]  # annulé


def test_ia_json_qui_n_est_pas_un_objet():
    with pytest.raises(ia.ErreurIA) as exc:
        ia.ecrire_indices("CHAT", "H", client=FauxClient(_message('["Félin.", "Miaou."]')))
    assert exc.value.code == "indisponible"


def test_ia_autres_erreurs_du_sdk():
    with pytest.raises(ia.ErreurIA) as exc:
        ia.ecrire_indices("CHAT", "H", client=FauxClient(erreur=anthropic.AnthropicError("réponse illisible")))
    assert exc.value.code == "indisponible"


def test_ia_laisse_remonter_les_autres_typeerror():
    with pytest.raises(TypeError):
        ia.ecrire_indices("CHAT", "H", client=FauxClient(erreur=TypeError("unexpected keyword argument 'foo'")))


def test_choisir_case():
    from laclos.jeu import choisir_case

    g = construire(PETITE)  # CHAT / O#RA / LAIT
    assert choisir_case(g, (0, 0), "H", None)[1].cle == "H:I:a"  # garde le sens en cours
    assert choisir_case(g, (0, 0), "V", None)[1].cle == "V:1:a"
    assert choisir_case(g, (0, 0), "H", (0, 0))[1].cle == "V:1:a"  # même case : change de sens
    assert choisir_case(g, (0, 1), "V", (0, 1))[1].cle == "H:I:a"  # pas de mot vertical : reste horizontal
    assert choisir_case(g, (1, 0), "H", None) == ("V", g.mot("V:1:a"))  # pas de mot horizontal : bascule
    assert choisir_case(g, (1, 1), "H", None) == ("H", None)  # case noire
