"""Tests de la surveillance de la liaison (adb et Bluetooth simulés)."""

import os
import subprocess
import sys
import unittest
from unittest import mock

# Ajoute le dossier du projet au chemin de recherche pour trouver le paquet appli
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from appli import bluetooth, liaison, reseau  # noqa: E402
from appli.commande import OutilAbsent  # noqa: E402
from appli.etats import LIAISON_NOK, LIAISON_PASSIF, LIAISON_PB  # noqa: E402
from appli.reseau import AVERTISSEMENT, ERREUR, OK, Resultat  # noqa: E402

IP = "192.168.1.50"
MAC = "AA:BB:CC:00:11:22"
CONNECTE = [(IP + ":38771", "device")]
BT_COUPE = Resultat(AVERTISSEMENT, bluetooth.MSG_NON_CONNECTE)


class Base(unittest.TestCase):
    """Remplace adb, Avahi et bluetoothctl par des simulations."""

    def simuler(self, appareils=CONNECTE, repond=True, reconnexion=Resultat(OK, "OK"), bt=None):
        patchs = {
            "appareils": mock.patch.object(reseau, "appareils", return_value=appareils if not isinstance(appareils, Exception) else None,
                                           side_effect=appareils if isinstance(appareils, Exception) else None),
            "repond": mock.patch.object(reseau, "liaison_repond", return_value=repond),
            "reconnecter": mock.patch.object(reseau, "reconnecter", return_value=reconnexion),
            "verifier": mock.patch.object(bluetooth, "verifier", side_effect=bt if isinstance(bt, list) else None,
                                          return_value=None if isinstance(bt, list) else bt),
            "connecter": mock.patch.object(bluetooth, "connecter_en_arriere_plan", return_value=True),
        }
        self.m = {}
        for nom, patch in patchs.items():
            self.m[nom] = patch.start()
            self.addCleanup(patch.stop)


class TestCycle(Base):
    def test_tout_va_bien(self):
        self.simuler()
        etat = liaison.Moniteur().cycle(IP, MAC, False, True)
        self.assertEqual((etat.niveau, etat.texte), (LIAISON_PASSIF, "prêt pour appel"))

    def test_bluetooth_manquant_probleme_mineur(self):
        self.simuler(bt=Resultat(AVERTISSEMENT, "Bluetooth désactivé"))
        etat = liaison.Moniteur().cycle(IP, MAC, False, True)
        self.assertEqual((etat.niveau, etat.messages), (LIAISON_NOK, ("Bluetooth désactivé",)))
        # Aucune tentative de connexion : le Bluetooth de l'ordinateur est éteint
        self.m["connecter"].assert_not_called()

    def test_adb_perdu_probleme_majeur_debogage_eteint(self):
        self.simuler(appareils=[], reconnexion=Resultat(ERREUR, "Téléphone introuvable (débogage sans fil actif ?)"))
        etat = liaison.Moniteur().cycle(IP, MAC, False, True)
        self.assertEqual(etat.niveau, LIAISON_PB)
        self.assertEqual(etat.messages, ("Débogage sans fil désactivé ou téléphone hors réseau",))

    def test_adb_perdu_telephone_vu_mais_connexion_refusee(self):
        self.simuler(appareils=[], reconnexion=Resultat(ERREUR, "Connexion refusée"))
        etat = liaison.Moniteur().cycle(IP, MAC, False, True)
        self.assertEqual(etat.messages, ("Liaison coupée (Connexion refusée)",))

    def test_adb_perdu_et_bluetooth_manquant(self):
        self.simuler(appareils=[], reconnexion=Resultat(ERREUR, "Pas de réponse"), bt=Resultat(AVERTISSEMENT, "Bluetooth désactivé"))
        etat = liaison.Moniteur().cycle(IP, MAC, False, True)
        self.assertEqual((etat.niveau, len(etat.messages)), (LIAISON_PB, 2))

    def test_adb_retabli_tout_seul(self):
        self.simuler(appareils=[], reconnexion=Resultat(OK, "OK"))
        etat = liaison.Moniteur().cycle(IP, MAC, False, True)
        self.assertEqual(etat.niveau, LIAISON_PASSIF)
        self.m["reconnecter"].assert_called_once_with(IP)

    def test_non_autorise_sans_reconnexion(self):
        self.simuler(appareils=[(IP + ":1", "unauthorized")])
        etat = liaison.Moniteur().cycle(IP, MAC, False, True)
        self.assertEqual(etat.messages, ("Appairage requis",))
        self.m["reconnecter"].assert_not_called()

    def test_adb_absent_ou_muet(self):
        self.simuler(appareils=OutilAbsent("adb"))
        self.assertEqual(liaison.Moniteur().cycle(IP, MAC, False, True).messages, ("adb introuvable",))
        self.simuler(appareils=subprocess.TimeoutExpired("adb", 5))
        self.assertEqual(liaison.Moniteur().cycle(IP, MAC, False, True).messages, ("adb ne répond pas",))

    def test_test_reel_tous_les_6_cycles_et_perte_detectee(self):
        # Entrée « device » mais le téléphone ne répond plus au 6e cycle : on tente de rétablir
        self.simuler(repond=False, reconnexion=Resultat(ERREUR, "Pas de réponse"))
        moniteur = liaison.Moniteur()
        for _ in range(5):
            self.assertEqual(moniteur.cycle(IP, MAC, False, True).niveau, LIAISON_PASSIF)
        self.assertEqual(moniteur.cycle(IP, MAC, False, True).niveau, LIAISON_PB)

    def test_reconnexion_adb_une_fois_sur_deux(self):
        self.simuler(appareils=[], reconnexion=Resultat(ERREUR, "Pas de réponse"))
        moniteur = liaison.Moniteur()
        for _ in range(4):
            moniteur.cycle(IP, MAC, False, True)
        # Cycles 1 et 3 seulement
        self.assertEqual(self.m["reconnecter"].call_count, 2)


