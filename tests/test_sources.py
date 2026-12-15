"""Tests de la liste des sources et du réglage X11 (sans écran ni Qt)."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from appli import sources, x11  # noqa: E402


class TestSources(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.racine = Path(self._tmp.name) / "Projet"
        (self.racine / "appli" / "__pycache__").mkdir(parents=True)
        (self.racine / "versions").mkdir()
        (self.racine / "icons" / "dark").mkdir(parents=True)
        (self.racine / "LISEZMOI.txt").write_text("x")
        (self.racine / ".cache").write_text("x")
        (self.racine / "appli" / "a.py").write_text("x")
        (self.racine / "appli" / "b.pyc").write_text("x")
        (self.racine / "appli" / "__pycache__" / "a.pyc").write_text("x")
        (self.racine / "versions" / "v1.tar.gz").write_text("x")
        (self.racine / "icons" / "dark" / "i.png").write_text("x")

    def tearDown(self):
        self._tmp.cleanup()

    def test_liste_groupee_par_dossiers(self):
        liste = [(n, d, nom) for n, d, nom, _ in sources.lister(self.racine)]
        self.assertEqual(liste, [
            (0, True, "Projet"),
            (1, False, "LISEZMOI.txt"),
            (1, True, "appli"),
            (2, False, "a.py"),
            (1, True, "icons"),
            (2, True, "dark"),
            (3, False, "i.png"),
        ])

    def test_lien_symbolique_ignore_et_chemin_refuse(self):
        dehors = Path(self._tmp.name) / "secret.txt"
        dehors.write_text("x")
        (self.racine / "lien.txt").symlink_to(dehors)
        noms = [nom for _, _, nom, _ in sources.lister(self.racine)]
        self.assertNotIn("lien.txt", noms)
        self.assertFalse(sources.chemin_sur(self.racine, self.racine / "lien.txt"))
        self.assertFalse(sources.chemin_sur(self.racine, dehors))
        self.assertTrue(sources.chemin_sur(self.racine, self.racine / "appli" / "a.py"))
        self.assertFalse(sources.chemin_sur(self.racine, self.racine / ".." / "x"))


class TestX11(unittest.TestCase):
    def test_sans_bibliotheque_x11(self):
        with mock.patch.object(x11.ctypes.util, "find_library", return_value=None):
            self.assertFalse(x11.definir_type_affichage(123))

    def test_bibliotheque_inutilisable(self):
        with mock.patch.object(x11.ctypes.util, "find_library", return_value="/inexistant/libX11.so"):
            self.assertFalse(x11.definir_type_affichage(123))


if __name__ == "__main__":
    unittest.main()
