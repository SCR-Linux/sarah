"""Tests des contacts : validation, noms, recherche, tri en sections."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from appli.contact import Contact, cle_numero, numeros_identiques, sans_accents, trier_en_sections  # noqa: E402


def c(prenom="", nom="", societe="", numeros=(), cree=0.0, **autres):
    """Fabrique un contact de test."""
    return Contact(prenom=prenom, nom=nom, societe=societe, numeros=[{"type": "mobile", "numero": n} for n in numeros], cree=cree, **autres).nettoyer()


class TestNumeros(unittest.TestCase):
    def test_cle_francais_et_international(self):
        # 06… et +336… ont la même clé
        self.assertEqual(cle_numero("06 12 34 56 78"), cle_numero("+33 6 12 34 56 78"))

    def test_numero_court_en_entier(self):
        self.assertEqual(cle_numero("3615"), "3615")
        self.assertFalse(numeros_identiques("3615", "15"))

    def test_cle_vide(self):
        # Un numéro sans chiffre ne correspond à rien, même à lui-même
        self.assertFalse(numeros_identiques("*#", "*#"))
        self.assertFalse(numeros_identiques("", ""))

    def test_numeros_differents(self):
        self.assertFalse(numeros_identiques("0612345678", "0612345679"))


class TestNettoyage(unittest.TestCase):
    def test_valeurs_invalides(self):
        contact = Contact.depuis_dict({"prenom": 5, "numeros": "abc", "emails": 3, "defaut": "x", "cree": "zz", "tel_id": "12a"})
        self.assertEqual(contact.prenom, "")
        self.assertEqual(contact.numeros, [])
        self.assertEqual(contact.defaut, -1)
        self.assertEqual(contact.cree, 0.0)
        self.assertEqual(contact.tel_id, "")

    def test_numero_filtre_et_type_inconnu(self):
        contact = Contact(numeros=[{"type": "bizarre", "numero": "06 12-ab"}]).nettoyer()
        self.assertEqual(contact.numeros, [{"type": "autre", "numero": "0612"}])

    def test_defaut_suit_son_numero(self):
        # Le numéro vide retiré ne décale pas le défaut
        contact = Contact(numeros=[{"type": "mobile", "numero": "abc"}, {"type": "travail", "numero": "0123456789"}], defaut=1).nettoyer()
        self.assertEqual(contact.defaut, 0)

    def test_limites(self):
        contact = Contact(prenom="x" * 500, numeros=[{"type": "mobile", "numero": "1"}] * 50, emails=[str(i) for i in range(50)], note="n" * 5000).nettoyer()
        self.assertEqual(len(contact.prenom), 100)
        self.assertEqual(len(contact.numeros), 10)
        self.assertEqual(len(contact.emails), 10)
        self.assertEqual(len(contact.note), 1000)

    def test_caracteres_de_controle(self):
        contact = Contact(prenom="Jean\x00\x1b\nPaul").nettoyer()
        self.assertEqual(contact.prenom, "Jean Paul")

    def test_aller_retour_dict(self):
        contact = c("Éric", "Dupont", numeros=["0612345678"], emails_=None) if False else c("Éric", "Dupont", numeros=["0612345678"])
        self.assertEqual(Contact.depuis_dict(contact.vers_dict()), contact)


class TestAffichage(unittest.TestCase):
    def test_nom_affiche(self):
        self.assertEqual(c("Jean", "Dupont").nom_affiche, "Jean Dupont")
        self.assertEqual(c(societe="ACME").nom_affiche, "ACME")
        self.assertEqual(c(numeros=["0612345678"]).nom_affiche, "06 12 34 56 78")
        self.assertEqual(c().nom_affiche, "")

    def test_sans_nom(self):
        self.assertTrue(c(numeros=["0612345678"]).sans_nom)
        self.assertFalse(c(societe="X").sans_nom)


class TestRecherche(unittest.TestCase):
    def test_nom_sans_accent_ni_casse(self):
        self.assertTrue(c("Éric", "Martin").correspond("eric"))
        self.assertTrue(c("Éric", "Martin").correspond("MART"))

    def test_nom_puis_prenom(self):
        self.assertTrue(c("Éric", "Martin").correspond("martin é"))

    def test_numero_par_chiffres(self):
        contact = c("A", numeros=["06 12 34 56 78"])
        self.assertTrue(contact.correspond("1234"))
        self.assertTrue(contact.correspond("06 12"))
        self.assertFalse(contact.correspond("9999"))

    def test_recherche_vide(self):
        self.assertTrue(c("A").correspond("  "))

    def test_lettres_ne_cherchent_pas_les_numeros(self):
        self.assertFalse(c("A", numeros=["0612345678"]).correspond("zzz"))


class TestTri(unittest.TestCase):
    def titres(self, sections):
        return [t for t, _ in sections]

    def test_ordre_des_sections(self):
        liste = [c("Zoé"), c("Éric"), c("1Bob"), c("_x"), c("Anna"), c(numeros=["0600000000"], cree=1)]
        self.assertEqual(self.titres(trier_en_sections(liste)), ["Sans nom", "#", "A", "E", "Z", "Autres"])

    def test_inverse(self):
        liste = [c("Zoé"), c("Éric"), c("1Bob"), c("_x"), c(numeros=["0600000000"], cree=1)]
        self.assertEqual(self.titres(trier_en_sections(liste, "za")), ["Sans nom", "Autres", "Z", "E", "#"])

    def test_accent_ignore(self):
        sections = dict(trier_en_sections([c("Étienne"), c("Eric"), c("Emma")]))
        self.assertEqual([x.prenom for x in sections["E"]], ["Emma", "Eric", "Étienne"])

    def test_sans_nom_du_plus_ancien_au_plus_recent(self):
        a, b = c(numeros=["0611111111"], cree=5), c(numeros=["0622222222"], cree=2)
        for tri in ("az", "za", "recent", "ancien"):
            sections = trier_en_sections([a, c("Bob", cree=1), b], tri)
            self.assertEqual(sections[0][0], "Sans nom")
            self.assertEqual(sections[0][1], [b, a])

    def test_recent_et_ancien(self):
        vieux, neuf = c("Zed", cree=1), c("Abel", cree=9)
        self.assertEqual(trier_en_sections([vieux, neuf], "recent")[0][1], [neuf, vieux])
        self.assertEqual(trier_en_sections([vieux, neuf], "ancien")[0][1], [vieux, neuf])
        self.assertEqual(trier_en_sections([vieux, neuf], "recent")[0][0], "")

    def test_section_vide_absente(self):
        self.assertEqual(trier_en_sections([]), [])

    def test_sans_accents(self):
        self.assertEqual(sans_accents("Éric ÀÇ"), "eric ac")


if __name__ == "__main__":
    unittest.main()
