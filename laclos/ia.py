"""Écrit les deux indices d'un mot avec Claude (SDK Anthropic officiel).

Modèle : Claude Sonnet 5.5 (`claude-sonnet-5-5`) par défaut, modifiable avec LACLOS_MODEL.
Identifiants : ANTHROPIC_API_KEY (ou un profil `ant auth login`), lus par le client Anthropic.
"""

from __future__ import annotations

import json
import os
import re

import anthropic

from .grille import normaliser

MODELE_PAR_DEFAUT = "claude-sonnet-5-5"

CONSIGNE = """Tu aides des personnes âgées qui font les grilles de mots croisés de Michel Laclos (« Super Mots croisés »).
On te donne la réponse exacte d'une case-mot de la grille. Tu écris deux indices en français :
- "moyen" : une définition de mots croisés classique, élégante, de difficulté moyenne (pas un jeu de mots obscur).
- "simple" : un indice très facile et explicite pour une personne très âgée, qui mène presque directement à la réponse (synonyme courant, contexte clair, éventuellement la première lettre).
Règles :
- Ne jamais écrire la réponse elle-même, ni un mot de la même famille qui la donne entièrement.
- Chez Laclos, beaucoup de réponses ne sont pas des mots du dictionnaire : abréviations, sigles, symboles chimiques, chiffres romains, initiales, mots écrits à l'envers, morceaux de mots, mots étrangers, noms propres. Dans ce cas, dis-le dans l'indice simple (par ex. « Abréviation de… », « … lu à l'envers », « Début de… », « Initiales de… »).
- Chaque indice : une seule phrase courte, sans guillemets autour, sans numéro, terminée par un point."""

# Sortie structurée : le modèle renvoie exactement cet objet JSON.
SCHEMA = {
    "type": "object",
    "properties": {"moyen": {"type": "string"}, "simple": {"type": "string"}},
    "required": ["moyen", "simple"],
    "additionalProperties": False,
}

MESSAGES = {
    "quota": "L'aide aux indices est très demandée en ce moment. Réessayez un peu plus tard, ou dévoilez une lettre.",
    "acces": "L'aide aux indices n'est pas disponible pour l'instant. Vous pouvez dévoiler une lettre ou le mot.",
    "indisponible": "Je n'ai pas réussi à écrire cet indice. Touchez de nouveau le bouton pour réessayer.",
}


class ErreurIA(Exception):
    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code  # "quota" | "acces" | "indisponible"

    @property
    def message(self) -> str:
        return MESSAGES.get(self.code, MESSAGES["indisponible"])


def modele() -> str:
    return os.environ.get("LACLOS_MODEL") or MODELE_PAR_DEFAUT


def nettoyer(texte: object) -> str:
    s = re.sub(r"\s+", " ", str(texte or "")).strip()
    s = re.sub(r'^["«\s]+|["»\s]+$', "", s)
    if not s:
        return ""
    s = s[0].upper() + s[1:]
    return s if re.search(r"[.!?…)]$", s) else s + "."


def _client() -> anthropic.Anthropic:
    # Comme l'original (45 s) : l'attente reste courte pour la personne qui joue.
    return anthropic.Anthropic(timeout=45, max_retries=1)


def ecrire_indices(reponse: str, sens: str, client: anthropic.Anthropic | None = None) -> list[str]:
    """Renvoie [indice moyen, indice simple] pour la réponse donnée."""
    client = client or _client()
    try:
        rep = client.beta.messages.create(
            model=modele(),
            max_tokens=100000,
            system=CONSIGNE,
            messages=[
                {
                    "role": "user",
                    "content": f"Réponse : {reponse} ({len(reponse)} lettres, mot "
                    f"{'horizontal' if sens == 'H' else 'vertical'}).",
                }
            ],
            # Tâche courte : peu de réflexion suffit.
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            # Si le modèle décline par prudence, l'API relance sur le modèle de repli prévu.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.RateLimitError as e:
        raise ErreurIA("quota", f"Limite de requêtes de l'IA atteinte : {e}") from e
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
        raise ErreurIA("acces", f"Accès IA refusé : {e}") from e
    except anthropic.APIStatusError as e:
        raise ErreurIA("indisponible", f"IA en erreur ({e.status_code}) : {e}") from e
    except anthropic.APIConnectionError as e:
        raise ErreurIA("indisponible", f"Appel IA impossible : {e}") from e
    except anthropic.AnthropicError as e:  # réponse illisible, etc.
        raise ErreurIA("indisponible", f"IA en erreur : {e}") from e
    except TypeError as e:
        # Le client lève TypeError quand aucun identifiant n'est configuré ;
        # toute autre TypeError est un défaut du code et doit remonter.
        if "authentication" not in str(e).lower():
            raise
        raise ErreurIA("acces", f"Accès IA non configuré : {e}") from e

    if rep.stop_reason == "refusal":
        raise ErreurIA("indisponible", "L'IA a décliné la demande")
    if rep.stop_reason == "max_tokens":
        raise ErreurIA("indisponible", "Réponse IA tronquée")
    texte = "".join(b.text for b in rep.content if b.type == "text")
    try:
        obj = json.loads(texte)
    except json.JSONDecodeError as e:
        raise ErreurIA("indisponible", f"JSON IA invalide : {texte[:200]}") from e
    if not isinstance(obj, dict):
        raise ErreurIA("indisponible", f"JSON IA inattendu : {texte[:200]}")
    moyen, simple = nettoyer(obj.get("moyen")), nettoyer(obj.get("simple"))
    if not moyen or not simple:
        raise ErreurIA("indisponible", "Indices vides")
    # Ne jamais montrer un indice qui écrit la réponse en toutes lettres.
    if len(reponse) >= 4 and (reponse in normaliser(moyen) or reponse in normaliser(simple)):
        raise ErreurIA("indisponible", "L'indice contenait la réponse")
    return [moyen, simple]
