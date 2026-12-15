"""État du Bluetooth entre l'ordinateur et le téléphone, via bluetoothctl (sans Qt)."""

import re
import subprocess
import time

from . import commande
from .reseau import AVERTISSEMENT, ERREUR, OK, Resultat

# Délai maximal d'une commande bluetoothctl, en secondes
DELAI = 5

# Délai maximal d'une connexion ou d'une déconnexion demandée par un bouton, en secondes
# (assez long pour ne jamais abandonner en route : une connexion abandonnée reste « en cours » côté système)
DELAI_CONNEXION = 45

# Durée maximale d'une tentative de connexion automatique lancée en arrière-plan, en secondes
DUREE_MAX_TENTATIVE = 90

# Tentative de connexion automatique en cours (processus bluetoothctl) et heure de son lancement
_tentative = None
_debut_tentative = 0.0

# Message quand le téléphone n'est pas connecté à l'ordinateur (repris par la surveillance)
MSG_NON_CONNECTE = "Périphérique audio BT non connecté"

# Format d'une adresse Bluetooth (ex. AA:BB:CC:00:11:22)
MODELE_MAC = re.compile(r"^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")


def mac_valide(texte: str) -> str | None:
    """Renvoie l'adresse Bluetooth en majuscules, ou None si le format est invalide."""
    # Refuse tout ce qui n'a pas la forme AA:BB:CC:DD:EE:FF
    if not MODELE_MAC.match(texte.strip()):
        return None
    return texte.strip().upper()


# ---------- Analyse des sorties (fonctions pures, testées sans Bluetooth) ----------

def lire_alimentation(sortie: str) -> bool | None:
    """Lit « Powered: yes/no » dans « bluetoothctl show » ; None s'il n'y a aucun adaptateur."""
    for ligne in sortie.splitlines():
        ligne = ligne.strip().lower()
        if ligne == "powered: yes":
            return True
        if ligne == "powered: no":
            return False
    # Pas de ligne « Powered » : aucun adaptateur disponible
    return None


def lire_peripheriques(sortie: str) -> list[tuple[str, str]]:
    """Extrait les couples (adresse, nom) des lignes « Device AA:BB:... Nom »."""
    appareils = []
    for ligne in sortie.splitlines():
        morceaux = ligne.strip().split(" ", 2)
        # Format : Device <adresse> <nom>
        if len(morceaux) >= 2 and morceaux[0] == "Device" and mac_valide(morceaux[1]):
            appareils.append((morceaux[1].upper(), morceaux[2] if len(morceaux) > 2 else morceaux[1]))
    return appareils


def est_telephone(sortie_info: str) -> bool:
    """Indique si « bluetoothctl info » décrit un téléphone (ligne « Icon: phone »)."""
    # Cherche la ligne Icon
    return any(ligne.strip().lower() == "icon: phone" for ligne in sortie_info.splitlines())


def est_connecte(sortie_info: str) -> bool:
    """Indique si « bluetoothctl info » annonce « Connected: yes »."""
    # Cherche la ligne Connected
    return any(ligne.strip().lower() == "connected: yes" for ligne in sortie_info.splitlines())


# ---------- Opérations ----------

def lister_telephones() -> list[tuple[str, str]] | None:
    """Liste les téléphones appairés (adresse, nom) ; None si la liste n'est pas fiable (pas d'adaptateur, outil muet)."""
    try:
        # Sans adaptateur, la liste serait vide à tort : on ne sait pas, donc None
        _code, sortie = commande.lancer(["bluetoothctl", "show"], DELAI)
        if lire_alimentation(sortie) is None:
            return None
        # Appareils appairés (« paired-devices » pour les anciennes versions de bluetoothctl)
        code, sortie = commande.lancer(["bluetoothctl", "devices", "Paired"], DELAI)
        appareils = lire_peripheriques(sortie)
        if not appareils and code != 0:
            _code, sortie = commande.lancer(["bluetoothctl", "paired-devices"], DELAI)
            appareils = lire_peripheriques(sortie)
        telephones = []
        for adresse, nom in appareils:
            # Ne garde que ceux que le système décrit comme des téléphones
            _code, info = commande.lancer(["bluetoothctl", "info", adresse], DELAI)
            if est_telephone(info):
                telephones.append((adresse, nom))
        return telephones
    except (commande.OutilAbsent, subprocess.TimeoutExpired):
        return None


