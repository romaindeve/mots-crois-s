"""Super Mots croisés 1 – Michel Laclos : compagnon du livre, version Streamlit autonome.

Lancer : streamlit run app.py
Tout tient dans ce dossier : grilles (data/grilles.json), base SQLite (data/laclos.db)
et appel direct à Claude Sonnet 5.5 pour écrire les indices.
"""

from __future__ import annotations

import functools
import json
import os
import secrets
from html import escape

import streamlit as st

from laclos import base, rendu
from laclos.grille import Grille, Mot, get_grille, romain, toutes_les_grilles
from laclos.ia import ErreurIA, ecrire_indices, modele
from laclos.jeu import (
    appliquer,
    augmenter_indice,
    choisir_case,
    cle_indice,
    ecrire_mot,
    ecrire_positions,
    lettres_du_mot,
    libelle_indice,
    mot_complet,
    tout_devoiler,
    verifier,
)

st.set_page_config(page_title="Mots croisés Laclos", page_icon="✏️", layout="wide")
st.html(rendu.CSS)
# Grille cliquable : chaque case touchée est renvoyée à Python.
PLATEAU = st.components.v2.component("laclos_plateau", css=rendu.CSS_PLATEAU, js=rendu.JS_PLATEAU)

CLE_LOCALE = "laclos-profil"  # clé du profil dans le localStorage du navigateur


# --- Démarrage ---------------------------------------------------------------


@st.cache_resource
def _initialiser() -> bool:
    base.migrer()
    return True


def _cle_depuis_secrets() -> None:
    """Sur Streamlit Cloud, la clé peut venir de .streamlit/secrets.toml."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return
    try:
        cle = st.secrets.get("ANTHROPIC_API_KEY")
    except Exception:  # pas de fichier secrets : on garde les autres sources du client
        return
    if cle:
        os.environ["ANTHROPIC_API_KEY"] = str(cle)


_initialiser()
_cle_depuis_secrets()
ss = st.session_state
ss.setdefault("msg", {"t": "", "ton": ""})
ss.setdefault("fenetre", None)


# --- Profil et navigation ----------------------------------------------------


def _js(valeur: str) -> str:
    """Chaîne JavaScript sûre à placer dans une balise <script>."""
    return json.dumps(valeur).replace("<", "\\u003c")


def _profil_de_l_appareil() -> None:
    """Sans profil dans l'adresse, reprend celui de ce navigateur (localStorage), comme l'app
    d'origine, ou en crée un nouveau. Chaque appareil a ainsi sa propre progression."""
    propose = f"Tablette-{secrets.token_hex(2).upper()}"
    st.html(
        "<script>(function(){var p=" + _js(propose) + ";"
        "try{p=localStorage.getItem('" + CLE_LOCALE + "')||p;localStorage.setItem('" + CLE_LOCALE + "',p);}catch(e){}"
        "var u=new URL(window.location.href);u.searchParams.set('profil',p);window.location.replace(u.toString());"
        "})();</script>",
        unsafe_allow_javascript=True,
    )
    st.write("Chargement de vos grilles…")
    if st.button("Continuer"):  # si le navigateur bloque le script
        st.query_params["profil"] = propose
        st.rerun()
    st.stop()


if not (st.query_params.get("profil") or "").strip():
    _profil_de_l_appareil()


def profil() -> str:
    return (ss.get("profil") or "").strip() or st.query_params.get("profil", "").strip()


def _changer_profil() -> None:
    nom = (ss.get("profil") or "").strip()
    if not nom:  # champ vidé : on garde le profil en cours
        ss.profil = st.query_params.get("profil", "")
        return
    ss.profil = nom
    st.query_params["profil"] = nom
    ss.msg = {"t": "", "ton": ""}


with st.sidebar:
    ss.setdefault("profil", st.query_params.get("profil", "").strip())
    st.text_input(
        "Profil",
        key="profil",
        max_chars=40,
        on_change=_changer_profil,
        help="Votre progression est enregistrée sous ce nom, et ce navigateur s'en souvient. "
        "Sur un autre appareil, tapez le même nom pour retrouver vos grilles.",
    )
    st.caption(f"Indices écrits par Claude (`{modele()}`), puis gardés pour tout le monde.")
    # Ce navigateur retient le profil en cours pour les prochaines visites.
    st.html(
        "<script>try{localStorage.setItem('" + CLE_LOCALE + "'," + _js(profil()) + ");}catch(e){}</script>",
        unsafe_allow_javascript=True,
    )


