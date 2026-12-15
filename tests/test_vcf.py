"""Tests de la lecture et de l'écriture de fichiers vCard."""

import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from appli import vcf  # noqa: E402
from appli.contact import Contact  # noqa: E402


def exemple():
    return Contact(prenom="Éric", nom="Dupont; Jr", societe="ACME, Inc", note="ligne 1\nligne 2, fin\\", emails=["a@b.fr"],
                   numeros=[{"type": "mobile", "numero": "+33612345678"}, {"type": "travail", "numero": "0123456789"}], defaut=1).nettoyer()


class TestVcf(unittest.TestCase):
    def test_aller_retour(self):
        lus = vcf.importer_texte(vcf.exporter([exemple()]))
        self.assertEqual(len(lus), 1)
        c = lus[0]
        self.assertEqual((c.prenom, c.nom, c.societe, c.note), ("Éric", "Dupont; Jr", "ACME, Inc", "ligne 1\nligne 2, fin\\"))
        self.assertEqual(c.numeros, exemple().numeros)
        self.assertEqual(c.defaut, 1)
        self.assertEqual(c.emails, ["a@b.fr"])

    def test_lignes_longues_repliees(self):
        contact = Contact(prenom="é" * 40, nom="x", note="mot " * 100).nettoyer()
        texte = vcf.exporter([contact])
        for ligne in texte.split("\r\n"):
            self.assertLessEqual(len(ligne.encode("utf-8")), 75)
        lu = vcf.importer_texte(texte)[0]
        self.assertEqual(lu.note, contact.note)
        self.assertEqual(lu.prenom, contact.prenom)

    def test_fn_seul(self):
        lus = vcf.importer_texte("BEGIN:VCARD\nVERSION:3.0\nFN:Jean Test\nTEL:0612345678\nEND:VCARD\n")
        self.assertEqual(lus[0].prenom, "Jean Test")
        self.assertEqual(lus[0].numeros[0]["type"], "autre")

    def test_groupes_et_types(self):
        texte = "BEGIN:VCARD\nN:A;B;;;\nitem1.TEL;type=HOME;type=VOICE:0512345678\nTEL;TYPE=CELL:0612345678\nEND:VCARD"
        c = vcf.importer_texte(texte)[0]
        self.assertEqual([n["type"] for n in c.numeros], ["domicile", "mobile"])

    def test_numero_nettoye(self):
        c = vcf.importer_texte("BEGIN:VCARD\nN:A;B\nTEL:+33 (0)6 12-34\nEND:VCARD")[0]
        self.assertEqual(c.numeros[0]["numero"], "+33061234")

    def test_contenu_hostile(self):
        texte = "BEGIN:VCARD\nN:" + "x" * 10000 + ";;\n" + "TEL:1\n" * 100 + "ligne sans deux points\nEND:VCARD\nEND:VCARD\nTEL:5\nBEGIN:VCARD\n"
        lus = vcf.importer_texte(texte)
        self.assertEqual(len(lus), 1)
        self.assertEqual(len(lus[0].nom), 100)
        self.assertEqual(len(lus[0].numeros), 10)

    def test_limite_de_contacts(self):
        texte = "BEGIN:VCARD\nFN:A\nEND:VCARD\n" * (vcf.CONTACTS_MAX + 10)
        self.assertEqual(len(vcf.importer_texte(texte)), vcf.CONTACTS_MAX)

    def test_fichier(self):
        with tempfile.TemporaryDirectory() as d:
            chemin = Path(d) / "x.vcf"
            vcf.ecrire_fichier(chemin, [exemple()])
            self.assertEqual(stat.S_IMODE(os.stat(chemin).st_mode), 0o600)
            self.assertEqual(vcf.lire_fichier(chemin)[0].prenom, "Éric")

    def test_fichier_vide_ou_gros(self):
        with tempfile.TemporaryDirectory() as d:
            vide = Path(d) / "v.vcf"
            vide.write_text("rien", encoding="utf-8")
            with self.assertRaises(vcf.ErreurVcf):
                vcf.lire_fichier(vide)
            gros = Path(d) / "g.vcf"
            gros.write_bytes(b"a" * (vcf.TAILLE_MAX + 1))
            with self.assertRaises(vcf.ErreurVcf):
                vcf.lire_fichier(gros)
            with self.assertRaises(vcf.ErreurVcf):
                vcf.lire_fichier(Path(d) / "absent.vcf")


if __name__ == "__main__":
    unittest.main()
