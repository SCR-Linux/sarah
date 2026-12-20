"""Lecture sûre des numéros venant de l'extérieur : liens tel:, arguments de la ligne de commande (sans Qt)."""

import re
from urllib.parse import unquote

from .numero import filtrer

# Longueur maximale d'un numéro accepté (comme dans l'annuaire)
LONGUEUR_MAX = 32
# Un numéro déjà nettoyé : seuls ces caractères sont permis
_NUMERO_PROPRE = re.compile(r"[0-9+*#]{1,%d}" % LONGUEUR_MAX)

ACTIONS = ("appeler", "ajouter", "lien")


def numero_propre(texte: str) -> str | None:
    """Numéro nettoyé (chiffres, + * #) ou None s'il est vide ou trop long ; les autres caractères sont retirés."""
    brut = filtrer(texte or "")
    return brut if _NUMERO_PROPRE.fullmatch(brut) else None


def numero_depuis_lien(lien: str) -> str | None:
    """Numéro d'un lien « tel:… » ou « callto:… » (paramètres après « ; », « , » ou « ? » ignorés), ou None."""
    lien = (lien or "").strip()
    schema, _, reste = lien.partition(":")
    if schema.lower() not in ("tel", "callto") or not reste:
        return None
    reste = unquote(reste[:200]).removeprefix("//")
    for coupure in (";", "?", ","):
        reste = reste.split(coupure, 1)[0]
    return numero_propre(reste)


def action_depuis_arguments(arguments: list[str]) -> tuple[str, str] | None:
    """Action demandée sur la ligne de commande : (« appeler » | « ajouter » | « lien », numéro) ou None.

    Formes : « --appeler NUMERO », « --ajouter NUMERO » ou un lien « tel:NUMERO » (cas d'un clic sur un lien d'appel).
    """
    for position, argument in enumerate(arguments):
        if argument in ("--appeler", "--ajouter") and position + 1 < len(arguments):
            numero = numero_propre(arguments[position + 1])
            if numero:
                return argument[2:], numero
        elif argument.lower().startswith(("tel:", "callto:")):
            numero = numero_depuis_lien(argument)
            if numero:
                return "lien", numero
    return None
