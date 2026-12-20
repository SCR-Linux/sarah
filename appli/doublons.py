"""Détection des contacts en double dans l'annuaire de Sarah (sans Qt, donc testable seule).

Règle : un contact B est un doublon d'un contact A (et peut être supprimé) quand
- ils ont la même identité (prénom + nom mis bout à bout, société), sans tenir compte des majuscules ni des accents
  (« Abel » « Fribour » et « Abel Fribour » écrit dans le seul prénom sont la même personne) ;
- ET tout ce que B contient (numéros, e-mails, note) se retrouve chez A.
Le type d'un numéro (mobile, fixe…) et sa mise en forme (« 06 12… » ou « +33 6 12… ») ne comptent pas.
Dans le doute, rien n'est supprimé.
"""

import unicodedata

from .contact import Contact, cle_numero, sans_accents
from .numero import filtrer

# Types considérés comme des lignes fixes (pour repérer un « fixe » qui commence par 06 ou 07)
TYPES_FIXES = ("domicile", "travail")


def cle_numero_stricte(numero: str) -> tuple[str, str]:
    """Clé d'égalité stricte d'un numéro.

    « 06 12 34 56 78 », « +33 6 12 34 56 78 », « 0033 6 12 34 56 78 » et « +33 (0)6 12 34 56 78 » ont la même clé.
    Un numéro d'un autre pays (« +32… ») n'est jamais égal à un numéro français ; un numéro sans préfixe (« 3615 »,
    « 623456789 ») n'est égal qu'à lui-même ; les codes avec * ou # sont comparés tels quels.
    """
    brut = filtrer(numero)
    if not brut or "*" in brut or "#" in brut:
        return ("brut", brut)
    international = brut.startswith("+") or brut.startswith("00")
    chiffres = "".join(c for c in brut if c.isdigit())
    if brut.startswith("00"):
        chiffres = chiffres[2:]
    if international:
        if chiffres.startswith("33") and len(chiffres) > 2:
            national = chiffres[2:]
            # « +33 (0)6… » : le 0 de trop est ignoré
            if national.startswith("0"):
                national = national[1:]
            return ("33", national) if national else ("brut", brut)
        return ("autre", chiffres)
    if brut.startswith("0") and len(chiffres) > 1:
        return ("33", chiffres[1:])
    return ("local", chiffres)


def _ecriture(numero: str) -> int:
    """Longueur du numéro tel qu'il est écrit (plus c'est court, plus c'est lisible)."""
    return len(filtrer(numero))


def _incoherences_types(contact: Contact) -> int:
    """Nombre de numéros français dont le type contredit le préfixe (un « fixe » en 06/07, un « mobile » en 01 à 05 ou 09)."""
    total = 0
    for numero in contact.numeros:
        pays, national = cle_numero_stricte(numero["numero"])
        if pays != "33" or not national:
            continue
        mobile = national[0] in "67"
        fixe = national[0] in "123459"
        if (numero["type"] == "mobile" and fixe) or (numero["type"] in TYPES_FIXES and mobile):
            total += 1
    return total


def _qualite_nom(contact: Contact) -> int:
    """Soin de l'écriture du nom : une majuscule initiale par mot et chaque lettre accentuée comptent pour 1."""
    texte = " ".join((contact.prenom, contact.nom, contact.societe))
    majuscules = sum(1 for mot in texte.split() if mot[:1].isupper())
    accents = sum(1 for c in texte if unicodedata.normalize("NFD", c) != c)
    return majuscules + accents


def _identite(contact: Contact) -> tuple:
    """Identité : prénom + nom mis bout à bout (« Abel » + « Fribour » = « Abel Fribour » écrit dans le seul prénom), et société."""
    return (sans_accents(" ".join(f"{contact.prenom} {contact.nom}".split())), sans_accents(" ".join(contact.societe.split())))


def _note(contact: Contact) -> str:
    return " ".join(contact.note.split()).casefold()