def nettoyer_liste(brute) -> list[list[str]]:
    """Valide une liste [[adresse, nom], ...] lue dans la configuration (sans doublon, adresses en majuscules)."""
    propre, vues = [], set()
    if not isinstance(brute, list):
        return propre
    for element in brute:
        # Chaque élément doit être une paire [adresse, nom]
        if isinstance(element, (list, tuple)) and len(element) == 2 and isinstance(element[1], str):
            adresse = mac_valide(element[0]) if isinstance(element[0], str) else None
            if adresse and adresse not in vues:
                vues.add(adresse)
                propre.append([adresse, element[1]])
    return propre


def synchroniser(liste_sarah: list, liste_ordinateur: list) -> list[list[str]]:
    """Met la liste de Sarah d'accord avec celle de l'ordinateur (lue seulement, jamais modifiée).

    Les téléphones qui ne sont plus appairés disparaissent, les nouveaux s'ajoutent à la fin,
    l'ordre de Sarah est conservé et les noms sont remis à jour."""
    noms = {adresse: nom for adresse, nom in liste_ordinateur}
    resultat = [[adresse, noms[adresse]] for adresse, _ancien in nettoyer_liste(liste_sarah) if adresse in noms]
    connus = {adresse for adresse, _nom in resultat}
    for adresse, nom in liste_ordinateur:
        if adresse not in connus:
            resultat.append([adresse, nom])
            connus.add(adresse)
    return resultat


def etat_connexion(adresse: str) -> bool | None:
    """True si le téléphone est connecté à l'ordinateur, False sinon, None si on ne sait pas."""
    if not mac_valide(adresse):
        return None
    try:
        _code, info = commande.lancer(["bluetoothctl", "info", adresse], DELAI)
    except (commande.OutilAbsent, subprocess.TimeoutExpired):
        return None
    return est_connecte(info)


def _changer_connexion(verbe: str, adresse: str, succes: str, echec: str) -> Resultat:
    """Lance « bluetoothctl connect/disconnect » et traduit la réponse (verbe = connect ou disconnect)."""
    # N'envoie à bluetoothctl qu'une adresse bien formée
    if not mac_valide(adresse):
        return Resultat(ERREUR, "Adresse Bluetooth invalide")
    try:
        _code, sortie = commande.lancer(["bluetoothctl", verbe, adresse], DELAI_CONNEXION)
    except commande.OutilAbsent:
        return Resultat(ERREUR, "bluetoothctl introuvable")
    except subprocess.TimeoutExpired:
        return Resultat(ERREUR, "Pas de réponse")
    texte = sortie.lower()
    # Une tentative est déjà en cours côté système : on ne l'empile pas, on attend qu'elle se termine
    if "inprogress" in texte or "in progress" in texte:
        return Resultat(ERREUR, "Connexion déjà en cours, patiente …")
    # La réponse contient « successful » en cas de réussite et « fail » sinon
    if "successful" in texte and "fail" not in texte:
        return Resultat(OK, succes)
    return Resultat(ERREUR, echec)


# Profil « mains libres » (Handsfree Audio Gateway) du téléphone : celui des appels
UUID_MAINS_LIBRES = "0000111f-0000-1000-8000-00805f9b34fb"


def _commande_profil(adresse: str, delai: int) -> list[str]:
    """Commande qui connecte le profil mains libres du téléphone, en passant par le Bluetooth classique.

    « bluetoothctl connect » essaie parfois le Bluetooth Low Energy, qui échoue après une minute quand le
    Bluetooth du téléphone vient d'être rallumé (« le-connection-abort-by-local ») et bloque les essais suivants."""
    chemin = "/org/bluez/hci0/dev_" + adresse.upper().replace(":", "_")
    return ["busctl", f"--timeout={delai}", "call", "org.bluez", chemin, "org.bluez.Device1", "ConnectProfile", "s", UUID_MAINS_LIBRES]


def connecter(adresse: str) -> Resultat:
    """Connecte le téléphone à l'ordinateur (profil mains libres, sinon « bluetoothctl connect »)."""
    if not mac_valide(adresse):
        return Resultat(ERREUR, "Adresse Bluetooth invalide")
    try:
        code, sortie = commande.lancer(_commande_profil(adresse, DELAI_CONNEXION - 5), DELAI_CONNEXION)
    except commande.OutilAbsent:
        # busctl absent : méthode classique
        return _changer_connexion("connect", adresse, "Connecté", "Échec de la connexion")
    except subprocess.TimeoutExpired:
        return Resultat(ERREUR, "Pas de réponse")
    texte = sortie.lower()
    if code == 0:
        return Resultat(OK, "Connecté")
    if "busy" in texte or "inprogress" in texte or "in progress" in texte:
        return Resultat(ERREUR, "Connexion déjà en cours, patiente …")
    # Adaptateur introuvable à l'adresse prévue (hci0) : méthode classique
    if "unknown object" in texte or "unknownobject" in texte or "unknown method" in texte:
        return _changer_connexion("connect", adresse, "Connecté", "Échec de la connexion")
    return Resultat(ERREUR, "Échec de la connexion")


