"""Tests du champ IP et de la validation d'adresse (lancer : python3 -m unittest discover -s tests)."""

import os
import sys
import unittest

# Ajoute le dossier du projet au chemin de recherche pour trouver le paquet appli
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from appli.ip import normaliser  # noqa: E402
from appli.masque_ip import MasqueIP, longueur_max  # noqa: E402


def taper(masque: MasqueIP, texte: str) -> None:
    """Simule la frappe d'un texte, caractère par caractère."""
    # Un point est une touche « . », tout le reste est envoyé comme un chiffre
    for caractere in texte:
        if caractere == ".":
            masque.taper_point()
        else:
            masque.taper_chiffre(caractere)


class TestNormaliser(unittest.TestCase):
    def test_adresse_valide(self):
        # Une adresse valide reste identique
        self.assertEqual(normaliser("192.168.1.31"), "192.168.1.31")

    def test_zeros_initiaux_retires(self):
        # Les zéros initiaux disparaissent
        self.assertEqual(normaliser("192.168.001.031"), "192.168.1.31")

    def test_invalides(self):
        # Blocs trop grands, manquants, vides, non numériques ou non ASCII
        for texte in ["256.1.1.1", "1.1.1", "1.1.1.1.1", "1..1.1", "a.b.c.d", "1.1.1.1234", "", "٣.1.1.1", "-1.1.1.1"]:
            self.assertIsNone(normaliser(texte), texte)


class TestLongueurMax(unittest.TestCase):
    def test_longueurs(self):
        # Nombre total de chiffres possibles selon le début du bloc
        attendu = {"": 3, "0": 3, "2": 3, "19": 3, "25": 3, "26": 2, "3": 2, "9": 2, "31": 2}
        for debut, longueur in attendu.items():
            self.assertEqual(longueur_max(debut), longueur, debut)


