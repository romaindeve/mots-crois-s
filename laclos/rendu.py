"""Rendu HTML de la grille, des miniatures et des indices (affichage seulement)."""

from __future__ import annotations

import base64
from html import escape

from .grille import Grille, Mot, romain
from .jeu import cle_case, cle_indice

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Figtree:wght@400;500&family=Newsreader:opsz,wght@6..72,400;6..72,500;6..72,600&display=swap');
:root {
  --bg: #f7f4ee; --card: #fdfbf7; --raised: #efe9df;
  --t1: #1f1b16; --t2: #4f473d; --line: rgba(31, 27, 22, .12);
  --ink: #1f1b16; --mark: #ffe47a; --markd: #f2c230; --ok: #2d6e45; --soft: #b4532a;
  --serif: "Newsreader", ui-serif, Georgia, "Times New Roman", serif;
  --sans: "Figtree", ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
}
.stApp { background: var(--bg); }
.stApp, .stApp p, .stApp button, .stApp input, .stApp label { font-family: var(--sans); }
.stApp h1, .stApp h2, .stApp h3 { font-family: var(--serif) !important; font-weight: 500 !important; color: var(--t1); }
.stApp p, .stApp label, .stApp li { font-size: 1.15rem; }
.stButton button { min-height: 3.2rem; font-size: 1.15rem; border-radius: 12px; }
.lcl-sub { color: var(--t2); font-size: 1.2rem; margin-top: -.6rem; }
.lcl-sec { font-family: var(--serif); font-size: 2rem; font-weight: 500; margin: 2rem 0 1rem;
  padding-bottom: .5rem; border-bottom: 2px solid var(--ink); }
.lcl-vide { color: var(--t2); padding: 1.2rem 1.4rem; background: var(--card);
  border: 1px dashed rgba(31, 27, 22, .25); border-radius: 16px; }
.lcl-card { background: var(--card); border: 1px solid var(--line); border-radius: 16px; padding: 1rem;
  margin-bottom: .5rem; }