def connecter_en_arriere_plan(adresse: str) -> bool:
    """Lance la connexion du profil mains libres SANS attendre sa fin (la surveillance verra le résultat au tour suivant).

    Une tentative n'est jamais interrompue en route (le système la croirait toujours en cours) ni doublée ;
    elle n'est abandonnée qu'après DUREE_MAX_TENTATIVE secondes. Renvoie True si une tentative vient d'être lancée."""
    global _tentative, _debut_tentative
    if not mac_valide(adresse):
        return False
    if _tentative is not None:
        if _tentative.poll() is None:
            # Toujours en cours : on attend, sauf si elle traîne trop longtemps
            if time.monotonic() - _debut_tentative < DUREE_MAX_TENTATIVE:
                return False
            _tentative.kill()
            _tentative.wait()
        _tentative = None
    # Profil mains libres par le Bluetooth classique ; « bluetoothctl connect » si busctl est absent
    for essai in (_commande_profil(adresse, DUREE_MAX_TENTATIVE), ["bluetoothctl", "connect", adresse]):
        try:
            _tentative = subprocess.Popen(essai, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            break
        except OSError:
            continue
    else:
        return False
    _debut_tentative = time.monotonic()
    return True


def annuler_tentative() -> None:
    """Arrête la tentative de connexion automatique en cours (à la fermeture de Sarah, ou avant une déconnexion voulue)."""
    global _tentative
    if _tentative is not None and _tentative.poll() is None:
        _tentative.terminate()
    _tentative = None


def deconnecter(adresse: str) -> Resultat:
    """Déconnecte le téléphone de l'ordinateur (le Bluetooth de l'ordinateur et l'appairage restent)."""
    return _changer_connexion("disconnect", adresse, "Déconnecté", "Échec de la déconnexion")


def verifier(adresse: str) -> Resultat | None:
    """Renvoie None si tout va bien, sinon un message ambre qui dit ce qui manque côté Bluetooth."""
    try:
        # Adaptateur de l'ordinateur
        _code, sortie = commande.lancer(["bluetoothctl", "show"], DELAI)
        alimente = lire_alimentation(sortie)
        if alimente is None:
            return Resultat(AVERTISSEMENT, "Aucun adaptateur Bluetooth")
        if not alimente:
            return Resultat(AVERTISSEMENT, "Bluetooth désactivé")
        # Sans téléphone choisi, tente de le deviner : un seul téléphone appairé suffit
        if not adresse:
            telephones = lister_telephones()
            if telephones is None:
                return Resultat(AVERTISSEMENT, "Bluetooth ne répond pas")
            if len(telephones) == 1:
                adresse = telephones[0][0]
            elif not telephones:
                return Resultat(AVERTISSEMENT, "Aucun téléphone Bluetooth appairé")
            else:
                return Resultat(AVERTISSEMENT, "Téléphone Bluetooth non choisi")
        # Connexion du téléphone à l'ordinateur
        _code, info = commande.lancer(["bluetoothctl", "info", adresse], DELAI)
        if not est_connecte(info):
            return Resultat(AVERTISSEMENT, MSG_NON_CONNECTE)
    except commande.OutilAbsent:
        return Resultat(AVERTISSEMENT, "bluetoothctl introuvable")
    except subprocess.TimeoutExpired:
        return Resultat(AVERTISSEMENT, "Bluetooth ne répond pas")
    return None


def composer(adb: Resultat, bluetooth: Resultat | None) -> list[Resultat]:
    """Réunit le résultat d'adb et celui du Bluetooth en une liste de messages à afficher."""
    # Bluetooth en ordre : rien de plus à dire
    if bluetooth is None:
        return [adb]
    # Un simple « OK » serait trompeur (appel sans casque) : seul le message ambre est affiché
    if adb.niveau == OK and adb.message == "OK":
        return [bluetooth]
    # Sinon, le message d'adb (rouge, ou « Liaison rétablie » en vert) est suivi du message ambre
    return [adb, bluetooth]
