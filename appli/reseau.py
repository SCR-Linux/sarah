"""Liaison avec le téléphone : adb (commandes) et Avahi (recherche du port). Aucune dépendance à Qt."""

import subprocess
from dataclasses import dataclass

# Lancement des programmes externes (les tests remplacent « _lancer » dans ce module)
from .commande import OutilAbsent, lancer as _lancer

# Niveaux possibles d'un résultat
OK = "ok"
AVERTISSEMENT = "avertissement"
ERREUR = "erreur"

# Types d'annonce réseau du débogage sans fil d'Android
SERVICE_ADB = "_adb-tls-connect._tcp"

# Délais maximaux (en secondes) pour chaque type de commande
DELAI_COURT = 6
DELAI_RECHERCHE = 10
DELAI_CONNEXION = 8


@dataclass(frozen=True)
class Resultat:
    """Résultat d'un test : un niveau (ok, avertissement, erreur) et un message court."""

    niveau: str
    message: str = ""


# ---------- Analyse des sorties (fonctions pures, testées sans téléphone) ----------

def lire_appareils(sortie: str) -> list[tuple[str, str]]:
    """Extrait la liste (identifiant, état) de la sortie de « adb devices »."""
    appareils = []
    for ligne in sortie.splitlines():
        # Les lignes utiles contiennent une tabulation entre l'identifiant et l'état
        if "\t" in ligne:
            identifiant, etat = ligne.split("\t", 1)
            appareils.append((identifiant.strip(), etat.strip()))
    return appareils


def trouver_liaison(appareils: list[tuple[str, str]], ip: str) -> tuple[str, str] | None:
    """Cherche dans la liste la liaison sans fil vers une adresse IP (identifiant « IP:port »)."""
    for identifiant, etat in appareils:
        # Le « : » évite de confondre 192.168.1.3 et 192.168.1.31
        if identifiant.startswith(ip + ":"):
            return identifiant, etat
    return None


def lire_port_avahi(sortie: str, ip: str) -> int | None:
    """Extrait le port annoncé par le téléphone situé à cette adresse IPv4, à partir de « avahi-browse -rpt »."""
    for ligne in sortie.splitlines():
        # Format : =;interface;protocole;nom;type;domaine;hôte;adresse;port;texte
        champs = ligne.split(";")
        if len(champs) >= 9 and champs[0] == "=" and champs[2] == "IPv4" and champs[7] == ip:
            try:
                return int(champs[8])
            except ValueError:
                return None
    return None


def classer_echec_connexion(sortie: str) -> str:
    """Traduit le message d'échec de « adb connect » en un message court et clair."""
    # Compare en minuscules
    texte = sortie.lower()
    if "authenticate" in texte or "unauthorized" in texte:
        return "Appairage requis"
    if "refused" in texte:
        return "Connexion refusée"
    if "unreachable" in texte or "no route" in texte:
        return "Réseau injoignable"
    if "timed out" in texte or "timeout" in texte:
        return "Pas de réponse"
    # Cause non reconnue
    return "ERREUR INCONNUE"


# ---------- Opérations ----------

def appareils() -> list[tuple[str, str]]:
    """Liste les appareils vus par adb (peut lever OutilAbsent ou TimeoutExpired)."""
    # Lance « adb devices » et analyse la sortie
    _code, sortie = _lancer(["adb", "devices"], DELAI_COURT)
    return lire_appareils(sortie)


def liaison_actuelle(ip: str) -> tuple[str, str] | None:
    """Renvoie (identifiant « IP:port », état) de la liaison vers cette IP, ou None si elle n'existe pas."""
    try:
        return trouver_liaison(appareils(), ip)
    except (OutilAbsent, subprocess.TimeoutExpired):
        # adb absent ou muet : aucune liaison connue
        return None


def chercher_port(ip: str) -> tuple[int | None, Resultat | None]:
    """Cherche via Avahi le port du téléphone à cette IP ; renvoie (port, None) ou (None, erreur)."""
    try:
        code, sortie = _lancer(["avahi-browse", "-rpt", SERVICE_ADB], DELAI_RECHERCHE)
    except OutilAbsent:
        return None, Resultat(ERREUR, "Avahi absent (paquet avahi-utils)")
    except subprocess.TimeoutExpired:
        return None, Resultat(ERREUR, "Pas de réponse d'Avahi")
    # Service Avahi arrêté
    if code != 0 and "daemon not running" in sortie.lower():
        return None, Resultat(ERREUR, "Avahi inactif")
    port = lire_port_avahi(sortie, ip)
    if port is None:
        return None, Resultat(ERREUR, "IP introuvable (débogage sans fil actif ?)")
    return port, None


def liaison_repond(identifiant: str) -> bool:
    """Envoie une commande vide à travers la liaison pour savoir si le téléphone répond vraiment."""
    try:
        code, _sortie = _lancer(["adb", "-s", identifiant, "shell", "true"], DELAI_COURT)
    except subprocess.TimeoutExpired:
        return False
    return code == 0


