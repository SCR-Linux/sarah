"""Tests de la vérification Bluetooth (bluetoothctl simulé : aucun Bluetooth nécessaire)."""

import os
import subprocess
import sys
import unittest
from unittest import mock

# Ajoute le dossier du projet au chemin de recherche pour trouver le paquet appli
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from appli import bluetooth  # noqa: E402
from appli.commande import OutilAbsent  # noqa: E402
from appli.reseau import AVERTISSEMENT, ERREUR, OK, Resultat  # noqa: E402

MAC = "AA:BB:CC:00:11:22"
SHOW_OK = "Controller 84:1B:77:A7:2B:31 (public)\n\tName: parrot\n\tPowered: yes\n"
SHOW_ETEINT = "Controller 84:1B:77:A7:2B:31 (public)\n\tPowered: no\n"
INFO_CONNECTE = f"Device {MAC} (public)\n\tName: Phone-Test\n\tIcon: phone\n\tPaired: yes\n\tConnected: yes\n"
INFO_DECONNECTE = INFO_CONNECTE.replace("Connected: yes", "Connected: no")
INFO_CASQUE = "Device 11:22:33:44:55:66 (public)\n\tIcon: audio-headset\n\tConnected: yes\n"
LISTE = f"Device {MAC} Phone-Test\nDevice 11:22:33:44:55:66 Casque\n"


def faux_lanceur(reponses):
    """Fabrique un faux « lancer » : réponse selon le début de la commande (la plus précise d'abord)."""

    def faux(commande, delai):
        faux.appels.append(list(commande))
        for debut, reponse in sorted(reponses.items(), key=lambda x: -len(x[0])):
            if tuple(commande[: len(debut)]) == debut:
                if isinstance(reponse, Exception):
                    raise reponse
                return reponse
        return 0, ""

    faux.appels = []
    return faux


class TestAnalyse(unittest.TestCase):
    def test_mac_valide(self):
        self.assertEqual(bluetooth.mac_valide(" aa:bb:cc:00:11:22 "), MAC)
        for texte in ["", "AA:BB:CC:00:11", "AA-BB-CC-00-11-22", "ZZ:BB:CC:00:11:22", "AA:BB:CC:00:11:22:00"]:
            self.assertIsNone(bluetooth.mac_valide(texte), texte)

    def test_alimentation(self):
        self.assertTrue(bluetooth.lire_alimentation(SHOW_OK))
        self.assertFalse(bluetooth.lire_alimentation(SHOW_ETEINT))
        self.assertIsNone(bluetooth.lire_alimentation("No default controller available\n"))

    def test_peripheriques(self):
        self.assertEqual(bluetooth.lire_peripheriques(LISTE), [(MAC, "Phone-Test"), ("11:22:33:44:55:66", "Casque")])
        self.assertEqual(bluetooth.lire_peripheriques("n'importe quoi\nDevice xx nom\n"), [])

    def test_info(self):
        self.assertTrue(bluetooth.est_telephone(INFO_CONNECTE))
        self.assertFalse(bluetooth.est_telephone(INFO_CASQUE))
        self.assertTrue(bluetooth.est_connecte(INFO_CONNECTE))
        self.assertFalse(bluetooth.est_connecte(INFO_DECONNECTE))