def effacer_message() -> None:
    ss.msg = {"t": "", "ton": ""}


def route() -> int | None:
    v = st.query_params.get("grille")
    return int(v) if v and v.isdecimal() else None


def ouvrir(n: int) -> None:
    st.query_params["grille"] = str(n)
    st.query_params["profil"] = profil()
    ss.msg = {"t": "", "ton": ""}
    ss.fenetre = None


def retour() -> None:
    st.query_params.pop("grille", None)
    ss.msg = {"t": "", "ton": ""}
    ss.fenetre = None


# --- Accueil -----------------------------------------------------------------


def accueil() -> None:
    st.title("Mes grilles")
    st.html('<p class="lcl-sub">Super Mots croisés 1 – Michel Laclos</p>')
    grilles = toutes_les_grilles()
    if not grilles:
        st.html(
            '<div class="lcl-vide"><b>Les grilles ne sont pas encore chargées.</b> Les grilles du livre '
            "apparaîtront ici dès qu'elles auront été ajoutées à data/grilles.json.</div>"
        )
        return
    prog = base.lire_progression(profil())
    avec = [(g, base.etat(prog, g.n)) for g in grilles]
    sections = [
        (
            "En cours",
            [x for x in avec if not x[1]["done"] and base.commencee(x[1])],
            "Aucune grille en cours pour l'instant. Dès que vous écrivez une lettre ou demandez un indice "
            "dans une grille, elle se range ici.",
        ),
        ("À commencer", [x for x in avec if not x[1]["done"] and not base.commencee(x[1])], None),
        (
            "Terminées",
            [x for x in avec if x[1]["done"]],
            "Aucune grille terminée pour l'instant. Une grille complète, ou terminée avec le bouton "
            "« Terminer la grille », se range ici.",
        ),
    ]
    for titre, liste, vide in sections:
        if not liste and not vide:
            continue
        st.html(f'<h2 class="lcl-sec">{titre}</h2>')
        if not liste:
            st.html(f'<p class="lcl-vide">{vide}</p>')
            continue
        par_ligne = 4
        for i in range(0, len(liste), par_ligne):
            cols = st.columns(par_ligne)
            for col, (g, e) in zip(cols, liste[i : i + par_ligne]):
                with col:
                    fini = '<div class="lcl-meta">Terminée</div>' if e["done"] else ""
                    st.html(
                        f'<div class="lcl-card"><h3>Grille n°{g.n}</h3>{rendu.miniature(g, e["l"])}{fini}</div>'
                    )
                    st.button(
                        "Ouvrir", key=f"ouvrir-{g.n}", on_click=ouvrir, args=(g.n,), width="stretch"
                    )


# --- Fenêtres (dialogues) ----------------------------------------------------


def _enregistrer(g: Grille, modif, celebrer: bool = True) -> None:
    def f(e: dict) -> bool:
        suivant, nouveau = appliquer(g, e, modif)
        e.clear()
        e.update(suivant)
        return nouveau

    nouveau = base.modifier_progression(profil(), g.n, f)
    if nouveau and celebrer:
        ss.fenetre = {"type": "bravo"}


@st.dialog("Vérifier mon mot", on_dismiss="rerun")
def dialogue_verifier(g: Grille, mot: Mot) -> None:
    st.html(f'<p class="lcl-word"><b>{mot.ref} — {len(mot.reponse)} lettres</b></p>')
    with st.form("verif", border=False):
        saisie = st.text_input("Votre mot", placeholder="Votre mot", max_chars=40)
        envoye = st.form_submit_button("Vérifier", icon=":material/check:", type="primary")
    if envoye:
        v = verifier(mot, saisie)
        if v.statut == "juste":
            _enregistrer(g, ecrire_mot(g, mot))
            ss.msg = {"t": v.message, "ton": "ok"}
            st.rerun()
        if v.statut == "faux" and v.justes:
            # Les lettres justes sont écrites tout de suite dans la grille.
            _enregistrer(g, ecrire_positions(g, mot, v.justes))
        st.html(rendu.cases_verif(mot.reponse, v.saisie, v.justes))
        st.html(f'<div class="lcl-msg {"soft" if v.statut == "faux" else ""}">{v.message}</div>')
    if st.button("Fermer", key="fermer-verif"):
        st.rerun()


