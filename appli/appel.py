"""Appels téléphoniques : lecture de l'état du téléphone et envoi des actions (sans Qt, donc testable seule)."""

import re
import subprocess
import time
from urllib.parse import quote

from . import reseau
from .commande import OutilAbsent, lancer as _lancer
from .etats import ETAT_EN_APPEL, ETAT_REPOS, ETAT_SONNE
from .numero import LONGUEUR_MAX, filtrer
from .reseau import ERREUR, OK, Resultat

# Actions possibles
APPELER = "appeler"
DECROCHER = "décrocher"
RACCROCHER = "raccrocher"
MUTE = "mute"
# Action interne : remet le micro du téléphone en marche s'il est resté coupé (début et fin d'appel)
CORRIGER_MICRO = "micro"

# Messages de réussite de l'action M : l'état réel du micro
MICRO_COUPE = "micro coupé"
MICRO_ACTIF = "micro actif"

# Délai maximal d'une commande envoyée au téléphone, en secondes
DELAI_ACTION = 8

# Un numéro à composer : uniquement des chiffres, + * #, entre 1 et 32 caractères
_MOTIF_NUMERO = re.compile(r"[0-9+*#]{1,%d}" % LONGUEUR_MAX)

# Lignes utiles de « dumpsys telephony.registry » (une ligne par carte SIM : on garde l'ordre)
_MOTIF_ETAT = re.compile(r"mCallState\s*=\s*(\d+)")
_MOTIF_NUMERO_ENTRANT = re.compile(r"mCallIncomingNumber\s*=\s*(\S*)")


def lire_etat(sortie: str) -> tuple[int, str]:
    """Lit (état, numéro de l'appelant) dans la sortie de dumpsys ; l'état le plus élevé des cartes SIM l'emporte.

    Le numéro est une donnée non fiable : il est filtré, et vide s'il est absent.
    """
    etats = [int(valeur) for valeur in _MOTIF_ETAT.findall(sortie)]
    numeros = [filtrer(valeur) for valeur in _MOTIF_NUMERO_ENTRANT.findall(sortie)]
    # Aucune ligne reconnue : on considère qu'il n'y a pas d'appel
    if not etats:
        return ETAT_REPOS, ""
    etat = max(etats)
    # État inconnu (ni 0, ni 1, ni 2) : traité comme « pas d'appel »
    if etat not in (ETAT_REPOS, ETAT_SONNE, ETAT_EN_APPEL):
        return ETAT_REPOS, ""
    # Le numéro n'existe que pendant la sonnerie
    if etat != ETAT_SONNE:
        return etat, ""
    # Même nombre de lignes : le numéro de la carte qui sonne ; sinon le premier numéro non vide
    if len(numeros) == len(etats):
        numero = numeros[etats.index(etat)]
        if numero:
            return etat, numero
    return etat, next((n for n in numeros if n), "")


def lire_telephone(ip: str) -> tuple[int, str, bool] | None:
    """Interroge le téléphone. Renvoie (état, numéro, téléphone joignable) ; None si la lecture a échoué."""
    liaison = reseau.liaison_actuelle(ip)
    # Pas de liaison : pas d'appel connu, et le téléphone n'est pas joignable
    if liaison is None or liaison[1] != "device":
        return ETAT_REPOS, "", False
    try:
        code, sortie = _lancer(["adb", "-s", liaison[0], "shell", "dumpsys", "telephony.registry"], reseau.DELAI_COURT)
    except (OutilAbsent, subprocess.TimeoutExpired):
        return None
    if code != 0:
        return None
    etat, numero = lire_etat(sortie)
    return etat, numero, True


# Ligne de « dumpsys audio » sur le micro, par exemple :
# « mic mute FromSwitch=false FromRestrictions=false FromApi=false from system=true »
_MOTIF_LIGNE_MICRO = re.compile(r"mic mute[^\n]*", re.IGNORECASE)
_MOTIF_VALEUR = re.compile(r"=(true|false)", re.IGNORECASE)


def lire_micro_coupe(sortie: str) -> bool | None:
    """Dit si le micro du téléphone est coupé d'après dumpsys audio ; None si la ligne est introuvable."""
    ligne = _MOTIF_LIGNE_MICRO.search(sortie)
    if ligne is None:
        return None
    valeurs = [valeur.lower() for valeur in _MOTIF_VALEUR.findall(ligne.group(0))]
    if not valeurs:
        return None
    # Coupé dès qu'une des valeurs de la ligne est vraie (interrupteur, restriction, appli, système)
    return "true" in valeurs


