"""Tests de l'annuaire : profils, contacts, fusions, enregistrement."""

import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from appli.annuaire import Annuaire, ErreurAnnuaire  # noqa: E402
from appli.contact import Contact  # noqa: E402


def nouveau(dossier, **ids):
    return Annuaire(Path(dossier) / "annuaire.json")


def contact(prenom, numero="", tel_id="", cree=0.0):
    return Contact(prenom=prenom, numeros=[{"type": "mobile", "numero": numero}] if numero else [], tel_id=tel_id, cree=cree)


class TestProfils(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.a = nouveau(self._d.name)

    def tearDown(self):
        self._d.cleanup()

    def test_profils_par_defaut(self):
        self.assertEqual(self.a.noms_profils, ["Profil 1", "Profil 2", "Profil 3"])
        self.assertEqual(self.a.indice_actif, 0)

    def test_creer_nom_unique(self):
        self.a.creer_profil("Travail")
        with self.assertRaises(ErreurAnnuaire):
            self.a.creer_profil("  travail ")
        with self.assertRaises(ErreurAnnuaire):
            self.a.creer_profil("   ")

    def test_supprimer_garde_le_dernier(self):
        self.a.supprimer_profil(0)
        self.a.supprimer_profil(0)
        with self.assertRaises(ErreurAnnuaire):
            self.a.supprimer_profil(0)
        self.assertEqual(len(self.a.noms_profils), 1)

    def test_supprimer_actif_recharge_le_premier(self):
        self.a.charger_profil(2)
        self.a.supprimer_profil(2)
        self.assertEqual(self.a.indice_actif, 0)

    def test_supprimer_avant_actif_garde_le_meme_profil(self):
        self.a.charger_profil(2)
        self.a.supprimer_profil(0)
        self.assertEqual(self.a.nom_actif, "Profil 3")

    def test_dupliquer_et_copier(self):
        self.a.ajouter(contact("Anna", "0612345678"))
        copie = self.a.dupliquer_profil(0)
        self.assertEqual(self.a.noms_profils[copie], "Profil 1 (copie)")
        self.assertEqual(self.a.nombre_contacts_profil(copie), 1)
        self.assertTrue(self.a.profil_vide(1))
        self.a.copier_profil(0, 1)
        self.assertEqual(self.a.nombre_contacts_profil(1), 1)
        with self.assertRaises(ErreurAnnuaire):
            self.a.copier_profil(1, 1)

    def test_copie_independante(self):
        self.a.ajouter(contact("Anna"))
        self.a.copier_profil(0, 1)
        self.a.supprimer(self.a.contacts[0].id)
        self.assertEqual(self.a.nombre_contacts_profil(1), 1)

    def test_renommer(self):
        self.a.renommer_profil(1, "Perso")
        self.assertEqual(self.a.noms_profils[1], "Perso")
        with self.assertRaises(ErreurAnnuaire):
            self.a.renommer_profil(2, "perso")
        # Garder son propre nom (autre casse) reste permis
        self.a.renommer_profil(1, "PERSO")

    def test_telephone_lie(self):
        self.a.verifier_telephone("AA:BB")
        self.a.lier_telephone("AA:BB:CC:00:11:22")
        self.a.verifier_telephone("aa:bb:cc:00:11:22")
        with self.assertRaises(ErreurAnnuaire):
            self.a.verifier_telephone("AA:BB:CC:DD:EE:FF")


class TestContacts(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.a = nouveau(self._d.name)

    def tearDown(self):
        self._d.cleanup()

    def test_ajouter_donne_une_date(self):
        ajoute = self.a.ajouter(contact("Anna"))
        self.assertGreater(ajoute.cree, 0)

    def test_modifier_marque_pour_envoi(self):
        self.a.importer_du_telephone([contact("Anna", "0612345678", tel_id="7")])
        mod = self.a.contacts[0].copie()
        mod.prenom = "Anne"
        mod.tel_id = ""
        self.a.modifier(mod)
        self.assertEqual(self.a.contacts[0].tel_id, "7")
        self.assertTrue(self.a.contacts[0].tel_modifie)

    def test_modifier_contact_neuf_pas_marque(self):
        ajoute = self.a.ajouter(contact("Anna"))
        ajoute.prenom = "Anne"
        self.a.modifier(ajoute)
        self.assertFalse(self.a.contacts[0].tel_modifie)

    def test_supprimer_retient_le_telephone(self):
        self.a.importer_du_telephone([contact("Anna", tel_id="7")])
        self.a.supprimer(self.a.contacts[0].id)
        self.assertEqual(self.a.supprimes, ["7"])
        # Un contact supprimé dans Sarah ne revient pas à l'import tant qu'il n'est pas supprimé du téléphone
        self.assertEqual(self.a.importer_du_telephone([contact("Anna", tel_id="7")]), (0, 0))

    def test_supprimer_contact_neuf(self):
        ajoute = self.a.ajouter(contact("Anna"))
        self.a.supprimer(ajoute.id)
        self.assertEqual(self.a.supprimes, [])

    def test_trouver_par_numero(self):
        self.a.ajouter(contact("Anna", "+33612345678"))
        self.assertEqual(self.a.trouver_par_numero("0612345678").prenom, "Anna")
        self.assertIsNone(self.a.trouver_par_numero("0699999999"))
        self.assertIsNone(self.a.trouver_par_numero(""))

    def test_profil_actif_seul(self):
        self.a.ajouter(contact("Anna", "0612345678"))
        self.a.charger_profil(1)
        self.assertIsNone(self.a.trouver_par_numero("0612345678"))

    def test_a_envoyer_et_marquer(self):
        neuf = self.a.ajouter(contact("Neuf", "0611111111"))
        self.a.importer_du_telephone([contact("Vieux", tel_id="3")])
        ajouts, modifies, supprimes = self.a.a_envoyer()
        self.assertEqual([x.prenom for x in ajouts], ["Neuf"])
        self.assertEqual((modifies, supprimes), ([], []))
        self.a.marquer_envoyes({neuf.id: "9"}, [], [])
        self.assertEqual(self.a.trouver(neuf.id).tel_id, "9")
        self.assertEqual(self.a.a_envoyer()[0], [])


class TestFusions(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.a = nouveau(self._d.name)

    def tearDown(self):
        self._d.cleanup()

    def test_import_telephone_remplace_par_id(self):
        self.a.importer_du_telephone([contact("Anna", "0612345678", tel_id="1", cree=1.0)])
        ancien_id = self.a.contacts[0].id
        res = self.a.importer_du_telephone([contact("Anne", "0612345678", tel_id="1", cree=1.0), contact("Bob", tel_id="2", cree=2.0)])
        self.assertEqual(res, (1, 1))
        self.assertEqual(self.a.contacts[0].prenom, "Anne")
        self.assertEqual(self.a.contacts[0].id, ancien_id)

    def test_import_telephone_ne_touche_pas_les_contacts_sarah(self):
        self.a.ajouter(contact("Local"))
        self.a.importer_du_telephone([contact("Anna", tel_id="1")])
        self.assertEqual(sorted(c.prenom for c in self.a.contacts), ["Anna", "Local"])

    def test_import_fichier_ignore_les_doublons(self):
        self.a.ajouter(contact("Anna", "0612345678"))
        res = self.a.importer_fichier([contact("anna", "+33612345678"), contact("Bob", "0600000000")])
        self.assertEqual(res, (1, 1))

    def test_import_fichier_contacts_neufs(self):
        self.a.importer_fichier([contact("Bob", "0600000000", tel_id="55")])
        self.assertEqual(self.a.contacts[0].tel_id, "")


class TestRapprochement(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.a = nouveau(self._d.name)

    def tearDown(self):
        self._d.cleanup()

    def test_plan(self):
        self.a.ajouter(contact("Local", "0600000001"))
        identique = self.a.ajouter(contact("Anna", "0612345678"))
        self.a.importer_du_telephone([contact("Connu", tel_id="1")])
        lus = [contact("Connu", tel_id="1"), contact("anna", "+33612345678", tel_id="2"), contact("Nouveau", tel_id="3")]
        liens, pour_sarah, pour_tel = self.a.plan_rapprochement(lus)
        self.assertEqual(liens, [(identique.id, "2")])
        self.assertEqual([c.prenom for c in pour_sarah], ["Nouveau"])
        self.assertEqual([c.prenom for c in pour_tel], ["Local"])
        # Le plan ne modifie rien
        self.assertEqual(identique.tel_id, "")

    def test_appliquer_est_additif(self):
        self.a.ajouter(contact("Local"))
        liens, pour_sarah, _ = self.a.plan_rapprochement([contact("Nouveau", tel_id="3")])
        self.assertEqual(self.a.appliquer_rapprochement(liens, pour_sarah), 1)
        self.assertEqual(sorted(c.prenom for c in self.a.contacts), ["Local", "Nouveau"])

    def test_supprime_dans_sarah_ne_revient_pas(self):
        self.a.importer_du_telephone([contact("X", tel_id="9")])
        self.a.supprimer(self.a.contacts[0].id)
        self.assertEqual(self.a.plan_rapprochement([contact("X", tel_id="9")]), ([], [], []))

    def test_doublons_identiques_lies_un_a_un(self):
        a1 = self.a.ajouter(contact("Z", "0600000002"))
        a2 = self.a.ajouter(contact("Z", "0600000002"))
        liens, pour_sarah, pour_tel = self.a.plan_rapprochement([contact("Z", "0600000002", tel_id="1")])
        self.assertEqual(len(liens), 1)
        self.assertEqual(len(pour_tel), 1)


class TestFichier(unittest.TestCase):
    def test_enregistrement_et_relecture(self):
        with tempfile.TemporaryDirectory() as d:
            a = nouveau(d)
            a.ajouter(contact("Anna", "0612345678"))
            a.creer_profil("Autre")
            a.charger_profil(3)
            a.definir_tri("recent")
            b = nouveau(d)
            self.assertEqual(b.noms_profils, a.noms_profils)
            self.assertEqual(b.nom_actif, "Autre")
            self.assertEqual(b.tri, "recent")
            b.charger_profil(0)
            self.assertEqual(b.contacts[0].prenom, "Anna")

    def test_permissions(self):
        with tempfile.TemporaryDirectory() as d:
            nouveau(d).enregistrer()
            mode = stat.S_IMODE(os.stat(Path(d) / "annuaire.json").st_mode)
            self.assertEqual(mode, 0o600)

    def test_fichier_abime(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "annuaire.json").write_text("{pas du json", encoding="utf-8")
            self.assertEqual(nouveau(d).noms_profils, ["Profil 1", "Profil 2", "Profil 3"])

    def test_fichier_hostile(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "annuaire.json").write_text('{"profils": [3, {"nom": 5, "contacts": [1, {"prenom": 7}, null]}, {"nom": "A", "contacts": "x"}], "profil_actif": 99}', encoding="utf-8")
            a = nouveau(d)
            self.assertEqual(a.indice_actif, 0)
            self.assertEqual(len(a.noms_profils), 2)
            self.assertEqual(len(set(n.casefold() for n in a.noms_profils)), 2)


if __name__ == "__main__":
    unittest.main()