@st.dialog("Un indice", on_dismiss="rerun")
def dialogue_indice(mot: Mot, niveau: int, textes: list[str]) -> None:
    phrases = " ".join(s.strip().rstrip(". ") + "." for s in textes[: min(2, niveau)])
    sens = "Verticalement." if mot.dir == "V" else "Horizontalement."
    titre = "Un indice plus simple" if niveau > 1 else "Un indice"
    st.html(
        f'<p class="lcl-pop"><span class="lb">{titre} — {sens} {escape(mot.label)}</span> {escape(phrases)}</p>'
    )
    if st.button("J'ai compris", type="primary"):
        st.rerun()


@st.dialog("Terminer la grille")
def dialogue_terminer(g: Grille) -> None:
    st.write(f"Afficher toute la solution de la grille n°{g.n} ? Elle sera rangée dans vos grilles terminées.")
    a, b = st.columns(2)
    if a.button("Non, continuer", width="stretch"):
        st.rerun()
    if b.button("Oui, afficher", type="primary", width="stretch"):
        _enregistrer(g, tout_devoiler(g), celebrer=False)
        ss.msg = {"t": "Voici la solution complète de la grille.", "ton": ""}
        st.rerun()


@st.dialog("Réinitialiser la grille")
def dialogue_reinitialiser(g: Grille) -> None:
    st.write("Effacer toutes les lettres et les indices de cette grille ?")
    a, b = st.columns(2)
    if a.button("Non, garder", width="stretch"):
        st.rerun()
    if b.button("Oui, effacer", type="primary", width="stretch"):
        base.ecrire_progression(profil(), g.n, {"l": {}, "h": {}, "done": False})
        ss.msg = {"t": "La grille est de nouveau vierge.", "ton": ""}
        st.rerun()


@st.dialog("Grille terminée, bravo !")
def dialogue_bravo(g: Grille) -> None:
    st.write(f"La grille n°{g.n} est complète. Elle rejoint vos grilles terminées.")
    a, b = st.columns(2)
    if a.button("Voir la grille", width="stretch"):
        st.rerun()
    if b.button("Retour à mes grilles", type="primary", width="stretch"):
        retour()
        st.rerun()


# --- Page d'une grille -------------------------------------------------------


def demander_indice(g: Grille, mot: Mot, niveau: int) -> None:
    if niveau >= 2:
        _enregistrer(g, ecrire_mot(g, mot))
        ss.msg = {"t": "Le mot est dévoilé.", "ton": ""}
        return
    textes = base.lire_indice(g.n, mot.cle, mot.reponse)
    if not textes:
        try:
            with st.spinner("Je cherche un indice…"):
                textes = ecrire_indices(mot.reponse, mot.dir)
                # Enregistré tout de suite, avant tout autre appel Streamlit : un clic pendant
                # l'attente relance le script, mais l'indice payé n'est pas perdu.
                base.ecrire_indice(g.n, mot.cle, mot.reponse, textes)
        except ErreurIA as err:
            print(f"Échec des indices grille {g.n} {mot.cle} : {err}")  # journal du serveur
            ss.msg = {"t": err.message, "ton": "soft"}
            return
    _enregistrer(g, augmenter_indice(mot))
    ss.fenetre = {"type": "indice", "cle": mot.cle, "niveau": niveau + 1}
    ss.msg = {"t": "L'indice est aussi écrit sous la grille.", "ton": ""}


def clic_case(n: int) -> None:
    """Rappel du clic sur la grille : choisit le mot de la case, avant l'affichage des menus."""
    g = get_grille(n)
    valeur = getattr(ss.get(f"plateau-{n}"), "clicked", None)
    if not g or not valeur:
        return
    try:
        r, c = (int(x) for x in str(valeur).split(",")[:2])
    except ValueError:
        return
    sens = ss.get(f"sens-{n}") or "H"
    actuel = g.mot(ss.get(f"mot-{n}-{sens}") or "")
    case_actuelle = None
    if actuel:
        pos = ss.get(f"case-{n}-{actuel.cle}") or 0
        case_actuelle = actuel.cells[pos] if pos < len(actuel.cells) else None
    sens, mot = choisir_case(g, (r, c), sens, case_actuelle)
    if not mot:
        ss.msg = {"t": "Cette case n'appartient à aucun mot.", "ton": ""}
        return
    ss[f"sens-{n}"] = sens
    ss[f"mot-{n}-{sens}"] = mot.cle
    ss[f"case-{n}-{mot.cle}"] = mot.cells.index((r, c))
    ss.msg = {"t": "", "ton": ""}


