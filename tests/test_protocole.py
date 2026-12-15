"""Tests des messages entre deux lancements de Sarah."""

import os
import sys
import unittest

# Ajoute le dossier du projet au chemin de recherche pour trouver le paquet appli
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from appli import protocole  # noqa: E402


class TestProtocole(unittest.TestCase):
    def test_nom_par_utilisateur(self):
        self.assertEqual(protocole.nom_serveur(1000), "sarah-instance-1000")
        self.assertNotEqual(protocole.nom_serveur(1000), protocole.nom_serveur(1001))

    def test_demande_valide(self):
        self.assertTrue(protocole.demande_affichage(b"afficher"))
        self.assertTrue(protocole.demande_affichage(b"afficher\n"))

    def test_tout_le_reste_est_ignore(self):
        for donnees in [b"", b"quitter", b"afficher; rm -rf ~", b"AFFICHER", b"\x00" * 64, "afficher é".encode()]:
            self.assertFalse(protocole.demande_affichage(donnees), donnees)


if __name__ == "__main__":
    unittest.main()
