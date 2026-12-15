"""Tests de la liaison (adb et Avahi simulés : aucun téléphone ni réseau nécessaire)."""

import os
import subprocess
import sys
import unittest
from unittest import mock

# Ajoute le dossier du projet au chemin de recherche pour trouver le paquet appli
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from appli import reseau  # noqa: E402
from appli.reseau import AVERTISSEMENT, ERREUR, OK, OutilAbsent  # noqa: E402

# Exemple réel de sortie de « adb devices » (USB et sans fil)
SORTIE_ADB = "List of devices attached\nABCDEF0123456789\tdevice\n192.168.1.50:38771\tdevice\n\n"

# Exemple réel de sortie de « avahi-browse -rpt » (IPv6 puis IPv4)
SORTIE_AVAHI = (
    "+;enp6s0;IPv6;adb-ABCD;_adb-tls-connect._tcp;local\n"
    '=;enp6s0;IPv6;adb-ABCD;_adb-tls-connect._tcp;local;Android.local;fe80::1;38193;"v=1"\n'
    '=;enp6s0;IPv4;adb-ABCD;_adb-tls-connect._tcp;local;Android.local;192.168.1.50;38193;"v=1" "name=Phone-Test"\n'
)


class FauxLanceur:
    """Remplace reseau._lancer : répond selon le début de la commande et mémorise les appels."""

    def __init__(self, reponses):
        # Dictionnaire {début de commande (tuple): (code, sortie) ou exception}
        self.reponses = reponses
        # Commandes reçues, dans l'ordre
        self.appels = []

    def __call__(self, commande, delai):
        # Mémorise la commande
        self.appels.append(list(commande))
        # Cherche la réponse la plus précise
        for debut, reponse in sorted(self.reponses.items(), key=lambda x: -len(x[0])):
            if tuple(commande[: len(debut)]) == debut:
                if isinstance(reponse, Exception):
                    raise reponse
                return reponse
        return 0, ""


class TestAnalyse(unittest.TestCase):
    def test_lire_appareils(self):
        # Les deux appareils sont lus, l'en-tête est ignoré
        self.assertEqual(
            reseau.lire_appareils(SORTIE_ADB),
            [("ABCDEF0123456789", "device"), ("192.168.1.50:38771", "device")],
        )

    def test_trouver_liaison_sans_confusion(self):
        # 192.168.1.5 ne doit pas correspondre à 192.168.1.50
        appareils = reseau.lire_appareils(SORTIE_ADB)
        self.assertEqual(reseau.trouver_liaison(appareils, "192.168.1.50"), ("192.168.1.50:38771", "device"))
        self.assertIsNone(reseau.trouver_liaison(appareils, "192.168.1.5"))

    def test_lire_port_avahi(self):
        # Le port est lu sur la ligne IPv4 de la bonne adresse
        self.assertEqual(reseau.lire_port_avahi(SORTIE_AVAHI, "192.168.1.50"), 38193)
        self.assertIsNone(reseau.lire_port_avahi(SORTIE_AVAHI, "192.168.1.51"))
        self.assertIsNone(reseau.lire_port_avahi("", "192.168.1.50"))

    def test_classer_echec(self):
        # Les messages d'adb sont traduits
        self.assertEqual(reseau.classer_echec_connexion("failed to authenticate to 1.2.3.4:5"), "Appairage requis")
        self.assertEqual(reseau.classer_echec_connexion("cannot connect: Connection refused"), "Connexion refusée")
        self.assertEqual(reseau.classer_echec_connexion("Network is unreachable"), "Réseau injoignable")
        self.assertEqual(reseau.classer_echec_connexion("No route to host"), "Réseau injoignable")
        self.assertEqual(reseau.classer_echec_connexion("Connection timed out"), "Pas de réponse")
        self.assertEqual(reseau.classer_echec_connexion("autre chose"), "ERREUR INCONNUE")