class TestOperations(unittest.TestCase):
    def avec(self, reponses):
        faux = faux_lanceur(reponses)
        patch = mock.patch.object(bluetooth.commande, "lancer", faux)
        patch.start()
        self.addCleanup(patch.stop)
        return faux

    def test_lister_telephones_filtre_les_casques(self):
        self.avec({
            ("bluetoothctl", "show"): (0, SHOW_OK),
            ("bluetoothctl", "devices"): (0, LISTE),
            ("bluetoothctl", "info", MAC): (0, INFO_CONNECTE),
            ("bluetoothctl", "info", "11:22:33:44:55:66"): (0, INFO_CASQUE),
        })
        self.assertEqual(bluetooth.lister_telephones(), [(MAC, "Phone-Test")])

    def test_lister_sans_bluetoothctl(self):
        # Outil absent ou muet : None (on ne sait pas), jamais une liste vide trompeuse
        self.avec({("bluetoothctl",): OutilAbsent("bluetoothctl")})
        self.assertIsNone(bluetooth.lister_telephones())
        self.avec({("bluetoothctl",): subprocess.TimeoutExpired("bluetoothctl", 5)})
        self.assertIsNone(bluetooth.lister_telephones())

    def test_lister_sans_adaptateur(self):
        # Pas d'adaptateur : la liste n'est pas fiable
        self.avec({("bluetoothctl", "show"): (0, "No default controller available\n")})
        self.assertIsNone(bluetooth.lister_telephones())

    def test_lister_aucun_appareil(self):
        # Adaptateur présent et aucun appairage : vraie liste vide
        self.avec({("bluetoothctl", "show"): (0, SHOW_ETEINT), ("bluetoothctl", "devices"): (0, "")})
        self.assertEqual(bluetooth.lister_telephones(), [])

    def test_etat_connexion(self):
        self.avec({("bluetoothctl", "info"): (0, INFO_CONNECTE)})
        self.assertTrue(bluetooth.etat_connexion(MAC))
        self.avec({("bluetoothctl", "info"): (0, INFO_DECONNECTE)})
        self.assertFalse(bluetooth.etat_connexion(MAC))
        self.avec({("bluetoothctl",): OutilAbsent("bluetoothctl")})
        self.assertIsNone(bluetooth.etat_connexion(MAC))
        self.assertIsNone(bluetooth.etat_connexion("n'importe quoi"))

    def test_connexion_deja_en_cours(self):
        # « busy » ou « InProgress » : une tentative existe déjà, ce n'est pas un échec définitif
        for message in ("Call failed: br-connection-busy", "Failed to connect: org.bluez.Error.InProgress In Progress"):
            self.avec({("busctl",): (1, message)})
            r = bluetooth.connecter(MAC)
            self.assertEqual(r.niveau, ERREUR)
            self.assertIn("en cours", r.message)

    def test_connexion_par_profil_mains_libres(self):
        # Réussite : busctl ConnectProfile avec l'UUID mains libres et le bon chemin d'appareil
        faux = self.avec({("busctl",): (0, "")})
        self.assertEqual(bluetooth.connecter(MAC), Resultat(OK, "Connecté"))
        commande = faux.appels[0]
        self.assertIn("ConnectProfile", commande)
        self.assertIn(bluetooth.UUID_MAINS_LIBRES, commande)
        self.assertIn("/org/bluez/hci0/dev_" + MAC.upper().replace(":", "_"), commande)

    def test_connexion_repli_sur_bluetoothctl(self):
        # busctl absent, ou adaptateur introuvable : méthode classique
        self.avec({("busctl",): OutilAbsent("busctl"), ("bluetoothctl", "connect"): (0, "Connection successful\n")})
        self.assertEqual(bluetooth.connecter(MAC), Resultat(OK, "Connecté"))
        self.avec({("busctl",): (1, "Call failed: Unknown object '/org/bluez/hci0/dev_X'."), ("bluetoothctl", "connect"): (0, "Connection successful\n")})
        self.assertEqual(bluetooth.connecter(MAC), Resultat(OK, "Connecté"))

    def test_tentative_arriere_plan_jamais_doublee(self):
        faux = mock.Mock()
        faux.poll.return_value = None  # toujours en cours
        bluetooth.annuler_tentative()
        with mock.patch.object(bluetooth.subprocess, "Popen", return_value=faux) as popen:
            self.assertTrue(bluetooth.connecter_en_arriere_plan(MAC))
            self.assertFalse(bluetooth.connecter_en_arriere_plan(MAC))
            self.assertEqual(popen.call_count, 1)
            faux.poll.return_value = 1  # terminée : une nouvelle tentative est permise
            self.assertTrue(bluetooth.connecter_en_arriere_plan(MAC))
            self.assertEqual(popen.call_count, 2)
        self.assertFalse(bluetooth.connecter_en_arriere_plan("-x"))
        bluetooth.annuler_tentative()

    def test_connecter_et_deconnecter(self):
        self.avec({("busctl",): (1, "Call failed: org.bluez.Error.Failed\n")})
        self.assertEqual(bluetooth.connecter(MAC), Resultat(ERREUR, "Échec de la connexion"))
        self.avec({("bluetoothctl", "disconnect"): (0, "Attempting to disconnect\nSuccessful disconnected\n")})
        self.assertEqual(bluetooth.deconnecter(MAC), Resultat(OK, "Déconnecté"))
        self.avec({("bluetoothctl", "disconnect"): (1, "Failed to disconnect\n")})
        self.assertEqual(bluetooth.deconnecter(MAC), Resultat(ERREUR, "Échec de la déconnexion"))
        self.avec({("busctl",): subprocess.TimeoutExpired("busctl", 45)})
        self.assertEqual(bluetooth.connecter(MAC), Resultat(ERREUR, "Pas de réponse"))
        # Une adresse mal formée n'est jamais transmise au système
        self.assertEqual(bluetooth.connecter("-x").niveau, ERREUR)

    def test_verifier_tout_va_bien(self):
        self.avec({("bluetoothctl", "show"): (0, SHOW_OK), ("bluetoothctl", "info"): (0, INFO_CONNECTE)})
        self.assertIsNone(bluetooth.verifier(MAC))

    def test_verifier_messages(self):
        cas = [
            ({("bluetoothctl", "show"): (0, "No default controller available\n")}, "Aucun adaptateur Bluetooth"),
            ({("bluetoothctl", "show"): (0, SHOW_ETEINT)}, "Bluetooth désactivé"),
            ({("bluetoothctl", "show"): (0, SHOW_OK), ("bluetoothctl", "info"): (0, INFO_DECONNECTE)},
             "Périphérique audio BT non connecté"),
            ({("bluetoothctl",): OutilAbsent("bluetoothctl")}, "bluetoothctl introuvable"),
            ({("bluetoothctl",): subprocess.TimeoutExpired("bluetoothctl", 5)}, "Bluetooth ne répond pas"),
        ]
        for reponses, message in cas:
            self.avec(reponses)
            resultat = bluetooth.verifier(MAC)
            self.assertEqual(resultat, Resultat(AVERTISSEMENT, message), message)

    def test_verifier_sans_choix(self):
        # Aucun téléphone choisi : un seul appairé suffit, aucun ou plusieurs donne un message
        base = {("bluetoothctl", "show"): (0, SHOW_OK), ("bluetoothctl", "devices"): (0, f"Device {MAC} Phone-Test\n"),
                ("bluetoothctl", "info"): (0, INFO_CONNECTE)}
        self.avec(base)
        self.assertIsNone(bluetooth.verifier(""))
        self.avec({**base, ("bluetoothctl", "devices"): (0, "")})
        self.assertEqual(bluetooth.verifier("").message, "Aucun téléphone Bluetooth appairé")
        deux = f"Device {MAC} A\nDevice AA:BB:CC:DD:EE:FF B\n"
        self.avec({**base, ("bluetoothctl", "devices"): (0, deux)})
        self.assertEqual(bluetooth.verifier("").message, "Téléphone Bluetooth non choisi")


