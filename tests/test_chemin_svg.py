"""Tests du lecteur de tracés SVG."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from appli import chemin_svg as s  # noqa: E402


class TestAnalyse(unittest.TestCase):
    def test_absolu_et_relatif(self):
        self.assertEqual(s.analyser("M1 2 L3 4 l1 1"), [("M", (1.0, 2.0)), ("L", (3.0, 4.0)), ("L", (4.0, 5.0))])

    def test_h_v_z(self):
        segments = s.analyser("M0 0 h5 v5 H0 V0 z")
        self.assertEqual(segments, [("M", (0.0, 0.0)), ("L", (5.0, 0.0)), ("L", (5.0, 5.0)), ("L", (0.0, 5.0)), ("L", (0.0, 0.0)), ("Z", ())])

    def test_paires_apres_m(self):
        self.assertEqual(s.analyser("m1 1 2 2"), [("M", (1.0, 1.0)), ("L", (3.0, 3.0))])

    def test_nombres_colles(self):
        self.assertEqual(s.analyser("M.5.5L1-2"), [("M", (0.5, 0.5)), ("L", (1.0, -2.0))])

    def test_courbe_relative(self):
        self.assertEqual(s.analyser("M1 1 c1 0 2 1 2 2"), [("M", (1.0, 1.0)), ("C", (2.0, 1.0, 3.0, 2.0, 3.0, 3.0))])

    def test_courbe_lisse(self):
        segments = s.analyser("M0 0 C1 0 2 1 2 2 S3 4 4 4")
        # Premier point de contrôle de S : symétrique de (2, 1) par rapport à (2, 2)
        self.assertEqual(segments[2], ("C", (2.0, 3.0, 3.0, 4.0, 4.0, 4.0)))

    def test_retour_au_debut_apres_z(self):
        segments = s.analyser("M2 2 l1 0 z l1 1")
        self.assertEqual(segments[-1], ("L", (3.0, 3.0)))

    def test_invalide(self):
        for mauvais in ("M1", "M1 2 A1 1 0 0 0 2 2", "L1 2 x", "5 5", "M1 2 C1 2 3"):
            with self.assertRaises(ValueError, msg=mauvais):
                s.analyser(mauvais)

    def test_combines_se_lisent(self):
        for donnees in (s.COMBINE_DECROCHER, s.COMBINE_RACCROCHER):
            segments = s.analyser(donnees)
            self.assertEqual(segments[0][0], "M")
            self.assertEqual(segments[-1][0], "Z")
            # Tous les points restent dans la grille de 24 (marge de 1)
            for _, valeurs in segments:
                for v in valeurs:
                    self.assertTrue(-1 <= v <= 25, v)


if __name__ == "__main__":
    unittest.main()