class TestVerifierActuelle(unittest.TestCase):
    def lancer(self, reponses):
        # Remplace _lancer par un faux le temps du test
        faux = FauxLanceur(reponses)
        patch = mock.patch.object(reseau, "_lancer", faux)
        patch.start()
        self.addCleanup(patch.stop)
        return faux

    def test_ok(self):
        # Liaison présente et qui répond
        self.lancer({("adb", "devices"): (0, SORTIE_ADB), ("adb", "-s"): (0, "")})
        self.assertEqual(reseau.verifier_liaison_actuelle("192.168.1.50"), reseau.Resultat(OK, "OK"))

    def test_non_connecte_et_telephone_introuvable(self):
        # Pas de liaison et Avahi ne voit pas le téléphone : message rouge précis
        self.lancer({("adb", "devices"): (0, "List of devices attached\n\n"), ("avahi-browse",): (0, "")})
        self.assertEqual(
            reseau.verifier_liaison_actuelle("192.168.1.50"),
            reseau.Resultat(ERREUR, "Téléphone introuvable (débogage sans fil actif ?)"),
        )

    def test_liaison_retablie(self):
        # Liaison absente mais téléphone visible : reconnexion puis « Liaison rétablie » en vert
        faux = self.lancer({
            ("adb", "devices"): (0, "List of devices attached\n\n"),
            ("avahi-browse",): (0, SORTIE_AVAHI),
            ("adb", "connect"): (0, "connected to 192.168.1.50:38193"),
        })
        self.assertEqual(reseau.verifier_liaison_actuelle("192.168.1.50"), reseau.Resultat(OK, "Liaison rétablie"))
        self.assertIn(["adb", "connect", "192.168.1.50:38193"], faux.appels)

    def test_entree_perimee_nettoyee_puis_retablie(self):
        # Entrée « offline » : elle est retirée avant la reconnexion
        faux = self.lancer({
            ("adb", "devices"): (0, "x\n192.168.1.50:1\toffline\n"),
            ("avahi-browse",): (0, SORTIE_AVAHI),
            ("adb", "connect"): (0, "connected to 192.168.1.50:38193"),
        })
        self.assertEqual(reseau.verifier_liaison_actuelle("192.168.1.50").message, "Liaison rétablie")
        self.assertLess(faux.appels.index(["adb", "disconnect", "192.168.1.50:1"]),
                        faux.appels.index(["adb", "connect", "192.168.1.50:38193"]))

    def test_reconnexion_refusee(self):
        # Le téléphone est vu mais refuse la connexion
        self.lancer({
            ("adb", "devices"): (0, "List of devices attached\n\n"),
            ("avahi-browse",): (0, SORTIE_AVAHI),
            ("adb", "connect"): (0, "failed to connect: Connection refused"),
        })
        self.assertEqual(reseau.verifier_liaison_actuelle("192.168.1.50").message, "Connexion refusée")

    def test_non_autorise_sans_reconnexion(self):
        # « unauthorized » : message direct, aucune tentative de reconnexion
        faux = self.lancer({("adb", "devices"): (0, "x\n192.168.1.50:1\tunauthorized\n")})
        self.assertEqual(reseau.verifier_liaison_actuelle("192.168.1.50").message, "Appairage requis")
        self.assertFalse(any(c[1] == "connect" for c in faux.appels))

    def test_pas_de_reponse_puis_echec_reconnexion(self):
        # La commande de vérification expire, la reconnexion échoue faute de téléphone visible
        delai = subprocess.TimeoutExpired("adb", 6)
        self.lancer({("adb", "devices"): (0, SORTIE_ADB), ("adb", "-s"): delai, ("avahi-browse",): (0, "")})
        self.assertEqual(
            reseau.verifier_liaison_actuelle("192.168.1.50").message,
            "Téléphone introuvable (débogage sans fil actif ?)",
        )

    def test_adb_absent(self):
        # adb non installé
        self.lancer({("adb",): OutilAbsent("adb")})
        self.assertEqual(reseau.verifier_liaison_actuelle("192.168.1.50").message, "adb introuvable")


