# Super Mots croisés 1 – Michel Laclos (version Streamlit)

Version autonome du compagnon de tablette, en une seule application Streamlit.
Elle ne dépend ni du frontend React (`src/`), ni du backend Node (`backend/`), ni de Postgres :
tout tient dans ce dossier.

| Brique d'origine | Ici |
|---|---|
| Frontend React / Vite (`src/`) | `app.py` (interface Streamlit) et `laclos/rendu.py` (grille en HTML) |
| Découpage des grilles (`src/lib/grid.js`) | `laclos/grille.py` (même résultat sur les 8 grilles) |
| Règles du jeu (`src/pages/Grille.jsx`) | `laclos/jeu.py` |
| Backend Node + Postgres (table `indices`) | `laclos/base.py`, base SQLite `data/laclos.db` |
| Progression dans le `localStorage` | table `progression` de la même base, par profil |
| Passerelle IA compatible OpenAI (`backend/llm.js`) | `laclos/ia.py`, SDK Anthropic, **Claude Sonnet 5.5** (`claude-sonnet-5-5`) |
| Identité (`/me`, `/logout`) | remplacée par un profil par appareil, modifiable dans la barre latérale |

## Lancer

```sh
cd streamlit-app
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...      # ou : ant auth login
.venv/bin/streamlit run app.py
```

L'application s'ouvre sur http://localhost:8501. Sans clé, tout fonctionne sauf l'écriture
de nouveaux indices : l'application le dit et propose de dévoiler une lettre ou le mot.

Sur Streamlit Community Cloud, copiez `.streamlit/secrets.toml.example` en `.streamlit/secrets.toml`
(fichier ignoré par git) ou déclarez `ANTHROPIC_API_KEY` dans les secrets de l'application.

## Réglages

| Variable | Rôle | Par défaut |
|---|---|---|
| `ANTHROPIC_API_KEY` | Clé de l'API Claude (ou profil `ant auth login`) | aucune |
| `LACLOS_MODEL` | Modèle qui écrit les indices | `claude-sonnet-5-5` |
| `LACLOS_DB` | Fichier SQLite | `data/laclos.db` |

## Fonctionnement

- **Accueil** : grilles rangées en « En cours », « À commencer » et « Terminées », avec miniature.
- **Grille** : toucher une case choisit son mot dans le sens en cours (ou dans l'autre sens si la
  case n'a pas de mot dans celui-ci) ; toucher de nouveau la même case change de sens. Le mot est
  surligné et la case touchée encadrée. Les listes « Mot choisi » et « Case du mot » restent
  disponibles. La grille est un composant `st.components.v2` (HTML et JavaScript en ligne).
  Actions : vérifier son mot (les lettres justes sont écrites dans la grille), un indice,
  un indice plus simple, puis dévoiler le mot ; dévoiler une lettre ; terminer ou réinitialiser la grille.
- **Indices** : écrits par Claude la première fois qu'on les demande (sortie JSON structurée, effort
  `low`, repli serveur `fallbacks="default"` si le modèle décline), puis gardés en base et réutilisés
  pour tous les profils. Un indice qui contient la réponse est refusé.
- **Profil** : chaque appareil reçoit un profil (« Tablette-XXXX »), que son navigateur retient
  dans le `localStorage`, comme la progression de l'app d'origine. Le nom est aussi dans l'adresse
  de la page et se change dans la barre latérale : sur un autre appareil, taper le même nom
  permet de retrouver ses grilles. Les écritures d'un même profil sont faites en transaction.

## Hébergement

La base SQLite est un fichier local. Sur Streamlit Community Cloud, les fichiers écrits pendant
l'exécution sont perdus à chaque redémarrage de l'application : la progression et les indices
déjà écrits disparaissent alors. Pour un usage durable, hébergez l'app sur une machine avec
un disque persistant et pointez `LACLOS_DB` vers ce disque.

Grilles : `data/grilles.json` (copie de `src/data/grilles.json`), tableau de
`{ "n": 13, "solution": ["MARELLE#OS", ...] }`, `#` pour une case noire.

## Tests

```sh
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

Les tests couvrent la grille, les règles, la base et la couche IA avec un client simulé
(aucun appel réseau).
