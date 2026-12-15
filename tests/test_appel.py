"""Tests des appels (téléphone simulé : aucun adb réel)."""

import os
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from appli import appel  # noqa: E402
from appli.reseau import ERREUR, OK, Resultat  # noqa: E402

DEUX_SIM_SONNE = (
    "  mCallState=0\n  mCallIncomingNumber=\n  mCallState=1\n  mCallIncomingNumber=+33612345678\n"
)
EN_APPEL = "  mCallState=2\n  mCallIncomingNumber=\n  mCallState=0\n  mCallIncomingNumber=\n"


class TestLecture(unittest.TestCase):
    def test_repos(self):
        self.assertEqual(appel.lire_etat("mCallState=0\nmCallState=0\n"), (0, ""))

    def test_sonnerie_avec_numero_de_la_bonne_sim(self):
        self.assertEqual(appel.lire_etat(DEUX_SIM_SONNE), (1, "+33612345678"))

    def test_en_appel_sans_numero(self):
        self.assertEqual(appel.lire_etat(EN_APPEL), (2, ""))

    def test_numero_hostile_filtre(self):
        self.assertEqual(appel.lire_etat("mCallState=1\nmCallIncomingNumber=06;rm\n"), (1, "06"))

    def test_numero_null_et_masque(self):
        self.assertEqual(appel.lire_etat("mCallState=1\nmCallIncomingNumber=null\n"), (1, ""))

    def test_sortie_incomprehensible(self):
        self.assertEqual(appel.lire_etat("n'importe quoi"), (0, ""))
        self.assertEqual(appel.lire_etat("mCallState=9"), (0, ""))


class TestMicro(unittest.TestCase):
    def test_lecture(self):
        self.assertTrue(appel.lire_micro_coupe("  mic mute FromApi=true from system=true\n"))
        self.assertFalse(appel.lire_micro_coupe("  mic mute FromApi=false from system=false\n"))
        self.assertIsNone(appel.lire_micro_coupe("rien"))
        # Lignes réelles relevées sur le téléphone
        libre = "mic mute FromSwitch=false FromRestrictions=false FromApi=false from system=false"
        bloque = "mic mute FromSwitch=false FromRestrictions=false FromApi=false from system=true"
        self.assertFalse(appel.lire_micro_coupe(libre))
        self.assertTrue(appel.lire_micro_coupe(bloque))

    def _executer(self, avant, apres):
        sorties = iter([(0, f"mic mute FromApi={avant} from system={avant}"), (0, ""), (0, f"mic mute FromApi={apres} from system={apres}")])
        with mock.patch.object(appel.reseau, "verifier_liaison_actuelle", return_value=Resultat(OK, "OK")), \
             mock.patch.object(appel.reseau, "liaison_actuelle", return_value=("a:1", "device")), \
             mock.patch.object(appel.time, "sleep"), \
             mock.patch.object(appel, "_lancer", side_effect=lambda c, d: next(sorties)):
            return appel.executer(appel.MUTE, "1.2.3.4")

    def test_mute_reussi(self):
        r = self._executer("false", "true")
        self.assertEqual((r.niveau, r.message), (OK, appel.MICRO_COUPE))
        r = self._executer("true", "false")
        self.assertEqual((r.niveau, r.message), (OK, appel.MICRO_ACTIF))

    def test_mute_sans_effet(self):
        self.assertEqual(self._executer("false", "false").niveau, ERREUR)


class TestCorrection(unittest.TestCase):
    def _corriger(self, etats):
        """etats : sorties successives de « dumpsys audio » ; renvoie (résultat, nombre de touches envoyées)."""
        sorties = iter(etats)
        touches = []

        def faux(commande, delai):
            if "dumpsys" in commande:
                return 0, next(sorties)
            touches.append(commande[-1])
            return 0, ""

        with mock.patch.object(appel.reseau, "verifier_liaison_actuelle", return_value=Resultat(OK, "OK")), \
             mock.patch.object(appel.reseau, "liaison_actuelle", return_value=("a:1", "device")), \
             mock.patch.object(appel.time, "sleep"), \
             mock.patch.object(appel, "_lancer", side_effect=faux):
            return appel.executer(appel.CORRIGER_MICRO, "1.2.3.4"), touches

    def test_micro_resté_coupé_est_remis(self):
        r, touches = self._corriger(["mic mute FromApi=true from system=true", "mic mute FromApi=false from system=false"])
        self.assertEqual((r.niveau, r.message, touches), (OK, appel.MICRO_ACTIF, ["KEYCODE_MUTE"]))

    def test_micro_deja_actif_aucune_touche(self):
        r, touches = self._corriger(["mic mute FromApi=false from system=false"])
        self.assertEqual((r.niveau, touches), (OK, []))

    def test_etat_inconnu_aucune_touche(self):
        r, touches = self._corriger(["rien"])
        self.assertEqual((r.niveau, touches), (OK, []))

    def test_echec_de_correction(self):
        coupe = "mic mute FromApi=true from system=true"
        r, _ = self._corriger([coupe, coupe])
        self.assertEqual(r.niveau, ERREUR)


