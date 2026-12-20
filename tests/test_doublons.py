"""Tests de la suppression des doublons : les situations 1 à 4 sont des règles d'or, la 5 ne supprime rien."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from appli import doublons  # noqa: E402
from appli.annuaire import Annuaire  # noqa: E402
from appli.contact import Contact  # noqa: E402


def c(prenom, numeros=(), emails=(), note="", nom="", societe="", cree=0.0, tel_id="", defaut=-1):
    """Contact de test ; numeros = [(type, numéro)]."""
    return Contact(prenom=prenom, nom=nom, societe=societe, numeros=[{"type": t, "numero": n} for t, n in numeros],
                   emails=list(emails), note=note, cree=cree, tel_id=tel_id, defaut=defaut).nettoyer()


def supprimes(liste):
    return [(g.prenom, [n["numero"] for n in g.numeros]) for g, _ in doublons.planifier(liste)], [s for _, s in doublons.planifier(liste)]


class TestReglesDOr(unittest.TestCase):
    def test_situation_1_doublon_exact(self):
        a, b = c("Abel", [("mobile", "0623456789")], cree=1), c("Abel", [("mobile", "0623456789")], cree=2)
        plan = doublons.planifier([a, b])
        self.assertEqual(len(plan), 1)
        self.assertIs(plan[0][0], a)
        self.assertIs(plan[0][1], b)

    def test_situation_2_type_different(self):
        a, b = c("Abel", [("mobile", "0623456789")]), c("Abel", [("domicile", "0623456789")])
        plan = doublons.planifier([b, a])
        self.assertEqual([(g, s) for g, s in plan], [(a, b)])

    def test_situation_3_format_international(self):
        a, b = c("Abel", [("mobile", "0623456789")]), c("Abel", [("domicile", "+33623456789")])
        for ordre in ([a, b], [b, a]):
            plan = doublons.planifier(ordre)
            self.assertEqual([(g, s) for g, s in plan], [(a, b)])

    def test_situation_4_inclus(self):
        a = c("Abel", [("mobile", "0623456789"), ("domicile", "0523456789")])
        b = c("Abel", [("domicile", "0623456789")])
        for ordre in ([a, b], [b, a]):
            plan = doublons.planifier(ordre)
            self.assertEqual([(g, s) for g, s in plan], [(a, b)])

    def test_situation_5_numeros_differents(self):
        a, b = c("Abel", [("mobile", "0623456789")]), c("Abel", [("domicile", "0598765432")])
        self.assertEqual(doublons.planifier([a, b]), [])


class TestPrudence(unittest.TestCase):
    def test_noms_differents(self):
        self.assertEqual(doublons.planifier([c("Abel", [("mobile", "0623456789")]), c("Abelard", [("mobile", "0623456789")])]), [])

    def test_societe_fait_partie_de_l_identite(self):
        self.assertEqual(doublons.planifier([c("Abel", [("mobile", "0623456789")], societe="X"), c("Abel", [("mobile", "0623456789")])]), [])

    def test_autre_pays_jamais_egal(self):
        self.assertEqual(doublons.planifier([c("Abel", [("mobile", "+32623456789")]), c("Abel", [("mobile", "0623456789")])]), [])
        self.assertEqual(doublons.planifier([c("Abel", [("mobile", "+32623456789")]), c("Abel", [("mobile", "+33623456789")])]), [])

    def test_numero_sans_prefixe_egal_a_lui_meme_seulement(self):
        self.assertEqual(doublons.planifier([c("Abel", [("mobile", "623456789")]), c("Abel", [("mobile", "0623456789")])]), [])
        self.assertEqual(len(doublons.planifier([c("Abel", [("mobile", "3615")]), c("Abel", [("mobile", "3615")])])), 1)

    def test_formes_du_meme_numero(self):
        for variante in ("0033623456789", "+33 (0)6 23 45 67 89", "06 23 45 67 89", "+33623456789"):
            self.assertEqual(doublons.cle_numero_stricte(variante), ("33", "623456789"), variante)

    def test_email_en_plus_conserve(self):
        a = c("Abel", [("mobile", "0623456789")])
        b = c("Abel", [("mobile", "0623456789")], emails=["a@b.fr"])
        # B apporte un e-mail que A n'a pas : A est le doublon de B, jamais l'inverse
        plan = doublons.planifier([a, b])
        self.assertEqual([(g, s) for g, s in plan], [(b, a)])

    def test_emails_differents_rien(self):
        a = c("Abel", [("mobile", "0623456789")], emails=["x@y.fr"])
        b = c("Abel", [("mobile", "0623456789")], emails=["z@y.fr"])
        self.assertEqual(doublons.planifier([a, b]), [])

    def test_notes_differentes_rien(self):
        a = c("Abel", [("mobile", "0623456789")], note="un")
        b = c("Abel", [("mobile", "0623456789")], note="deux")
        self.assertEqual(doublons.planifier([a, b]), [])

    def test_note_vide_incluse(self):
        a = c("Abel", [("mobile", "0623456789")], note="Collègue")
        b = c("Abel", [("mobile", "0623456789")])
        self.assertEqual([(g, s) for g, s in doublons.planifier([a, b])], [(a, b)])

    def test_sans_numero_jamais_inclus_dans_un_contact_avec_numero(self):
        self.assertEqual(doublons.planifier([c("Abel"), c("Abel", [("mobile", "0623456789")])]), [])

    def test_deux_contacts_vides_identiques(self):
        self.assertEqual(len(doublons.planifier([c("Abel"), c("Abel")])), 1)

    def test_sans_nom_jamais_touches(self):
        self.assertEqual(doublons.planifier([c("", [("mobile", "0623456789")]), c("", [("mobile", "0623456789")])]), [])

    def test_trois_exemplaires(self):
        liste = [c("Abel", [("mobile", "0623456789")], cree=i) for i in range(3)]
        plan = doublons.planifier(liste)
        self.assertEqual(len(plan), 2)
        # Un seul survit, et il n'est jamais supprimé
        survivants = [x for x in liste if all(x is not s for _, s in plan)]
        self.assertEqual(len(survivants), 1)

    def test_chaine(self):
        a = c("Abel", [("mobile", "0611111111"), ("mobile", "0622222222")])
        b, d = c("Abel", [("mobile", "0611111111")]), c("Abel", [("mobile", "0622222222")])
        plan = doublons.planifier([b, a, d])
        self.assertEqual(sorted(id(s) for _, s in plan), sorted([id(b), id(d)]))
        self.assertTrue(all(g is a for g, _ in plan))

    def test_aucune_modification(self):
        liste = [c("Abel", [("mobile", "0623456789")]), c("Abel", [("mobile", "+33623456789")])]
        avant = [x.vers_dict() for x in liste]
        doublons.planifier(liste)
        self.assertEqual(avant, [x.vers_dict() for x in liste])


class TestChoixDuGarde(unittest.TestCase):
    def test_majuscule_et_accent(self):
        a, b = c("abel", [("mobile", "0623456789")]), c("Abel", [("mobile", "0623456789")])
        self.assertEqual(doublons.planifier([a, b])[0][0], b)
        e, f = c("Eric", [("mobile", "0623456789")]), c("Éric", [("mobile", "0623456789")])
        self.assertEqual(doublons.planifier([e, f])[0][0], f)

    def test_type_coherent(self):
        a, b = c("Abel", [("domicile", "0623456789")], cree=1), c("Abel", [("mobile", "0623456789")], cree=2)
        # Même écriture : on garde celui dont le type est cohérent, même s'il est plus récent
        self.assertEqual(doublons.planifier([a, b])[0][0], b)

    def test_deja_dans_le_telephone(self):
        a, b = c("Abel", [("mobile", "0623456789")], cree=1), c("Abel", [("mobile", "0623456789")], cree=2, tel_id="9")
        self.assertEqual(doublons.planifier([a, b])[0][0], b)

    def test_plus_ancien_en_dernier_recours(self):
        a, b = c("Abel", [("mobile", "0623456789")], cree=5), c("Abel", [("mobile", "0623456789")], cree=2)
        self.assertEqual(doublons.planifier([a, b])[0][0], b)


class TestAnnuaire(unittest.TestCase):
    def test_suppression_et_defaut(self):
        with tempfile.TemporaryDirectory() as d:
            an = Annuaire(Path(d) / "a.json")
            a = an.ajouter(c("Abel", [("mobile", "0623456789"), ("domicile", "0523456789")], tel_id="1"))
            b = an.ajouter(c("Abel", [("mobile", "+33623456789")], defaut=0, tel_id="2"))
            plan = an.doublons()
            self.assertEqual(an.supprimer_doublons(plan), 1)
            self.assertEqual([x.id for x in an.contacts], [a.id])
            # Le numéro par défaut du doublon est repris ; la suppression est retenue pour le téléphone
            self.assertEqual(an.contacts[0].defaut, 0)
            self.assertEqual(an.supprimes, ["2"])
            self.assertEqual(Annuaire(Path(d) / "a.json").contacts[0].id, a.id)

    def test_seul_le_profil_actif(self):
        with tempfile.TemporaryDirectory() as d:
            an = Annuaire(Path(d) / "a.json")
            an.ajouter(c("Abel", [("mobile", "0623456789")]))
            an.charger_profil(1)
            an.ajouter(c("Abel", [("mobile", "0623456789")]))
            self.assertEqual(an.doublons(), [])


if __name__ == "__main__":
    unittest.main()


class TestNomDansLePrenom(unittest.TestCase):
    """Règle : « Abel » + « Fribour » et « Abel Fribour » (tout dans le prénom) avec le même numéro : on supprime le second."""

    def test_nom_colle_dans_le_prenom(self):
        a = Contact(id="a", prenom="Abel", nom="Fribour", numeros=[{"type": "mobile", "numero": "06 23 45 67 89"}], cree=2)
        b = Contact(id="b", prenom="Abel Fribour", numeros=[{"type": "mobile", "numero": "06 23 45 67 89"}], cree=1)
        for ordre in ([a, b], [b, a]):
            plan = doublons.planifier(ordre)
            self.assertEqual([(g.id, s.id) for g, s in plan], [("a", "b")])

    def test_numero_different_rien_supprime(self):
        a = Contact(id="a", prenom="Abel", nom="Fribour", numeros=[{"type": "mobile", "numero": "06 23 45 67 89"}])
        b = Contact(id="b", prenom="Abel Fribour", numeros=[{"type": "mobile", "numero": "06 99 99 99 99"}])
        self.assertEqual(doublons.planifier([a, b]), [])


class TestDoublonsParNumeros(unittest.TestCase):
    """Doublons par numéros : même clé (9 derniers chiffres) ; la paire suivante repart du contact resté en jeu."""

    def _c(self, ident, *numeros):
        return Contact(id=ident, prenom=ident, numeros=[{"type": "mobile", "numero": n} for n in numeros])

    def test_paire_et_forme_internationale(self):
        a, b = self._c("a", "06 12 34 56 78"), self._c("b", "+33 6 12 34 56 78")
        self.assertEqual([c.id for c in doublons.prochaine_paire([a, b], set())], ["a", "b"])

    def test_aucun_doublon(self):
        self.assertIsNone(doublons.prochaine_paire([self._c("a", "0612345678"), self._c("b", "0612345679"), self._c("c")], set()))

    def test_suite_apres_traitement(self):
        a, b, c = (self._c(i, "0612345678") for i in "abc")
        self.assertEqual([x.id for x in doublons.prochaine_paire([a, b, c], set())], ["a", "b"])
        # a gardé : b est comparé à c
        self.assertEqual([x.id for x in doublons.prochaine_paire([a, b, c], {"a"})], ["b", "c"])
        # b supprimé : a est comparé à c
        self.assertEqual([x.id for x in doublons.prochaine_paire([a, c], set())], ["a", "c"])
        # tout est traité sauf un contact
        self.assertIsNone(doublons.prochaine_paire([a, b, c], {"a", "b"}))

    def test_numero_sans_chiffre_ignore(self):
        self.assertIsNone(doublons.prochaine_paire([self._c("a", "*#"), self._c("b", "*#")], set()))


class TestDefautImport(unittest.TestCase):
    def _contact(self, types):
        from appli.contact import Contact
        c = Contact(numeros=[{"type": t, "numero": f"06000000{i:02d}"} for i, t in enumerate(types)])
        c.nettoyer()
        c.definir_defaut_import()
        return c.defaut

    def test_regles(self):
        self.assertEqual(self._contact(["travail", "mobile", "mobile"]), 1)   # premier mobile
        self.assertEqual(self._contact(["travail"]), 0)                       # seul numéro, pas mobile
        self.assertEqual(self._contact(["travail", "domicile"]), 0)           # pas de mobile : le premier
        self.assertEqual(self._contact([]), -1)                               # aucun numéro