class TestTesterAdresse(unittest.TestCase):
    def lancer(self, reponses):
        # Remplace _lancer par un faux le temps du test
        faux = FauxLanceur(reponses)
        patch = mock.patch.object(reseau, "_lancer", faux)
        patch.start()
        self.addCleanup(patch.stop)
        return faux

    def test_meme_adresse_avertissement(self):
        # Même IP que l'actuelle : avertissement, aucune commande lancée
        faux = self.lancer({})
        resultat = reseau.tester_adresse("192.168.1.50", "192.168.1.50")
        self.assertEqual(resultat.niveau, AVERTISSEMENT)
        self.assertEqual(faux.appels, [])

    def test_succes_coupe_la_liaison_temporaire(self):
        # Test réussi : la liaison créée pour le test est coupée ensuite
        faux = self.lancer({
            ("avahi-browse",): (0, SORTIE_AVAHI),
            ("adb", "devices"): (0, "List of devices attached\n\n"),
            ("adb", "connect"): (0, "connected to 192.168.1.50:38193"),
            ("adb", "-s"): (0, ""),
        })
        self.assertEqual(reseau.tester_adresse("192.168.1.50", "192.168.1.40"), reseau.Resultat(OK, "OK"))
        self.assertIn(["adb", "disconnect", "192.168.1.50:38193"], faux.appels)

    def test_succes_ne_coupe_pas_une_liaison_deja_presente(self):
        # Si la liaison existait avant le test, elle n'est pas coupée
        faux = self.lancer({
            ("avahi-browse",): (0, SORTIE_AVAHI),
            ("adb", "devices"): (0, SORTIE_ADB),
            ("adb", "connect"): (0, "already connected to 192.168.1.50:38193"),
            ("adb", "-s"): (0, ""),
        })
        self.assertEqual(reseau.tester_adresse("192.168.1.50", "192.168.1.40").niveau, OK)
        self.assertFalse(any(c[1] == "disconnect" for c in faux.appels))

    def test_ip_introuvable(self):
        # Avahi ne voit rien à cette adresse
        self.lancer({("avahi-browse",): (0, SORTIE_AVAHI)})
        resultat = reseau.tester_adresse("192.168.1.99", "192.168.1.50")
        self.assertEqual(resultat.niveau, ERREUR)
        self.assertTrue(resultat.message.startswith("IP introuvable"))

    def test_avahi_absent_ou_inactif(self):
        # Avahi non installé, puis service arrêté
        self.lancer({("avahi-browse",): OutilAbsent("avahi-browse")})
        self.assertTrue(reseau.tester_adresse("192.168.1.99", "192.168.1.50").message.startswith("Avahi absent"))
        self.lancer({("avahi-browse",): (1, "Failed to create client object: Daemon not running")})
        self.assertEqual(reseau.tester_adresse("192.168.1.99", "192.168.1.50").message, "Avahi inactif")

    def test_connexion_refusee_et_pas_de_reponse(self):
        # Échecs de « adb connect » traduits, sans oublier de ne rien couper si rien n'a été ouvert
        self.lancer({
            ("avahi-browse",): (0, SORTIE_AVAHI),
            ("adb", "devices"): (0, "List of devices attached\n\n"),
            ("adb", "connect"): (0, "failed to connect to '192.168.1.50:38193': Connection refused"),
        })
        self.assertEqual(reseau.tester_adresse("192.168.1.50", "192.168.1.40").message, "Connexion refusée")
        self.lancer({
            ("avahi-browse",): (0, SORTIE_AVAHI),
            ("adb", "devices"): (0, "List of devices attached\n\n"),
            ("adb", "connect"): subprocess.TimeoutExpired("adb", 8),
        })
        self.assertEqual(reseau.tester_adresse("192.168.1.50", "192.168.1.40").message, "Pas de réponse")

    def test_la_liaison_actuelle_n_est_jamais_touchee(self):
        # Le test d'une autre adresse ne coupe jamais la liaison de l'adresse actuelle
        faux = self.lancer({
            ("avahi-browse",): (0, SORTIE_AVAHI),
            ("adb", "devices"): (0, "List of devices attached\n192.168.1.40:5555\tdevice\n"),
            ("adb", "connect"): (0, "connected to 192.168.1.50:38193"),
            ("adb", "-s"): (0, ""),
        })
        reseau.tester_adresse("192.168.1.50", "192.168.1.40")
        for commande in faux.appels:
            self.assertNotIn("192.168.1.40:5555", commande)


class TestAppliquerIP(unittest.TestCase):
    def test_bascule(self):
        # Connecte la nouvelle adresse puis coupe l'ancienne
        faux = FauxLanceur({
            ("avahi-browse",): (0, SORTIE_AVAHI),
            ("adb", "connect"): (0, "connected to 192.168.1.50:38193"),
            ("adb", "devices"): (0, "x\n192.168.1.40:5555\tdevice\n192.168.1.50:38193\tdevice\n"),
        })
        with mock.patch.object(reseau, "_lancer", faux):
            self.assertEqual(reseau.appliquer_ip("192.168.1.40", "192.168.1.50").niveau, OK)
        self.assertLess(faux.appels.index(["adb", "connect", "192.168.1.50:38193"]),
                        faux.appels.index(["adb", "disconnect", "192.168.1.40:5555"]))
        self.assertNotIn(["adb", "disconnect", "192.168.1.50:38193"], faux.appels)


if __name__ == "__main__":
    unittest.main()