def page_grille(n: int) -> None:
    g = get_grille(n)
    if not g:
        st.button("Mes grilles", icon=":material/arrow_back:", on_click=retour)
        st.html(
            '<div class="lcl-vide"><b>Cette grille n\'existe pas.</b> Revenez à la liste pour choisir une grille.</div>'
        )
        return

    e = base.etat(base.lire_progression(profil()), n)
    textes = base.lire_indices(n)
    gauche, droite = st.columns([3, 2], gap="large")

    with droite:
        st.button("Mes grilles", icon=":material/arrow_back:", on_click=retour)
        st.title(f"Grille n°{g.n}")
        sens = st.radio(
            "Sens du mot",
            ["H", "V"],
            format_func=lambda d: "→ Horizontal" if d == "H" else "↓ Vertical",
            horizontal=True,
            key=f"sens-{n}",
            on_change=effacer_message,
        )

        def nom_mot(cle: str) -> str:
            w = g.mot(cle)
            coche = "  ✓" if mot_complet(w, e) else ""
            return f"{w.label} — {len(w.reponse)} lettres   {lettres_du_mot(w, e)}{coche}"

        cle = st.selectbox(
            "Mot choisi",
            [w.cle for w in g.mots[sens]],
            index=None,
            format_func=nom_mot,
            placeholder="Touchez la grille ou choisissez ici",
            key=f"mot-{n}-{sens}",
            on_change=effacer_message,
            persist_state="session",  # garde le mot de chaque sens
        )
        mot = g.mot(cle) if cle else None
        case = None

        if mot:
            st.html(
                f'<p class="lcl-word"><b>{mot.ref} — {len(mot.reponse)} lettres</b></p>'
                f'<p class="lcl-motif">{lettres_du_mot(mot, e)}</p>'
            )
            pos = st.selectbox(
                "Case du mot",
                list(range(len(mot.cells))),
                format_func=lambda i: f"Lettre {i + 1} (ligne {romain(mot.cells[i][0] + 1)}, "
                f"colonne {mot.cells[i][1] + 1})",
                key=f"case-{n}-{mot.cle}",
                on_change=effacer_message,
                persist_state="session",
            )
            case = mot.cells[pos]
            niveau = int(e["h"].get(mot.cle, 0))

            if st.button("Vérifier mon mot", icon=":material/edit:", width="stretch"):
                dialogue_verifier(g, mot)
            if st.button(libelle_indice(niveau), icon=":material/lightbulb:", width="stretch"):
                demander_indice(g, mot, niveau)
                st.rerun()
            if st.button("Dévoiler cette lettre", icon=":material/visibility:", width="stretch"):
                _enregistrer(g, ecrire_positions(g, mot, [pos]))
                ss.msg = {"t": "La lettre est dévoilée.", "ton": ""}
                st.rerun()

        texte = ss.msg["t"] or (
            "Touchez une autre case pour changer de mot, ou la même case pour changer de sens."
            if mot
            else "Touchez une case de la grille pour choisir un mot."
        )
        st.html(f'<div class="lcl-msg {ss.msg["ton"]}" aria-live="polite">{texte}</div>')

        actifs = set()
        if case:
            actifs = {w.cle for w in g.par_case[case].values() if w}
        st.html(rendu.liste_indices(g, e["h"], textes, actifs))

        if e["done"]:
            if st.button("Réinitialiser la grille", icon=":material/restart_alt:"):
                dialogue_reinitialiser(g)
        elif st.button("Terminer la grille", icon=":material/flag:"):
            dialogue_terminer(g)

    with gauche:
        PLATEAU(
            data=rendu.plateau(g, e["l"], mot, case),
            key=f"plateau-{n}",
            on_clicked_change=functools.partial(clic_case, n),
        )

    # Fenêtre demandée par l'action précédente (indice ou grille terminée).
    fenetre = ss.fenetre
    ss.fenetre = None
    if fenetre and fenetre["type"] == "bravo":
        dialogue_bravo(g)
    elif fenetre and fenetre["type"] == "indice":
        w = g.mot(fenetre["cle"])
        t = textes.get(cle_indice(w)) if w else None
        if w and t:
            dialogue_indice(w, fenetre["niveau"], t)


# --- Point d'entrée ----------------------------------------------------------

n = route()
if n is None:
    accueil()
else:
    page_grille(n)