def _contenu(contact: Contact) -> tuple[frozenset, frozenset, str]:
    """(numéros, e-mails, note) d'un contact, réduits à l'essentiel pour la comparaison."""
    return (
        frozenset(cle_numero_stricte(n["numero"]) for n in contact.numeros),
        frozenset(e.casefold() for e in contact.emails),
        _note(contact),
    )


def _quantite(contact: Contact) -> int:
    numeros, emails, note = _contenu(contact)
    return len(numeros) + len(emails) + (1 if note else 0)


def _contenu_dans(b: Contact, a: Contact) -> bool:
    """Vrai si tout ce que contient B se retrouve chez A. Un contact sans numéro n'est jamais jugé inclus dans un contact qui en a."""
    numeros_b, emails_b, note_b = _contenu(b)
    numeros_a, emails_a, note_a = _contenu(a)
    if not numeros_b and numeros_a:
        return False
    return numeros_b <= numeros_a and emails_b <= emails_a and (not note_b or note_b == note_a)


def _prefere(contact: Contact) -> tuple:
    """Clé de préférence entre deux contacts équivalents : plus petit = à garder.

    Nom mieux écrit, numéros écrits plus court, types cohérents, contact déjà lié au téléphone, puis le plus ancien.
    """
    return (
        -_qualite_nom(contact),
        # À écriture égale, on garde le contact dont le nom est bien réparti entre prénom et nom
        -sum(1 for champ in (contact.prenom, contact.nom) if champ.strip()),
        sum(_ecriture(n["numero"]) for n in contact.numeros),
        _incoherences_types(contact),
        0 if contact.tel_id else 1,
        contact.cree,
        contact.id,
    )


def planifier(contacts: list[Contact]) -> list[tuple[Contact, Contact]]:
    """Renvoie les suppressions à faire, sous la forme [(contact gardé, contact supprimé)], sans rien modifier.

    Les contacts « Sans nom » ne sont jamais touchés. Un contact supprimé ne peut pas servir de référence ensuite.
    """
    groupes: dict[tuple, list[Contact]] = {}
    for contact in contacts:
        if not contact.sans_nom:
            groupes.setdefault(_identite(contact), []).append(contact)
    plan: list[tuple[Contact, Contact]] = []
    for groupe in groupes.values():
        restants = list(groupe)
        while len(restants) > 1:
            # Les moins complets d'abord ; à contenu égal, les moins préférés d'abord
            ordre = sorted(restants, key=_prefere, reverse=True)
            ordre.sort(key=_quantite)
            trouve = None
            for b in ordre:
                for a in sorted((c for c in restants if c is not b), key=lambda c: (-_quantite(c), _prefere(c))):
                    if _contenu_dans(b, a):
                        trouve = (a, b)
                        break
                if trouve:
                    break
            if trouve is None:
                break
            plan.append(trouve)
            restants.remove(trouve[1])
    return plan


def cles_numeros(contact: Contact) -> set[str]:
    """Clés de tous les numéros d'un contact (les 9 derniers chiffres) ; un numéro sans chiffre n'a pas de clé."""
    return {cle_numero(n["numero"]) for n in contact.numeros if cle_numero(n["numero"])}


def prochaine_paire(contacts: list[Contact], traites: set[str]) -> tuple[Contact, Contact] | None:
    """Prochaine paire de « doublons par numéros » : deux contacts non traités qui ont un numéro en commun.

    On cherche le premier contact (dans l'ordre de la liste) qui partage un numéro avec un contact non traité placé avant lui.
    Quand un contact est traité (gardé ou supprimé), l'autre reste en jeu et se compare au doublon suivant.
    """
    premier_pour_cle: dict[str, Contact] = {}
    for contact in contacts:
        if contact.id in traites:
            continue
        cles = cles_numeros(contact)
        for cle in sorted(cles):
            autre = premier_pour_cle.get(cle)
            if autre is not None and autre.id != contact.id:
                return autre, contact
        for cle in cles:
            premier_pour_cle.setdefault(cle, contact)
    return None
