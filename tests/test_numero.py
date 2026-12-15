"""Tests des règles de saisie du numéro (lancer : python3 -m unittest discover -s tests)."""

import os
import sys
import unittest

# Ajoute le dossier du projet au chemin de recherche pour trouver le paquet appli
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from appli.numero import LONGUEUR_MAX, filtrer, formater  # noqa: E402


class TestFiltrer(unittest.TestCase):
    def test_numero_valide_inchange(self):
        # Un numéro déjà valide ne doit pas changer
        self.assertEqual(filtrer("+33123456789"), "+33123456789")

    def test_caracteres_speciaux_gardes(self):
        # Les caractères * et # sont acceptés
        self.assertEqual(filtrer("*31#0123"), "*31#0123")

    def test_lettres_espaces_et_ponctuation_retires(self):
        # Les espaces, points, tirets, parenthèses et lettres sont retirés
        self.assertEqual(filtrer("+33 (0)1.23-45 abc"), "+33012345")

    def test_chiffres_non_latins_retires(self):
        # Les chiffres d'autres alphabets ne sont pas acceptés
        self.assertEqual(filtrer("٣١12"), "12")

    def test_vide(self):
        # Le texte vide reste vide
        self.assertEqual(filtrer(""), "")

    def test_longueur_maximale(self):
        # Un texte trop long est tronqué
        self.assertEqual(len(filtrer("1" * 100)), LONGUEUR_MAX)


class TestFormater(unittest.TestCase):
    def test_numero_francais(self):
        self.assertEqual(formater("0123456789"), "01 23 45 67 89")

    def test_progressif(self):
        self.assertEqual(formater("012"), "012")
        self.assertEqual(formater("0123"), "01 23")
        self.assertEqual(formater("01234"), "01 23 4")

    def test_indicatif_france(self):
        self.assertEqual(formater("+33123456789"), "+33 1 23 45 67 89")
        self.assertEqual(formater("+33"), "+33")
        self.assertEqual(formater("+331"), "+33 1")
        self.assertEqual(formater("+3312"), "+33 1 2")
        self.assertEqual(formater("+33123"), "+33 1 23")

    def test_autres_indicatifs_a_deux_chiffres(self):
        self.assertEqual(formater("+447911123456"), "+44 7 91 11 23 45 6")
        self.assertEqual(formater("+49"), "+49")
        self.assertEqual(formater("+491"), "+49 1")

    def test_autres_cas_inchanges(self):
        for texte in ("*31#0123", "112", "+", "+4", "1", "", "+33*1", "+1"):
            self.assertEqual(formater(texte), texte)

    def test_entree_deja_espacee_ou_sale(self):
        self.assertEqual(formater("01 23 45 67 89"), "01 23 45 67 89")
        self.assertEqual(formater("+33 1 23 45 67 89"), "+33 1 23 45 67 89")
        self.assertEqual(formater("06.12-34 56x78"), "06 12 34 56 78")

    def test_retour_au_numero_reel(self):
        self.assertEqual(filtrer(formater("+33123456789")), "+33123456789")


if __name__ == "__main__":
    unittest.main()
