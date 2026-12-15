"""Tests des réglages et du démarrage automatique."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

# Ajoute le dossier du projet au chemin de recherche pour trouver le paquet appli
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from appli import autostart  # noqa: E402
from appli.config import IP_PAR_DEFAUT, Config  # noqa: E402


class TestConfig(unittest.TestCase):
    def setUp(self):
        # Dossier temporaire pour chaque test
        self._dossier = tempfile.TemporaryDirectory()
        self.fichier = Path(self._dossier.name) / "sarah" / "config.json"

    def tearDown(self):
        # Nettoie le dossier temporaire
        self._dossier.cleanup()

    def test_valeurs_par_defaut(self):
        # Sans fichier : les trois cases cochées et l'adresse par défaut
        config = Config(self.fichier)
        self.assertTrue(config.get("demarrage_session"))
        self.assertTrue(config.get("demarrage_arriere_plan"))
        self.assertTrue(config.get("toujours_arriere_plan"))
        self.assertEqual(config.get("ip_telephone"), IP_PAR_DEFAUT)

    def test_enregistrement_et_relecture(self):
        # Une valeur enregistrée est retrouvée par une nouvelle instance
        Config(self.fichier).set("demarrage_arriere_plan", False)
        self.assertFalse(Config(self.fichier).get("demarrage_arriere_plan"))

    def test_ip_normalisee(self):
        # Les zéros initiaux sont retirés à l'enregistrement
        config = Config(self.fichier)
        config.set("ip_telephone", "192.168.001.040")
        self.assertEqual(Config(self.fichier).get("ip_telephone"), "192.168.1.40")

    def test_valeurs_refusees(self):
        # Clé inconnue, mauvais type et IP invalide sont refusés
        config = Config(self.fichier)
        with self.assertRaises(ValueError):
            config.set("inconnue", True)
        with self.assertRaises(ValueError):
            config.set("demarrage_session", "oui")
        with self.assertRaises(ValueError):
            config.set("ip_telephone", "300.1.1.1")

    def test_fichier_corrompu(self):
        # Un fichier illisible ou mal typé retombe sur les valeurs par défaut
        self.fichier.parent.mkdir(parents=True)
        self.fichier.write_text("pas du json", encoding="utf-8")
        self.assertTrue(Config(self.fichier).get("demarrage_session"))
        self.fichier.write_text(json.dumps({"demarrage_session": "non", "ip_telephone": "xyz"}), encoding="utf-8")
        config = Config(self.fichier)
        self.assertTrue(config.get("demarrage_session"))
        self.assertEqual(config.get("ip_telephone"), IP_PAR_DEFAUT)

    def test_telephone_bluetooth(self):
        # Vide par défaut ; une adresse valide est mise en majuscules ; une invalide est refusée
        config = Config(self.fichier)
        self.assertEqual(config.get("bt_telephone"), "")
        config.set("bt_telephone", "aa:bb:cc:00:11:22")
        self.assertEqual(Config(self.fichier).get("bt_telephone"), "AA:BB:CC:00:11:22")
        with self.assertRaises(ValueError):
            config.set("bt_telephone", "pas une adresse")
        # Vider le choix est permis
        config.set("bt_telephone", "")
        self.assertEqual(config.get("bt_telephone"), "")

    def test_telephone_bluetooth_invalide_dans_le_fichier(self):
        # Une adresse abîmée dans le fichier est oubliée
        self.fichier.parent.mkdir(parents=True)
        self.fichier.write_text(json.dumps({"bt_telephone": "xx"}), encoding="utf-8")
        self.assertEqual(Config(self.fichier).get("bt_telephone"), "")

    def test_defaut_et_liste_bluetooth(self):
        # Défaut vide, liste vide ; la liste est nettoyée à l'enregistrement et rendue en copie
        config = Config(self.fichier)
        self.assertEqual((config.get("bt_defaut"), config.get("bt_liste")), ("", []))
        config.set("bt_defaut", "aa:bb:cc:00:11:22")
        config.set("bt_liste", [["aa:bb:cc:00:11:22", "Phone-Test"], ["zz", "x"]])
        relu = Config(self.fichier)
        self.assertEqual(relu.get("bt_defaut"), "AA:BB:CC:00:11:22")
        self.assertEqual(relu.get("bt_liste"), [["AA:BB:CC:00:11:22", "Phone-Test"]])
        relu.get("bt_liste").append(["x", "y"])
        self.assertEqual(len(relu.get("bt_liste")), 1)
        with self.assertRaises(ValueError):
            config.set("bt_defaut", "xx")

    def test_theme_des_icones(self):
        # Sombre par défaut ; « clair » accepté ; tout autre thème refusé ou oublié
        config = Config(self.fichier)
        self.assertEqual(config.get("theme_icones"), "sombre")
        config.set("theme_icones", "clair")
        self.assertEqual(Config(self.fichier).get("theme_icones"), "clair")
        with self.assertRaises(ValueError):
            config.set("theme_icones", "bleu")
        self.fichier.write_text(json.dumps({"theme_icones": "bleu"}), encoding="utf-8")
        self.assertEqual(Config(self.fichier).get("theme_icones"), "sombre")

    def test_copie_avec_espaces(self):
        # Activée par défaut, modifiable, enregistrée ; une valeur non booléenne est refusée
        config = Config(self.fichier)
        self.assertTrue(config.get("copie_avec_espaces"))
        config.set("copie_avec_espaces", False)
        self.assertFalse(Config(self.fichier).get("copie_avec_espaces"))
        with self.assertRaises(ValueError):
            config.set("copie_avec_espaces", "oui")

    def test_aucun_fichier_temporaire_restant(self):
        # L'écriture atomique ne laisse que config.json
        Config(self.fichier).set("toujours_arriere_plan", False)
        self.assertEqual([p.name for p in self.fichier.parent.iterdir()], ["config.json"])


class TestAutostart(unittest.TestCase):
    def setUp(self):
        # Fichier de démarrage automatique dans un dossier temporaire
        self._dossier = tempfile.TemporaryDirectory()
        self.fichier = Path(self._dossier.name) / "autostart" / "sarah.desktop"

    def tearDown(self):
        # Nettoie le dossier temporaire
        self._dossier.cleanup()

    def test_activer_et_desactiver(self):
        # Le fichier est créé puis supprimé, sans erreur si déjà absent
        autostart.activer(True, self.fichier, dossier_projet=Path("/home/x/Workzone/Sarah"), python="/usr/bin/python3")
        self.assertTrue(autostart.existe(self.fichier))
        autostart.desactiver(self.fichier)
        self.assertFalse(autostart.existe(self.fichier))
        autostart.desactiver(self.fichier)

    def test_contenu_avec_et_sans_arriere_plan(self):
        # L'option --arriere-plan n'apparaît que si elle est demandée
        avec = autostart.contenu(True, Path("/p"), "/usr/bin/python3")
        sans = autostart.contenu(False, Path("/p"), "/usr/bin/python3")
        self.assertIn("Exec=/usr/bin/python3 -m appli --arriere-plan\n", avec)
        self.assertIn("Exec=/usr/bin/python3 -m appli\n", sans)
        self.assertIn("Path=/p\n", avec)

    def test_protection_des_espaces(self):
        # Un chemin avec des espaces est mis entre guillemets
        texte = autostart.contenu(False, Path("/p"), "/opt/mon python/bin/python3")
        self.assertIn('Exec="/opt/mon python/bin/python3" -m appli\n', texte)

    def test_synchroniser(self):
        # Le fichier suit le réglage « démarrage de la session »
        config = Config(Path(self._dossier.name) / "c" / "config.json")
        options = {"dossier_projet": Path("/p"), "python": "/usr/bin/python3"}
        autostart.synchroniser(config, self.fichier, **options)
        self.assertTrue(autostart.existe(self.fichier))
        config.set("demarrage_session", False)
        autostart.synchroniser(config, self.fichier, **options)
        self.assertFalse(autostart.existe(self.fichier))


if __name__ == "__main__":
    unittest.main()
