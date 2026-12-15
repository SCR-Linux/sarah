"""Tests du choix des fichiers d'icônes."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

# Ajoute le dossier du projet au chemin de recherche pour trouver le paquet appli
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from appli import chemins_icones as ci  # noqa: E402
from appli.etats import LIAISON_APPEL, LIAISON_NOK, LIAISON_PASSIF, LIAISON_PB  # noqa: E402

ETATS = (LIAISON_APPEL, LIAISON_NOK, LIAISON_PASSIF, LIAISON_PB)
NOMS = ("sarah_appel", "sarah_avertissement", "sarah_passif", "sarah_pb")


def creer(dossier, jeu, suffixe, noms=NOMS):
    """Crée les fichiers factices d'un jeu d'icônes."""
    (Path(dossier) / jeu).mkdir(exist_ok=True)
    for nom in noms:
        (Path(dossier) / jeu / f"{nom}-{suffixe}.png").write_bytes(b"x")


class TestPrincipale(unittest.TestCase):
    def test_principale_par_theme_et_secours(self):
        with tempfile.TemporaryDirectory() as dossier:
            creer(dossier, "dark", "d", ("sarah",))
            creer(dossier, "light", "l", ("sarah",))
            self.assertEqual(ci.trouver_principale(ci.THEME_SOMBRE, Path(dossier)).name, "sarah-d.png")
            self.assertEqual(ci.trouver_principale(ci.THEME_CLAIR, Path(dossier)).name, "sarah-l.png")
            (Path(dossier) / "light" / "sarah-l.png").unlink()
            self.assertEqual(ci.trouver_principale(ci.THEME_CLAIR, Path(dossier)).name, "sarah-d.png")

    def test_principale_absente(self):
        with tempfile.TemporaryDirectory() as dossier:
            self.assertIsNone(ci.trouver_principale(ci.THEME_SOMBRE, Path(dossier)))


class TestIcones(unittest.TestCase):
    def test_chaque_theme_trouve_son_jeu(self):
        with tempfile.TemporaryDirectory() as dossier:
            creer(dossier, "dark", "d")
            creer(dossier, "light", "l")
            for etat in ETATS:
                self.assertEqual(ci.trouver(etat, ci.THEME_SOMBRE, Path(dossier)).parent.name, "dark")
                self.assertEqual(ci.trouver(etat, ci.THEME_CLAIR, Path(dossier)).parent.name, "light")

    def test_noms_exacts(self):
        with tempfile.TemporaryDirectory() as dossier:
            creer(dossier, "dark", "d")
            creer(dossier, "light", "l")
            self.assertEqual(ci.trouver(LIAISON_NOK, ci.THEME_SOMBRE, Path(dossier)).name, "sarah_avertissement-d.png")
            self.assertEqual(ci.trouver(LIAISON_PB, ci.THEME_CLAIR, Path(dossier)).name, "sarah_pb-l.png")

    def test_jeu_manquant_prend_l_autre(self):
        with tempfile.TemporaryDirectory() as dossier:
            creer(dossier, "dark", "d")
            self.assertEqual(ci.trouver(LIAISON_PASSIF, ci.THEME_CLAIR, Path(dossier)).name, "sarah_passif-d.png")

    def test_un_seul_fichier_manquant(self):
        with tempfile.TemporaryDirectory() as dossier:
            creer(dossier, "dark", "d")
            creer(dossier, "light", "l", NOMS[:3])
            self.assertEqual(ci.trouver(LIAISON_PB, ci.THEME_CLAIR, Path(dossier)).name, "sarah_pb-d.png")

    def test_anciens_noms_refuses(self):
        with tempfile.TemporaryDirectory() as dossier:
            (Path(dossier) / "dark").mkdir()
            for ancien in ("sarah_nok-d.png", "sarah_avertissement.png"):
                (Path(dossier) / "dark" / ancien).write_bytes(b"x")
            self.assertIsNone(ci.trouver(LIAISON_NOK, ci.THEME_SOMBRE, Path(dossier)))

    def test_rien_ou_dossier_ou_etat_inconnu(self):
        with tempfile.TemporaryDirectory() as dossier:
            (Path(dossier) / "dark").mkdir()
            (Path(dossier) / "dark" / "sarah_pb-d.png").mkdir()
            self.assertIsNone(ci.trouver(LIAISON_PB, ci.THEME_SOMBRE, Path(dossier)))
            self.assertIsNone(ci.trouver(99, ci.THEME_SOMBRE, Path(dossier)))


if __name__ == "__main__":
    unittest.main()
