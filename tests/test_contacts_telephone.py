"""Tests de la lecture et de l'écriture des contacts du téléphone (adb simulé)."""

import os
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from appli import contacts_telephone as ct  # noqa: E402
from appli.contact import Contact  # noqa: E402
from appli.reseau import OK, Resultat  # noqa: E402

BRUTS = """Row: 0 _id=1, deleted=0, account_type=com.google, account_name=moi@example.com
Row: 1 _id=2, deleted=1, account_type=com.google, account_name=moi@example.com
Row: 2 _id=3, deleted=0, account_type=NULL, account_name=NULL
Row: 3 _id=4, deleted=0, account_type=com.google, account_name=moi@example.com
"""

DONNEES = """Row: 0 raw_contact_id=1, mimetype=vnd.android.cursor.item/name, data1=Jean Dupont, data2=Jean, data3=Dupont, data4=NULL
Row: 1 raw_contact_id=1, mimetype=vnd.android.cursor.item/phone_v2, data1=06 12 34 56 78, data2=2, data3=NULL, data4=NULL
Row: 2 raw_contact_id=1, mimetype=vnd.android.cursor.item/phone_v2, data1=+33 1 23 45 67 89, data2=3, data3=NULL, data4=NULL
Row: 3 raw_contact_id=1, mimetype=vnd.android.cursor.item/email_v2, data1=j@d.fr, data2=1, data3=NULL, data4=NULL
Row: 4 raw_contact_id=1, mimetype=vnd.android.cursor.item/note, data1=ligne 1
ligne 2, data2=NULL, data3=NULL, data4=NULL
Row: 5 raw_contact_id=2, mimetype=vnd.android.cursor.item/name, data1=Supprimé, data2=Supprimé, data3=NULL, data4=NULL
Row: 6 raw_contact_id=3, mimetype=vnd.android.cursor.item/name, data1=Marie Curie, data2=NULL, data3=NULL, data4=NULL
Row: 7 raw_contact_id=3, mimetype=vnd.android.cursor.item/organization, data1=Labo, data2=NULL, data3=NULL, data4=NULL
Row: 8 raw_contact_id=3, mimetype=vnd.android.cursor.item/phone_v2, data1=0700000000, data2=0, data3=Perso, data4=NULL
Row: 9 raw_contact_id=9, mimetype=vnd.android.cursor.item/name, data1=Fantôme, data2=Fantôme, data3=NULL, data4=NULL
"""


class TestLecture(unittest.TestCase):
    def test_bruts(self):
        bruts = ct.lire_contacts_bruts(BRUTS)
        self.assertEqual(sorted(bruts), ["1", "2", "3", "4"])
        self.assertTrue(bruts["2"]["deleted"])
        self.assertEqual(bruts["3"]["compte"], ("", ""))
        self.assertEqual(ct._compte_principal(bruts), ("com.google", "moi@example.com"))

    def test_contacts(self):
        contacts = ct.construire_contacts(DONNEES, ct.lire_contacts_bruts(BRUTS))
        # Le contact supprimé et la ligne orpheline sont ignorés ; le contact 4 sans donnée existe quand même
        self.assertEqual([c.tel_id for c in contacts], ["1", "3", "4"])
        jean = contacts[0]
        self.assertEqual((jean.prenom, jean.nom), ("Jean", "Dupont"))
        self.assertEqual([(n["type"], n["numero"]) for n in jean.numeros], [("mobile", "0612345678"), ("travail", "+33123456789")])
        self.assertEqual(jean.emails, ["j@d.fr"])
        self.assertEqual(jean.note, "ligne 1\nligne 2")
        marie = contacts[1]
        self.assertEqual(marie.prenom, "Marie Curie")
        self.assertEqual(marie.societe, "Labo")
        self.assertEqual(marie.numeros[0]["type"], "autre")
        self.assertTrue(contacts[2].sans_nom)

    def test_ordre_de_creation(self):
        contacts = ct.construire_contacts(DONNEES, ct.lire_contacts_bruts(BRUTS))
        self.assertEqual([c.cree for c in contacts], [1.0, 3.0, 4.0])

    def test_sortie_vide_ou_hostile(self):
        self.assertEqual(ct.construire_contacts("", {}), [])
        self.assertEqual(ct.lire_contacts_bruts("Row: 0 _id=abc; rm -rf /\nn'importe quoi"), {})