def reconnecter(ip: str) -> Resultat:
    """Rétablit la liaison vers cette IP : nettoie les restes, trouve le port via Avahi, reconnecte, vérifie."""
    try:
        # Retire les entrées périmées (« offline ») qui gêneraient la reconnexion
        for identifiant, _etat in appareils():
            if identifiant.startswith(ip + ":"):
                _lancer(["adb", "disconnect", identifiant], DELAI_COURT)
        # Le port change à chaque réactivation du débogage sans fil : Avahi le connaît
        port, erreur = chercher_port(ip)
        if erreur is not None:
            if erreur.message.startswith("IP introuvable"):
                return Resultat(ERREUR, "Téléphone introuvable (débogage sans fil actif ?)")
            return erreur
        cible = f"{ip}:{port}"
        _code, sortie = _lancer(["adb", "connect", cible], DELAI_CONNEXION)
        if "connected to" not in sortie.lower() or "failed" in sortie.lower():
            return Resultat(ERREUR, classer_echec_connexion(sortie))
        # Vérifie que le téléphone répond à travers la nouvelle liaison
        if not liaison_repond(cible):
            return Resultat(ERREUR, "Pas de réponse")
    except OutilAbsent:
        return Resultat(ERREUR, "adb introuvable")
    except subprocess.TimeoutExpired:
        return Resultat(ERREUR, "Pas de réponse")
    return Resultat(OK, "OK")


def verifier_liaison_actuelle(ip: str) -> Resultat:
    """Vérifie la liaison vers le téléphone et la rétablit si elle est perdue (« Liaison rétablie »)."""
    try:
        liaison = trouver_liaison(appareils(), ip)
        # Liaison présente et fonctionnelle : rien à faire
        if liaison is not None and liaison[1] == "device" and liaison_repond(liaison[0]):
            return Resultat(OK, "OK")
        # Le téléphone n'a pas autorisé ce PC : reconnecter ne servirait à rien
        if liaison is not None and liaison[1] == "unauthorized":
            return Resultat(ERREUR, "Appairage requis")
    except OutilAbsent:
        return Resultat(ERREUR, "adb introuvable")
    except subprocess.TimeoutExpired:
        return Resultat(ERREUR, "adb ne répond pas")
    # Liaison absente, coupée ou muette : tentative de rétablissement
    resultat = reconnecter(ip)
    if resultat.niveau == OK:
        return Resultat(OK, "Liaison rétablie")
    return resultat


def tester_adresse(ip: str, ip_actuelle: str) -> Resultat:
    """Teste une adresse IP non enregistrée avec une liaison temporaire, qui ne touche pas à la liaison actuelle."""
    # Même adresse que celle déjà utilisée : inutile de la tester
    if ip == ip_actuelle:
        return Resultat(AVERTISSEMENT, "Adresse déjà utilisée par la liaison actuelle")
    # Cherche le port annoncé par le téléphone à cette adresse
    port, erreur = chercher_port(ip)
    if erreur is not None:
        return erreur
    cible = f"{ip}:{port}"
    # Par prudence, on suppose la liaison déjà présente : elle ne sera coupée que si on la crée nous-mêmes
    deja_connecte = True
    try:
        # Note si adb était déjà connecté à cette cible, pour ne pas la couper après le test
        deja_connecte = trouver_liaison(appareils(), ip) is not None
        # Ouvre la liaison temporaire
        _code, sortie = _lancer(["adb", "connect", cible], DELAI_CONNEXION)
        # Un succès contient « connected to » ou « already connected to »
        if "connected to" not in sortie.lower() or "failed" in sortie.lower():
            return Resultat(ERREUR, classer_echec_connexion(sortie))
        try:
            # Vérifie que le téléphone répond vraiment à travers cette liaison
            code, sortie = _lancer(["adb", "-s", cible, "shell", "true"], DELAI_COURT)
        except subprocess.TimeoutExpired:
            return Resultat(ERREUR, "Pas de réponse")
        if code != 0:
            return Resultat(ERREUR, classer_echec_connexion(sortie) if sortie.strip() else "Pas de réponse")
        return Resultat(OK, "OK")
    except OutilAbsent:
        return Resultat(ERREUR, "adb introuvable")
    except subprocess.TimeoutExpired:
        return Resultat(ERREUR, "Pas de réponse")
    finally:
        # Coupe la liaison temporaire, sauf si elle existait avant le test
        try:
            if not deja_connecte:
                _lancer(["adb", "disconnect", cible], DELAI_COURT)
        except (OutilAbsent, subprocess.TimeoutExpired):
            pass


def appliquer_ip(ancienne_ip: str, nouvelle_ip: str) -> Resultat:
    """Bascule la liaison sur la nouvelle adresse : connecte la nouvelle, puis coupe l'ancienne."""
    # Cherche le port de la nouvelle adresse
    port, erreur = chercher_port(nouvelle_ip)
    if erreur is not None:
        return erreur
    try:
        # Ouvre la liaison vers la nouvelle adresse
        _code, sortie = _lancer(["adb", "connect", f"{nouvelle_ip}:{port}"], DELAI_CONNEXION)
        if "connected to" not in sortie.lower() or "failed" in sortie.lower():
            return Resultat(ERREUR, classer_echec_connexion(sortie))
        # Coupe les liaisons restantes vers l'ancienne adresse
        for identifiant, _etat in appareils():
            if identifiant.startswith(ancienne_ip + ":"):
                _lancer(["adb", "disconnect", identifiant], DELAI_COURT)
    except OutilAbsent:
        return Resultat(ERREUR, "adb introuvable")
    except subprocess.TimeoutExpired:
        return Resultat(ERREUR, "Pas de réponse")
    return Resultat(OK, "OK")