def _micro_coupe(identifiant: str) -> bool | None:
    """Interroge le téléphone sur l'état réel de son micro (None si on ne sait pas)."""
    try:
        code, sortie = _lancer(["adb", "-s", identifiant, "shell", "dumpsys", "audio"], DELAI_ACTION)
    except (OutilAbsent, subprocess.TimeoutExpired):
        return None
    return lire_micro_coupe(sortie) if code == 0 else None


def numero_valide(numero: str) -> bool:
    """Vrai si le numéro ne contient que des chiffres, + * # (jamais autre chose : le téléphone relit la commande)."""
    return _MOTIF_NUMERO.fullmatch(numero) is not None


def commande(action: str, identifiant: str, numero: str = "") -> list[str]:
    """Construit la commande adb d'une action. Lève ValueError si l'action ou le numéro est invalide."""
    base = ["adb", "-s", identifiant, "shell"]
    if action == APPELER:
        if not numero_valide(numero):
            raise ValueError("Numéro invalide")
        # Tout caractère spécial (+ * #) est encodé en %XX : rien d'interprétable par le shell du téléphone
        return base + ["am", "start", "-a", "android.intent.action.CALL", "-d", "tel:" + quote(numero, safe="")]
    touches = {DECROCHER: "KEYCODE_CALL", RACCROCHER: "KEYCODE_ENDCALL", MUTE: "KEYCODE_MUTE"}
    if action not in touches:
        raise ValueError("Action inconnue")
    return base + ["input", "keyevent", touches[action]]


def executer(action: str, ip: str, numero: str = "") -> Resultat:
    """Vérifie la liaison (la rétablit si besoin), puis envoie l'action au téléphone."""
    # Refuse un numéro invalide avant tout contact avec le téléphone
    if action == APPELER and not numero_valide(numero):
        return Resultat(ERREUR, "Numéro invalide")
    # « À la demande » : liaison contrôlée et rétablie via Avahi avant chaque action
    verification = reseau.verifier_liaison_actuelle(ip)
    if verification.niveau != OK:
        return Resultat(ERREUR, f"Téléphone injoignable : {verification.message}")
    liaison = reseau.liaison_actuelle(ip)
    if liaison is None:
        return Resultat(ERREUR, "Téléphone injoignable")
    if action == CORRIGER_MICRO:
        return _corriger_micro(liaison[0])
    # Pour M : état du micro avant, pour vérifier ensuite que la commande a vraiment servi à quelque chose
    avant = _micro_coupe(liaison[0]) if action == MUTE else None
    try:
        code, sortie = _lancer(commande(action, liaison[0], numero), DELAI_ACTION)
    except OutilAbsent:
        return Resultat(ERREUR, "adb introuvable")
    except subprocess.TimeoutExpired:
        return Resultat(ERREUR, "Pas de réponse du téléphone")
    minuscules = sortie.lower()
    if code != 0 or "error" in minuscules or "exception" in minuscules:
        return Resultat(ERREUR, "Le téléphone a refusé la commande")
    if action == MUTE:
        # Laisse au téléphone le temps d'appliquer, puis relit l'état réel du micro
        time.sleep(0.8)
        apres = _micro_coupe(liaison[0])
        if apres is not None:
            if avant is not None and apres == avant:
                return Resultat(ERREUR, "le téléphone n'a pas changé l'état du micro")
            return Resultat(OK, MICRO_COUPE if apres else MICRO_ACTIF)
    return Resultat(OK, "OK")


def _corriger_micro(identifiant: str) -> Resultat:
    """Si le micro du téléphone est resté coupé, le remet en marche (le téléphone demanderait sinon de le débloquer)."""
    coupe = _micro_coupe(identifiant)
    # État inconnu ou déjà actif : rien à faire
    if coupe is None:
        return Resultat(OK, "OK")
    if not coupe:
        return Resultat(OK, MICRO_ACTIF)
    try:
        _lancer(commande(MUTE, identifiant), DELAI_ACTION)
    except (OutilAbsent, subprocess.TimeoutExpired):
        return Resultat(ERREUR, "micro toujours coupé")
    time.sleep(0.8)
    if _micro_coupe(identifiant):
        return Resultat(ERREUR, "micro toujours coupé")
    return Resultat(OK, MICRO_ACTIF)