class TestCommandes(unittest.TestCase):
    def test_valeurs_hostiles_protegees(self):
        contact = Contact(prenom="x'; reboot; echo '", nom="$(id)", numeros=[{"type": "mobile", "numero": "0612"}], note="`id`\n; reboot").nettoyer()
        for ligne in ct.commandes_donnees("12", contact):
            # Une fois relue comme le ferait un shell, la ligne ne contient que « content insert … » avec des arguments
            mots = shlex.split(ligne)
            self.assertEqual(mots[:2], ["content", "insert"])
            for mot in mots[2:]:
                self.assertTrue(mot in ("--uri", "--bind") or mot.startswith("content://") or ":" in mot, mot)

    def test_identifiants_verifies(self):
        for mauvais in ("1; reboot", "", "a1", "1 2"):
            with self.assertRaises(ValueError):
                ct.commande_supprimer(mauvais)
            with self.assertRaises(ValueError):
                ct.commandes_donnees(mauvais, Contact())
            with self.assertRaises(ValueError):
                ct.commandes_effacer_donnees(mauvais)

    def test_compte_dangereux_ignore(self):
        self.assertNotIn("account_type", ct.script_contact_brut(("x'; reboot", "a")))
        self.assertIn("account_type", ct.script_contact_brut(("com.google", "moi@example.com")))
        self.assertNotIn("account_type", ct.script_contact_brut(None))

    def test_supprimer(self):
        self.assertEqual(shlex.split(ct.commande_supprimer("12"))[-1], "_id=12")


class FauxTelephone:
    """Simule le téléphone : garde ses contacts et comprend les commandes « content »."""

    def __init__(self, refuse=False, double=False):
        self.bruts = {"1": ("0", "com.google", "moi@x"), "2": ("0", "", "")}
        self.donnees = []
        self.prochain = 10
        self.refuse = refuse
        self.double = double
        self.commandes = []

    def __call__(self, commande, delai):
        self.commandes.append(commande)
        if commande[4:6] == ["content", "query"]:
            if "raw_contacts" in commande[7]:
                return 0, "".join(f"Row: {i} _id={k}, deleted={d}, account_type={t or 'NULL'}, account_name={n or 'NULL'}\n" for i, (k, (d, t, n)) in enumerate(self.bruts.items()))
            return 0, "".join(f"Row: {i} raw_contact_id={r}, mimetype={m}, data1={a}, data2={b}, data3={c}, data4=NULL\n" for i, (r, m, a, b, c) in enumerate(self.donnees))
        if self.refuse:
            return 0, "java.lang.SecurityException: Permission Denial\n"
        for instruction in commande[4].split("; "):
            mots = shlex.split(instruction)
            liaisons = {m.split(":", 2)[0]: m.split(":", 2)[2] for m in (mots[i + 1] for i, x in enumerate(mots) if x == "--bind")}
            if mots[1] == "insert" and "raw_contacts" in mots[3]:
                for _ in range(2 if self.double else 1):
                    self.bruts[str(self.prochain)] = ("0", liaisons.get("account_type", ""), liaisons.get("account_name", ""))
                    self.prochain += 1
            elif mots[1] == "insert":
                self.donnees.append((liaisons["raw_contact_id"], liaisons["mimetype"], liaisons.get("data1", "NULL"), liaisons.get("data2", "NULL"), liaisons.get("data3", "NULL")))
            elif mots[1] == "delete" and "raw_contacts" in mots[3]:
                cle = mots[-1].split("=")[1]
                self.bruts[cle] = ("1", "", "")
            elif mots[1] == "delete":
                mot = mots[-1]
                ident = mot.split(" ")[0].split("=")[1]
                mime = mot.split("mimetype='")[1].rstrip("'")
                self.donnees = [d for d in self.donnees if not (d[0] == ident and d[1] == mime)]
        return 0, ""