.lcl-card h3 { margin: 0 0 .6rem; font-size: 1.5rem; }
.lcl-meta { color: var(--ok); font-weight: 500; margin-top: .4rem; }
.lcl-mini { width: 100%; height: auto; display: block; border: 2px solid var(--ink); border-radius: 4px; background: #fff; }
.lcl-word { font-family: var(--serif); font-size: 1.6rem; margin: .2rem 0 .4rem; }
.lcl-word b { font-weight: 500; background: var(--mark); padding: 0 .4rem; border-radius: 4px; }
.lcl-motif { font-family: var(--serif); font-size: 1.8rem; letter-spacing: .25em; color: var(--t1); }
.lcl-msg { padding: .9rem 1.1rem; border-radius: 12px; background: var(--card); border: 1px solid var(--line);
  font-size: 1.15rem; margin: .6rem 0; }
.lcl-msg.ok { border-color: rgba(45, 110, 69, .5); color: var(--ok); }
.lcl-msg.soft { border-color: rgba(180, 83, 42, .4); color: var(--soft); }
.lcl-defs { font-family: var(--serif); font-size: 1.35rem; line-height: 1.5; margin-top: 1rem; }
.lcl-defs h4 { font-family: var(--serif); font-weight: 600; font-size: 1.35rem; margin: 1rem 0 .3rem; }
.lcl-defs p { margin: 0 0 .3rem; padding: 0 .3rem; border-radius: 4px; }
.lcl-defs p.actif { background: var(--mark); }
.lcl-defs .lb { font-weight: 600; }
.lcl-defs .none { font-family: var(--sans); color: var(--t2); font-size: 1.1rem; }
.lcl-pop { font-family: var(--serif); font-size: 1.6rem; line-height: 1.45; color: var(--t1); }
.lcl-pop .lb { font-weight: 600; }
.lcl-bxs { display: flex; gap: 6px; flex-wrap: wrap; margin: .6rem 0; }
.lcl-bx { width: 2.6rem; height: 2.6rem; border: 2px solid var(--ink); background: #fff; display: flex;
  align-items: center; justify-content: center; font-family: var(--serif); font-size: 1.5rem; border-radius: 4px; }
.lcl-bx.ok { background: #e6f0e8; border-color: rgba(45, 110, 69, .6); color: var(--ok); }
</style>
"""


# Grille cliquable : composant Streamlit (st.components.v2), styles isolés dans son shadow DOM.
CSS_PLATEAU = """
.lcl-board-wrap { container-type: inline-size; width: 100%; max-width: 820px; }
.lcl-board { display: grid; width: 100%; user-select: none; -webkit-user-select: none; }
.lab { display: flex; align-items: center; justify-content: center;
  font-family: "Newsreader", ui-serif, Georgia, serif; color: #4f473d; font-size: clamp(9px, 2.6cqw, 18px); }
.cell { aspect-ratio: 1; border-right: 1px solid #8c8478; border-bottom: 1px solid #8c8478; background: #fff;
  display: flex; align-items: center; justify-content: center; font-family: "Newsreader", ui-serif, Georgia, serif;
  font-size: clamp(9px, 3.2cqw, 30px); line-height: 1; color: #1f1b16; box-sizing: border-box;
  -webkit-tap-highlight-color: transparent; }
.cell[data-r] { cursor: pointer; }
.cell[data-r]:hover { background: #fbf3d0; }
.cell[data-r]:focus-visible { outline: 3px solid #1d4f9c; outline-offset: -3px; }
.cell.blk { background: #1f1b16; }
.cell.inw, .cell.inw:hover { background: #ffe47a; }
.cell.cur, .cell.cur:hover { background: #f2c230; box-shadow: inset 0 0 0 3px #1f1b16; }
"""

# Envoie la case touchée à Python (valeur ponctuelle « clicked » : "r,c", plus un compteur
# pour qu'un second clic sur la même case compte aussi).
JS_PLATEAU = """
export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  let hote = parentElement.querySelector(".lcl-hote");
  if (!hote) {
    hote = document.createElement("div");
    hote.className = "lcl-hote";
    parentElement.appendChild(hote);
  }
  hote.innerHTML = data;
  let n = 0;
  const choisir = (el) => { n += 1; setTriggerValue("clicked", el.dataset.r + "," + el.dataset.c + "," + n); };
  hote.onclick = (e) => {
    const el = e.target.closest(".cell[data-r]");
    if (el) choisir(el);
  };
  hote.onkeydown = (e) => {
    const el = e.target.closest(".cell[data-r]");
    if (el && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); choisir(el); }
  };
}
"""


def plateau(g: Grille, lettres: dict[str, str], mot: Mot | None, case: tuple[int, int] | None) -> str:
    surligne = {cle_case(r, c) for r, c in mot.cells} if mot else set()
    morceaux = ['<div class="lcl-board-wrap"><div class="lcl-board" style="grid-template-columns: '
                f'1.8fr repeat({g.cols}, 1fr);" role="grid" aria-label="Grille n°{g.n}">', "<div></div>"]
    morceaux += [f'<div class="lab">{c + 1}</div>' for c in range(g.cols)]
    bord = "2px solid #1f1b16"
    for r, ligne in enumerate(g.sol):
        morceaux.append(f'<div class="lab">{romain(r + 1)}</div>')
        for c, ch in enumerate(ligne):
            style = []
            if c == 0:
                style.append(f"border-left:{bord}")
            if r == 0:
                style.append(f"border-top:{bord}")
            if c == g.cols - 1:
                style.append(f"border-right:{bord}")
            if r == g.rows - 1:
                style.append(f"border-bottom:{bord}")
            k = cle_case(r, c)
            cl = "cell"
            if ch == "#":
                cl += " blk"
            else:
                if k in surligne:
                    cl += " inw"
                if case == (r, c):
                    cl += " cur"
            if ch == "#":
                morceaux.append(f'<div class="{cl}" style="{";".join(style)}"></div>')
                continue
            contenu = escape(lettres.get(k, ""))
            libelle = f"Ligne {romain(r + 1)}, colonne {c + 1}" + (f", lettre {contenu}" if contenu else "")
            morceaux.append(
                f'<div class="{cl}" style="{";".join(style)}" data-r="{r}" data-c="{c}" role="button" '
                f'tabindex="0" aria-label="{libelle}">{contenu}</div>'
            )
    morceaux.append("</div></div>")
    return "".join(morceaux)


def miniature(g: Grille, lettres: dict[str, str]) -> str:
    w, h = g.cols * 10, g.rows * 10
    traits = "".join(f"M{i * 10} 0V{h}" for i in range(1, g.cols)) + "".join(
        f"M0 {i * 10}H{w}" for i in range(1, g.rows)
    )
    corps = []
    for r, ligne in enumerate(g.sol):
        for c, ch in enumerate(ligne):
            if ch == "#":
                corps.append(f'<rect x="{c * 10}" y="{r * 10}" width="10" height="10" fill="#1f1b16"/>')
            elif lettres.get(cle_case(r, c)):
                corps.append(
                    f'<text x="{c * 10 + 5}" y="{r * 10 + 8}" font-size="8" text-anchor="middle" fill="#4f473d" '
                    f'font-family="Newsreader, Georgia, serif">{escape(lettres[cle_case(r, c)])}</text>'
                )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}"><rect width="{w}" height="{h}" fill="#fff"/>'
        f'{"".join(corps)}<path d="{traits}" stroke="#c9c2b6" stroke-width=".5"/></svg>'
    )
    # st.html retire le SVG en ligne : on le passe en image.
    data = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f'<img class="lcl-mini" alt="" src="data:image/svg+xml;base64,{data}">'


def liste_indices(g: Grille, niveaux: dict[str, int], textes: dict[str, list[str]], actifs: set[str]) -> str:
    blocs = []
    for d, titre in (("H", "Horizontalement."), ("V", "Verticalement.")):
        mots = [w for w in g.mots[d] if niveaux.get(w.cle, 0) > 0]
        if not mots:
            continue
        lignes = []
        for w in mots:
            t = textes.get(cle_indice(w))
            phrase = " ".join(t[: min(2, niveaux[w.cle])]) if t else "…"
            cl = ' class="actif"' if w.cle in actifs else ""
            lignes.append(f'<p{cl}><span class="lb">{escape(w.label)}</span> {escape(phrase)}</p>')
        blocs.append(f"<h4>{titre}</h4>{''.join(lignes)}")
    if not blocs:
        return '<div class="lcl-defs"><p class="none">Les indices que vous demandez s\'afficheront ici.</p></div>'
    return f'<div class="lcl-defs">{"".join(blocs)}</div>'


def cases_verif(reponse: str, saisie: str, justes: list[int]) -> str:
    boites = []
    for i in range(len(reponse)):
        cl = "lcl-bx ok" if i in justes else "lcl-bx"
        boites.append(f'<span class="{cl}">{escape(saisie[i]) if i < len(saisie) else ""}</span>')
    return f'<div class="lcl-bxs" aria-hidden="true">{"".join(boites)}</div>'