class TestReconnexionBluetooth(Base):
    def test_reconnecte_au_premier_cycle_puis_tous_les_4(self):
        self.simuler(bt=BT_COUPE)
        moniteur = liaison.Moniteur()
        for _ in range(5):
            moniteur.cycle(IP, MAC, False, True)
        # Cycles 1 et 5
        self.assertEqual(self.m["connecter"].call_count, 2)

    def test_jamais_pendant_un_appel(self):
        self.simuler(bt=BT_COUPE)
        liaison.Moniteur().cycle(IP, MAC, True, True)
        self.m["connecter"].assert_not_called()

    def test_jamais_apres_une_deconnexion_voulue(self):
        self.simuler(bt=BT_COUPE)
        liaison.Moniteur().cycle(IP, MAC, False, False)
        self.m["connecter"].assert_not_called()

    def test_jamais_sans_telephone_choisi(self):
        self.simuler(bt=BT_COUPE)
        liaison.Moniteur().cycle(IP, "", False, True)
        self.m["connecter"].assert_not_called()

    def test_succes_de_la_reconnexion(self):
        self.simuler(bt=[BT_COUPE, None])
        etat = liaison.Moniteur().cycle(IP, MAC, False, True)
        self.assertEqual(etat.niveau, LIAISON_PASSIF)


class TestFermeture(unittest.TestCase):
    def avec(self, connecte):
        for cible, valeur in (
            (bluetooth, ("etat_connexion", connecte)),
        ):
            patch = mock.patch.object(cible, valeur[0], return_value=valeur[1])
            patch.start()
            self.addCleanup(patch.stop)
        self.deco = mock.patch.object(bluetooth, "deconnecter").start()
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(reseau, "appareils", return_value=[(IP + ":1", "device"), ("192.168.1.5:5", "device"), ("USB123", "device")]).start()
        self.lanceur = mock.patch.object(liaison.commande, "lancer", return_value=(0, "")).start()

    def test_coupe_bluetooth_et_adb_de_cette_adresse_seulement(self):
        self.avec(True)
        liaison.fermer_proprement(IP, MAC)
        self.deco.assert_called_once_with(MAC)
        # Seule l'entrée de cette adresse est coupée (pas 192.168.1.5, pas l'USB)
        self.lanceur.assert_called_once_with(["adb", "disconnect", IP + ":1"], liaison.DELAI_DECONNEXION)

    def test_pas_de_deconnexion_bluetooth_si_non_connecte(self):
        self.avec(False)
        liaison.fermer_proprement(IP, MAC)
        self.deco.assert_not_called()

    def test_outil_absent_ne_bloque_pas_la_fermeture(self):
        self.avec(True)
        self.lanceur.side_effect = OutilAbsent("adb")
        liaison.fermer_proprement(IP, MAC)


if __name__ == "__main__":
    unittest.main()