class TestSynchroniser(unittest.TestCase):
    def test_premier_lancement_prend_tout(self):
        ordi = [(MAC, "Phone-Test"), ("AA:BB:CC:DD:EE:FF", "Vieux")]
        self.assertEqual(bluetooth.synchroniser([], ordi), [[MAC, "Phone-Test"], ["AA:BB:CC:DD:EE:FF", "Vieux"]])

    def test_retire_les_disparus_ajoute_les_nouveaux_garde_l_ordre(self):
        sarah = [["AA:BB:CC:DD:EE:FF", "Vieux"], [MAC, "Ancien nom"]]
        ordi = [(MAC, "Phone-Test"), ("11:22:33:44:55:66", "Nouveau")]
        self.assertEqual(bluetooth.synchroniser(sarah, ordi), [[MAC, "Phone-Test"], ["11:22:33:44:55:66", "Nouveau"]])

    def test_liste_abimee_et_doublons(self):
        sarah = [["xx", "mauvais"], [MAC.lower(), "A"], [MAC, "B"], "pas une paire", [MAC]]
        self.assertEqual(bluetooth.synchroniser(sarah, [(MAC, "Phone-Test")]), [[MAC, "Phone-Test"]])
        self.assertEqual(bluetooth.nettoyer_liste("n'importe quoi"), [])


class TestComposer(unittest.TestCase):
    def test_composer(self):
        ok, rouge = Resultat(OK, "OK"), Resultat(ERREUR, "Liaison coupée")
        retabli = Resultat(OK, "Liaison rétablie")
        ambre = Resultat(AVERTISSEMENT, "Bluetooth désactivé")
        self.assertEqual(bluetooth.composer(ok, None), [ok])
        # Un simple « OK » serait trompeur s'il manque le casque : seul le message ambre reste
        self.assertEqual(bluetooth.composer(ok, ambre), [ambre])
        self.assertEqual(bluetooth.composer(rouge, ambre), [rouge, ambre])
        self.assertEqual(bluetooth.composer(retabli, ambre), [retabli, ambre])
        self.assertEqual(bluetooth.composer(retabli, None), [retabli])


if __name__ == "__main__":
    unittest.main()
