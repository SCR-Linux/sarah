"""Tests des numéros venus de l'extérieur, des messages entre lancements et de l'intégration au bureau."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from appli import integration_bureau, protocole, selection  # noqa: E402
from appli.annuaire import Annuaire  # noqa: E402
from appli.contact import Contact  # noqa: E402


class TestSelection(unittest.TestCase):

    def test_liens(self):
        self.assertEqual(selection.numero_depuis_lien("tel:+33612345678"), "+33612345678")
        self.assertEqual(selection.numero_depuis_lien("tel:06%2012%2034%2056%2078"), "0612345678")
        self.assertEqual(selection.numero_depuis_lien("TEL:0612345678;ext=12"), "0612345678")
        self.assertEqual(selection.numero_depuis_lien("callto://0612345678"), "0612345678")
        for mauvais in ("http://x.fr", "tel:", "mailto:a@b.fr", "tel:abc", ""):
            self.assertIsNone(selection.numero_depuis_lien(mauvais), mauvais)

    def test_arguments(self):
        self.assertEqual(selection.action_depuis_arguments(["--appeler", "06 12"]), ("appeler", "0612"))
        self.assertEqual(selection.action_depuis_arguments(["--ajouter", "+3361"]), ("ajouter", "+3361"))
        self.assertEqual(selection.action_depuis_arguments(["tel:0612"]), ("lien", "0612"))
        self.assertIsNone(selection.action_depuis_arguments(["--afficher"]))
        self.assertIsNone(selection.action_depuis_arguments(["--appeler"]))


class TestProtocole(unittest.TestCase):
    def test_aller_retour(self):
        for action in selection.ACTIONS:
            donnees = protocole.message_action(action, "+33612345678")
            self.assertLessEqual(len(donnees), protocole.TAILLE_MAX)
            self.assertEqual(protocole.analyser_action(donnees), (action, "+33612345678"))

    def test_messages_refuses(self):
        for donnees in (b"", b"afficher", b"action:autre:0612", b"action:appeler:06 12", b"action:appeler:06;ls", b"action:appeler:", b"\xff\xfe", b"action:appeler:0612:1"):
            self.assertIsNone(protocole.analyser_action(donnees), donnees)

    def test_affichage_inchange(self):
        self.assertTrue(protocole.demande_affichage(protocole.MESSAGE_AFFICHER))


class TestGestionnaire(unittest.TestCase):
    def test_fichier_desktop(self):
        with tempfile.TemporaryDirectory() as dossier:
            fichier = Path(dossier) / "apps" / "sarah-appel.desktop"
            integration_bureau.ecrire_gestionnaire(fichier, dossier_projet=Path("/opt/mon projet"), python="/usr/bin/python3")
            texte = fichier.read_text(encoding="utf-8")
        self.assertIn("Exec=/usr/bin/python3 -m appli %u", texte)
        self.assertIn("x-scheme-handler/tel;x-scheme-handler/callto;", texte)
        self.assertIn("NoDisplay=true", texte)
        self.assertIn("Path=/opt/mon projet", texte)


class TestProfilsBrouillon(unittest.TestCase):
    def setUp(self):
        self._dossier = tempfile.TemporaryDirectory()
        self.fichier = Path(self._dossier.name) / "annuaire.json"
        self.annuaire = Annuaire(self.fichier)
        self.annuaire.ajouter(Contact(prenom="Abel", numeros=[{"type": "mobile", "numero": "0612345678"}]))

    def tearDown(self):
        self._dossier.cleanup()

    def test_brouillon_n_ecrit_rien_avant_application(self):
        avant = self.fichier.read_bytes()
        b = self.annuaire.brouillon()
        b.renommer_profil(0, "Maison")
        b.vider_profil(0)
        b.deplacer_profil(0, 1)
        self.assertEqual(self.annuaire.noms_profils[0], "Profil 1")
        self.assertEqual(len(self.annuaire.contacts), 1)
        self.assertEqual(self.fichier.read_bytes(), avant)

    def test_application_du_brouillon(self):
        b = self.annuaire.brouillon()
        b.renommer_profil(0, "Maison")
        b.deplacer_profil(0, 1)
        self.annuaire.appliquer_brouillon(b)
        self.assertEqual(self.annuaire.noms_profils[:2], ["Profil 2", "Maison"])
        # Le profil actif suit son profil déplacé
        self.assertEqual(self.annuaire.nom_actif, "Maison")
        self.assertEqual(Annuaire(self.fichier).noms_profils[:2], ["Profil 2", "Maison"])

    def test_vider_garde_le_nom(self):
        self.annuaire.vider_profil(0)
        self.assertEqual((self.annuaire.nom_actif, len(self.annuaire.contacts)), ("Profil 1", 0))

    def test_deplacer_aux_bornes_et_libelle(self):
        self.assertEqual(self.annuaire.deplacer_profil(0, -1), 0)
        self.assertEqual(self.annuaire.deplacer_profil(2, 1), 2)
        self.assertEqual(self.annuaire.libelle_profil(0), "Profil 1   (1 contact)")
        self.assertEqual(self.annuaire.libelle_profil(1), "Profil 2   (0 contact)")

    def test_nom_identique_refuse_dans_le_brouillon(self):
        from appli.annuaire import ErreurAnnuaire
        with self.assertRaises(ErreurAnnuaire):
            self.annuaire.brouillon().renommer_profil(1, "profil 1")


class TestLimiteNumero(unittest.TestCase):
    def test_limite_de_15_sans_le_plus(self):
        from appli.numero import limiter
        self.assertEqual(limiter("+123456789012345678"), "+123456789012345")
        self.assertEqual(limiter("1234567890123456"), "123456789012345")
        self.assertEqual(limiter("0612345678"), "0612345678")
        self.assertEqual(limiter("*#123456789012345"), "*#1234567890123")


class TestProfilsHistorique(unittest.TestCase):
    def test_etat_restaurer(self):
        with tempfile.TemporaryDirectory() as dossier:
            a = Annuaire(Path(dossier) / "a.json")
            b = a.brouillon()
            avant = b.etat()
            b.renommer_profil(0, "X")
            b.vider_profil(1)
            b.deplacer_profil(0, 1)
            apres = b.etat()
            b.restaurer(avant)
            self.assertEqual(b.noms_profils, ["Profil 1", "Profil 2", "Profil 3"])
            b.restaurer(apres)
            self.assertEqual(b.noms_profils[:2], ["Profil 2", "X"])
            # Les instantanés sont indépendants de l'état courant
            b.renommer_profil(0, "Y")
            b.restaurer(avant)
            self.assertEqual(b.noms_profils[0], "Profil 1")


if __name__ == "__main__":
    unittest.main()


class TestDispositionLettres(unittest.TestCase):
    def test_validation(self):
        import tempfile
        from pathlib import Path
        from appli import config as cfg
        # Fichier de réglages temporaire : les vrais réglages ne sont jamais touchés
        with tempfile.TemporaryDirectory() as dossier:
            c = cfg.Config(Path(dossier) / "config.json")
            self.assertEqual(c.get("disposition_lettres"), "gauche")
            c.set("disposition_lettres", "droite")
            self.assertEqual(c.get("disposition_lettres"), "droite")
            with self.assertRaises(ValueError):
                c.set("disposition_lettres", "milieu")


class TestAnnuaireIllisible(unittest.TestCase):
    def test_fichier_abime_mis_de_cote(self):
        import tempfile
        from pathlib import Path
        from appli.annuaire import Annuaire
        with tempfile.TemporaryDirectory() as dossier:
            fichier = Path(dossier) / "annuaire.json"
            fichier.write_text("{ pas du json", encoding="utf-8")
            a = Annuaire(fichier)
            # Le fichier abîmé est conservé à part, avant tout nouvel enregistrement
            self.assertEqual(a.fichier_illisible, "annuaire.json.illisible")
            self.assertEqual((Path(dossier) / "annuaire.json.illisible").read_text(encoding="utf-8"), "{ pas du json")
            a.enregistrer()
            self.assertTrue(fichier.exists())
            # Un fichier sain, ou absent, ne déclenche rien
            self.assertEqual(Annuaire(fichier).fichier_illisible, "")
            self.assertEqual(Annuaire(Path(dossier) / "autre.json").fichier_illisible, "")

    def test_structure_invalide(self):
        import tempfile
        from pathlib import Path
        from appli.annuaire import Annuaire
        with tempfile.TemporaryDirectory() as dossier:
            fichier = Path(dossier) / "annuaire.json"
            fichier.write_text('{"profils": 3}', encoding="utf-8")
            self.assertEqual(Annuaire(fichier).fichier_illisible, "annuaire.json.illisible")
