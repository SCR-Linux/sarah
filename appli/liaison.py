"""Surveillance de la liaison avec le téléphone (adb + Bluetooth), sans Qt : testable seule."""

import subprocess
from dataclasses import dataclass

from . import bluetooth, commande, reseau
from .etats import LIAISON_NOK, LIAISON_PASSIF, LIAISON_PB
from .reseau import OK

# Une vraie commande de test (adb shell true) tous les N cycles ; entre-temps, la simple lecture locale d'adb suffit
CYCLES_ENTRE_TESTS = 6

# Tentative de rétablissement d'adb une fois tous les N cycles quand la liaison est perdue
CYCLES_ENTRE_RECONNEXIONS_ADB = 2

# Tentative de connexion Bluetooth une fois tous les N cycles quand le téléphone n'est pas connecté
CYCLES_ENTRE_RECONNEXIONS_BT = 4

# Délai d'une déconnexion adb à la fermeture, en secondes
DELAI_DECONNEXION = 5


@dataclass(frozen=True)
class Etat:
    """Résultat d'une mesure : niveau (couleur de l'icône) et liste de ce qui manque."""

    niveau: int
    messages: tuple[str, ...]

    @property
    def texte(self) -> str:
        """Texte du survol de l'icône."""
        return " · ".join(self.messages) if self.messages else "prêt pour appel"


def _libelle_adb(message: str) -> str:
    """Traduit un message d'échec de reconnexion en raison courte pour l'infobulle."""
    # Avahi ne voit pas le téléphone : le débogage sans fil est éteint (ou le téléphone hors réseau)
    if message.startswith("Téléphone introuvable"):
        return "Débogage sans fil désactivé ou téléphone hors réseau"
    # Le téléphone est vu mais la connexion échoue
    return f"Liaison coupée ({message})"


class Moniteur:
    """Mesure l'état de la liaison à chaque appel de cycle() et tente de la rétablir (compteurs internes)."""

    def __init__(self) -> None:
        # Numéro du cycle en cours
        self._cycle = 0
        # Dernière raison connue de la perte d'adb (gardée entre deux tentatives)
        self._raison_adb = ""
        # Vrai si une tentative de rétablissement a déjà eu lieu depuis la perte d'adb
        self._adb_deja_tente = False

    def _verifier_adb(self, ip: str) -> tuple[bool, str]:
        """Renvoie (adb en place, raison si non)."""
        try:
            liaison = reseau.trouver_liaison(reseau.appareils(), ip)
            if liaison is not None and liaison[1] == "device":
                # De temps en temps, vérifie que le téléphone répond vraiment
                if self._cycle % CYCLES_ENTRE_TESTS != 0 or reseau.liaison_repond(liaison[0]):
                    self._raison_adb, self._adb_deja_tente = "", False
                    return True, ""
            # Le téléphone n'a pas autorisé ce PC : reconnecter ne servirait à rien
            if liaison is not None and liaison[1] == "unauthorized":
                return False, "Appairage requis"
            # Liaison perdue : première tentative tout de suite, puis une fois tous les 2 cycles
            if not self._adb_deja_tente or (self._cycle - 1) % CYCLES_ENTRE_RECONNEXIONS_ADB == 0:
                self._adb_deja_tente = True
                resultat = reseau.reconnecter(ip)
                if resultat.niveau == OK:
                    self._raison_adb = ""
                    return True, ""
                self._raison_adb = _libelle_adb(resultat.message)
        except commande.OutilAbsent:
            return False, "adb introuvable"
        except subprocess.TimeoutExpired:
            return False, "adb ne répond pas"
        return False, self._raison_adb or "Liaison coupée"

    def _verifier_bluetooth(self, adresse: str, appel_en_cours: bool, reconnexion_auto: bool):
        """Renvoie le Resultat ambre du Bluetooth, ou None si tout va bien ; reconnecte le téléphone si c'est permis."""
        resultat = bluetooth.verifier(adresse)
        if resultat is None:
            return None
        # Reconnexion automatique : jamais pendant un appel, jamais après une déconnexion voulue par l'utilisateur
        if (
            resultat.message == bluetooth.MSG_NON_CONNECTE
            and adresse
            and reconnexion_auto
            and not appel_en_cours
            and (self._cycle - 1) % CYCLES_ENTRE_RECONNEXIONS_BT == 0
        ):
            # Sans attendre : la tentative peut durer longtemps ; le résultat est vu aux tours suivants
            bluetooth.connecter_en_arriere_plan(adresse)
            resultat = bluetooth.verifier(adresse)
        return resultat

    def cycle(self, ip: str, adresse_bt: str, appel_en_cours: bool, reconnexion_bt_auto: bool) -> Etat:
        """Fait une mesure complète (et les rétablissements permis) puis renvoie l'état de la liaison."""
        self._cycle += 1
        adb_ok, raison = self._verifier_adb(ip)
        bt = self._verifier_bluetooth(adresse_bt, appel_en_cours, reconnexion_bt_auto)
        # Tout en place
        if adb_ok and bt is None:
            return Etat(LIAISON_PASSIF, ())
        # Téléphone joignable mais pas de périphérique audio : problème mineur
        if adb_ok:
            return Etat(LIAISON_NOK, (bt.message,))
        # adb perdu : problème majeur (avec le Bluetooth en plus s'il va mal aussi)
        return Etat(LIAISON_PB, (raison,) + ((bt.message,) if bt else ()))


def fermer_proprement(ip: str, adresse_bt: str) -> None:
    """À la fermeture de Sarah : déconnecte le téléphone en Bluetooth et coupe la liaison adb.

    Le débogage sans fil du téléphone n'est pas désactivé, et le Bluetooth de l'ordinateur reste allumé."""
    try:
        # Bluetooth : arrête d'abord une tentative de connexion automatique éventuelle
        bluetooth.annuler_tentative()
        # Puis déconnecte, seulement si le téléphone est connecté
        if adresse_bt and bluetooth.etat_connexion(adresse_bt):
            bluetooth.deconnecter(adresse_bt)
        # adb : coupe toutes les liaisons vers cette adresse
        for identifiant, _etat in reseau.appareils():
            if identifiant.startswith(ip + ":"):
                commande.lancer(["adb", "disconnect", identifiant], DELAI_DECONNEXION)
    except (commande.OutilAbsent, subprocess.TimeoutExpired):
        # Rien de plus à faire : on quitte quand même
        pass