class TestCommandes(unittest.TestCase):
    def test_numero_valide(self):
        for bon in ("0612345678", "+33612345678", "*123#", "1" * 32):
            self.assertTrue(appel.numero_valide(bon), bon)
        for mauvais in ("", "06 12", "1;reboot", "$(id)", "1\n2", "1" * 33, "abc", "0612\n"):
            self.assertFalse(appel.numero_valide(mauvais), repr(mauvais))

    def test_appeler_encode(self):
        cmd = appel.commande(appel.APPELER, "ID", "+33*1#")
        self.assertEqual(cmd[-1], "tel:%2B33%2A1%23")
        self.assertEqual(cmd[:4], ["adb", "-s", "ID", "shell"])

    def test_appeler_refuse_injection(self):
        with self.assertRaises(ValueError):
            appel.commande(appel.APPELER, "ID", "1;reboot")

    def test_touches(self):
        self.assertEqual(appel.commande(appel.DECROCHER, "ID")[-1], "KEYCODE_CALL")
        self.assertEqual(appel.commande(appel.RACCROCHER, "ID")[-1], "KEYCODE_ENDCALL")
        self.assertEqual(appel.commande(appel.MUTE, "ID")[-1], "KEYCODE_MUTE")

    def test_action_inconnue(self):
        with self.assertRaises(ValueError):
            appel.commande("format", "ID")


class TestExecuter(unittest.TestCase):
    def test_succes(self):
        with mock.patch.object(appel.reseau, "verifier_liaison_actuelle", return_value=Resultat(OK, "OK")), \
             mock.patch.object(appel.reseau, "liaison_actuelle", return_value=("1.2.3.4:5", "device")), \
             mock.patch.object(appel, "_lancer", return_value=(0, "")) as l:
            self.assertEqual(appel.executer(appel.RACCROCHER, "1.2.3.4").niveau, OK)
            self.assertIn("KEYCODE_ENDCALL", l.call_args[0][0])

    def test_liaison_perdue_pas_de_commande(self):
        with mock.patch.object(appel.reseau, "verifier_liaison_actuelle", return_value=Resultat(ERREUR, "x")), \
             mock.patch.object(appel, "_lancer") as l:
            r = appel.executer(appel.DECROCHER, "1.2.3.4")
            self.assertEqual(r.niveau, ERREUR)
            l.assert_not_called()

    def test_numero_invalide_aucun_contact(self):
        with mock.patch.object(appel.reseau, "verifier_liaison_actuelle") as v:
            self.assertEqual(appel.executer(appel.APPELER, "1.2.3.4", "1;x").niveau, ERREUR)
            v.assert_not_called()

    def test_refus_du_telephone(self):
        with mock.patch.object(appel.reseau, "verifier_liaison_actuelle", return_value=Resultat(OK, "OK")), \
             mock.patch.object(appel.reseau, "liaison_actuelle", return_value=("a:1", "device")), \
             mock.patch.object(appel, "_lancer", return_value=(0, "Error: Activity not started")):
            self.assertEqual(appel.executer(appel.APPELER, "1.2.3.4", "0612345678").niveau, ERREUR)

    def test_delai(self):
        with mock.patch.object(appel.reseau, "verifier_liaison_actuelle", return_value=Resultat(OK, "OK")), \
             mock.patch.object(appel.reseau, "liaison_actuelle", return_value=("a:1", "device")), \
             mock.patch.object(appel, "_lancer", side_effect=subprocess.TimeoutExpired("adb", 8)):
            self.assertEqual(appel.executer(appel.MUTE, "1.2.3.4").niveau, ERREUR)

    def test_lecture_etat_telephone(self):
        with mock.patch.object(appel.reseau, "liaison_actuelle", return_value=None):
            self.assertEqual(appel.lire_telephone("1.2.3.4"), (0, "", False))
        with mock.patch.object(appel.reseau, "liaison_actuelle", return_value=("a:1", "device")), \
             mock.patch.object(appel, "_lancer", return_value=(0, DEUX_SIM_SONNE)):
            self.assertEqual(appel.lire_telephone("1.2.3.4"), (1, "+33612345678", True))
        with mock.patch.object(appel.reseau, "liaison_actuelle", return_value=("a:1", "device")), \
             mock.patch.object(appel, "_lancer", return_value=(1, "")):
            self.assertIsNone(appel.lire_telephone("1.2.3.4"))


if __name__ == "__main__":
    unittest.main()