class TestMasqueIP(unittest.TestCase):
    def test_affichage_initial(self):
        # Au départ, tout est vide
        self.assertEqual(MasqueIP().texte_affiche(), "___.___.___.___")

    def test_saisie_normale_avec_points_automatiques(self):
        # Les points sont placés tout seuls, et le point tapé juste après est ignoré
        masque = MasqueIP()
        taper(masque, "192.168.1.31")
        self.assertEqual(masque.texte_affiche(), "192.168.1.31")
        self.assertEqual(masque.valeur(), "192.168.1.31")

    def test_saisie_complete(self):
        # Saisie sans points : 192168001031
        masque = MasqueIP()
        taper(masque, "192168001031")
        self.assertEqual(masque.texte_affiche(), "192.168.001.031")
        self.assertEqual(masque.valeur(), "192.168.1.31")

    def test_blocs_serres_apres_point_manuel(self):
        # Un point tapé à la main serre le bloc quitté
        masque = MasqueIP()
        taper(masque, "10.0.0.1")
        self.assertEqual(masque.texte_affiche(), "10.0.0.1__")
        self.assertEqual(masque.valeur(), "10.0.0.1")
        masque = MasqueIP()
        taper(masque, "18.192")
        self.assertEqual(masque.texte_affiche(), "18.192.___.___")
        taper(masque, "10")
        self.assertEqual(masque.texte_affiche(), "18.192.10_.___")
        taper(masque, ".")
        self.assertEqual(masque.texte_affiche(), "18.192.10.___")

    def test_bloc_complet_des_que_possible(self):
        # « 3 » ne peut pas devenir 3xx : après « 31 » le bloc est complet
        masque = MasqueIP()
        taper(masque, "31")
        self.assertEqual(masque.texte_affiche(), "31.___.___.___")
        self.assertEqual(masque.numero_bloc(), 1)

    def test_point_automatique_ignore_une_seule_fois(self):
        # Après le passage automatique, le premier point est ignoré ; un second serait refusé (bloc vide)
        masque = MasqueIP()
        taper(masque, "192")
        self.assertFalse(masque.taper_point())
        self.assertEqual(masque.numero_bloc(), 1)
        self.assertFalse(masque.taper_point())
        self.assertEqual(masque.numero_bloc(), 1)

    def test_point_ignore_si_bloc_vide(self):
        # Un point dans un bloc vide ne fait rien
        masque = MasqueIP()
        self.assertFalse(masque.taper_point())
        self.assertEqual(masque.texte_affiche(), "___.___.___.___")

    def test_plus_de_255_refuse(self):
        # 256 est refusé : le dernier chiffre est ignoré
        masque = MasqueIP()
        taper(masque, "25")
        self.assertFalse(masque.taper_chiffre("6"))
        self.assertEqual(masque.texte_affiche(), "25_.___.___.___")
        # 255 est accepté
        self.assertTrue(masque.taper_chiffre("5"))
        self.assertEqual(masque.texte_affiche(), "255.___.___.___")

    def test_caracteres_interdits(self):
        # Lettres, espaces, virgules et chiffres non latins sont refusés
        masque = MasqueIP()
        for caractere in ["a", " ", ",", "-", "٣", "²", "", "12"]:
            self.assertFalse(masque.taper_chiffre(caractere), repr(caractere))
        self.assertEqual(masque.texte_affiche(), "___.___.___.___")

    def test_dernier_bloc_pas_de_point(self):
        # Dans le dernier bloc, un point ne fait rien
        masque = MasqueIP()
        taper(masque, "1.1.1.1")
        self.assertFalse(masque.taper_point())

    def test_retour_arriere(self):
        # Le retour arrière efface un chiffre à la fois et recule sans jamais supprimer un point
        masque = MasqueIP()
        taper(masque, "192168")
        self.assertEqual(masque.texte_affiche(), "192.168.___.___")
        masque.retour_arriere()
        self.assertEqual(masque.texte_affiche(), "192.16_.___.___")
        for _ in range(2):
            masque.retour_arriere()
        self.assertEqual(masque.texte_affiche(), "192.___.___.___")
        masque.retour_arriere()
        self.assertEqual(masque.texte_affiche(), "19_.___.___.___")

    def test_retour_arriere_apres_point_automatique(self):
        # Juste après 3 chiffres, le retour arrière retire le 3e chiffre
        masque = MasqueIP()
        taper(masque, "192")
        masque.retour_arriere()
        self.assertEqual(masque.texte_affiche(), "19_.___.___.___")

    def test_retour_arriere_sur_champ_vide(self):
        # Rien à effacer
        self.assertFalse(MasqueIP().retour_arriere())

    def test_coller_adresse_valide(self):
        # Une adresse complète et valide remplace le contenu
        masque = MasqueIP()
        taper(masque, "1.2")
        self.assertTrue(masque.coller("  192.168.1.31\n"))
        self.assertEqual(masque.valeur(), "192.168.1.31")

    def test_coller_texte_invalide_ignore(self):
        # Un texte qui n'est pas une adresse valide ne change rien
        masque = MasqueIP()
        taper(masque, "10")
        for texte in ["999.1.1.1", "hello", "192.168.1.31:5555", "1.2.3", ""]:
            self.assertFalse(masque.coller(texte), texte)
        self.assertEqual(masque.texte_affiche(), "10_.___.___.___")

    def test_position_du_curseur(self):
        # Le curseur suit la saisie, y compris au passage d'un bloc
        masque = MasqueIP()
        self.assertEqual(masque.position_curseur(), 0)
        taper(masque, "19")
        self.assertEqual(masque.position_curseur(), 2)
        taper(masque, "2")
        self.assertEqual(masque.position_curseur(), 4)

    def test_aller_a_position(self):
        # Un clic déplace la saisie ; un clic dans les « _ » se place après le dernier chiffre
        masque = MasqueIP()
        masque.aller_a_position(9)
        taper(masque, "7")
        self.assertEqual(masque.texte_affiche(), "___.___.7_.___")
        masque.aller_a_position(99)
        self.assertEqual(masque.numero_bloc(), 3)

    def test_correction_par_remplacement(self):
        # Curseur entre 1 et 9 : « 6 » ne peut pas s'insérer (4 chiffres), il remplace le 9
        masque = MasqueIP()
        taper(masque, "192")
        masque.aller_a_position(1)
        self.assertTrue(masque.taper_chiffre("6"))
        self.assertEqual(masque.texte_affiche(), "162.___.___.___")

    def test_insertion_d_un_chiffre_manquant(self):
        # « 92 » devient « 192 » en tapant 1 au début
        masque = MasqueIP()
        taper(masque, "92")
        masque.aller_a_position(0)
        masque.taper_chiffre("1")
        self.assertEqual(masque.texte_affiche(), "192.___.___.___")

    def test_supprimer(self):
        # La touche Suppr efface le chiffre à droite du curseur
        masque = MasqueIP()
        taper(masque, "192168")
        masque.debut()
        self.assertTrue(masque.supprimer())
        self.assertEqual(masque.texte_affiche(), "92.168.___.___")
        masque.fin()
        self.assertFalse(masque.supprimer())

    def test_fleches(self):
        # Les flèches passent d'un bloc à l'autre en sautant les points
        masque = MasqueIP()
        taper(masque, "10.5")
        masque.deplacer_gauche()
        masque.deplacer_gauche()
        self.assertEqual((masque.numero_bloc(), masque.position_curseur()), (0, 2))
        masque.deplacer_droite()
        self.assertEqual(masque.numero_bloc(), 1)

    def test_effacer(self):
        # Effacer vide tout
        masque = MasqueIP()
        taper(masque, "192168001031")
        masque.effacer()
        self.assertEqual(masque.texte_affiche(), "___.___.___.___")
        self.assertEqual(masque.numero_bloc(), 0)


if __name__ == "__main__":
    unittest.main()