class TestEcriture(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        patcher1 = mock.patch.object(ct.reseau, "verifier_liaison_actuelle", return_value=Resultat(OK, "ok"))
        patcher2 = mock.patch.object(ct.reseau, "liaison_actuelle", return_value=("192.168.1.50:5555", "device"))
        patcher1.start(); patcher2.start()
        self.addCleanup(patcher1.stop); self.addCleanup(patcher2.stop); self.addCleanup(self._d.cleanup)

    def telephone(self, faux):
        return ct.Telephone("192.168.1.50", lanceur=faux, dossier_sauvegardes=Path(self._d.name))

    def test_ajout(self):
        faux = FauxTelephone()
        neuf = Contact(prenom="Anna", nom="Test", numeros=[{"type": "mobile", "numero": "0612345678"}], emails=["a@b.fr"])
        autre = Contact(societe="ACME")
        nouveaux, sauvegarde = self.telephone(faux).ecrire([neuf, autre], [], [])
        self.assertEqual(sorted(nouveaux.values()), ["10", "11"])
        self.assertTrue(sauvegarde.exists())
        # Le contact est relisible avec ses données
        relus = {c.tel_id: c for c in self.telephone(faux).lire()}
        self.assertEqual(relus[nouveaux[neuf.id]].prenom, "Anna")
        self.assertEqual(relus[nouveaux[neuf.id]].numeros[0]["numero"], "0612345678")
        self.assertEqual(relus[nouveaux[autre.id]].societe, "ACME")
        # Les nouveaux contacts sont rangés dans le compte le plus utilisé
        self.assertEqual(faux.bruts["10"][1:], ("com.google", "moi@x"))

    def test_modification_et_suppression(self):
        faux = FauxTelephone()
        tel = self.telephone(faux)
        nouveaux, _ = tel.ecrire([Contact(prenom="Anna", numeros=[{"type": "mobile", "numero": "0612345678"}])], [], [])
        tel_id = next(iter(nouveaux.values()))
        modifie = Contact(prenom="Anne", tel_id=tel_id, numeros=[{"type": "travail", "numero": "0700000000"}])
        tel.ecrire([], [modifie], [])
        relu = next(c for c in tel.lire() if c.tel_id == tel_id)
        self.assertEqual(relu.prenom, "Anne")
        self.assertEqual([n["numero"] for n in relu.numeros], ["0700000000"])
        tel.ecrire([], [], [tel_id])
        self.assertNotIn(tel_id, [c.tel_id for c in tel.lire()])

    def test_suppression_d_un_id_inconnu_ne_touche_rien(self):
        faux = FauxTelephone()
        self.telephone(faux).ecrire([], [], ["999"])
        self.assertFalse(any("content delete" in " ".join(c) for c in faux.commandes))

    def test_refus_du_telephone(self):
        with self.assertRaises(ct.ErreurTelephone) as e:
            self.telephone(FauxTelephone(refuse=True)).ecrire([Contact(prenom="A")], [], [])
        self.assertIn("refusé", str(e.exception))

    def test_nombre_de_contacts_incoherent(self):
        faux = FauxTelephone(double=True)
        with self.assertRaises(ct.ErreurTelephone):
            self.telephone(faux).ecrire([Contact(prenom="A")], [], [])
        # Aucune donnée n'a été écrite sur de mauvais identifiants
        self.assertEqual(faux.donnees, [])

    def test_sauvegardes_limitees(self):
        tel = self.telephone(FauxTelephone())
        for i in range(5):
            (Path(self._d.name) / f"sauvegarde-telephone-2020010{i}-000000.vcf").write_text("x")
        tel.sauvegarder([])
        self.assertEqual(len(list(Path(self._d.name).glob("sauvegarde-telephone-*.vcf"))), 3)

    def test_telephone_injoignable(self):
        with mock.patch.object(ct.reseau, "verifier_liaison_actuelle", return_value=Resultat("erreur", "adb coupé")):
            with self.assertRaises(ct.ErreurTelephone):
                self.telephone(FauxTelephone()).lire()


if __name__ == "__main__":
    unittest.main()
