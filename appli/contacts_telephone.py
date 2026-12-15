"""Contacts du téléphone via adb : lecture, écriture (prudente) et sauvegarde VCF (sans Qt, donc testable seule).

Tout ce qui est envoyé au téléphone passe par « adb shell », dont la ligne est relue par le shell du téléphone :
chaque valeur est donc protégée avec shlex.quote, et les identifiants sont vérifiés (chiffres seuls).
"""

import re
import shlex
import subprocess
import time
from collections import Counter
from pathlib import Path

from . import reseau, vcf
from .commande import OutilAbsent, lancer as _lancer
from .config import DOSSIER_CONFIG
from .contact import Contact
from .reseau import ERREUR, OK, Resultat

# Adresses du fournisseur de contacts d'Android
URI_DONNEES = "content://com.android.contacts/data"
URI_CONTACTS_BRUTS = "content://com.android.contacts/raw_contacts"

# Types de données (mimetypes) gérés par Sarah
MIME_NOM = "vnd.android.cursor.item/name"
MIME_TEL = "vnd.android.cursor.item/phone_v2"
MIME_EMAIL = "vnd.android.cursor.item/email_v2"
MIME_SOCIETE = "vnd.android.cursor.item/organization"
MIME_NOTE = "vnd.android.cursor.item/note"
MIMES_GERES = (MIME_NOM, MIME_TEL, MIME_EMAIL, MIME_SOCIETE, MIME_NOTE)

# Types de numéro d'Android : 1 domicile, 2 mobile, 3 travail, 7 autre
TYPE_ANDROID = {"domicile": 1, "mobile": 2, "travail": 3, "autre": 7}
TYPE_SARAH = {1: "domicile", 2: "mobile", 3: "travail"}

# Délais, en secondes
DELAI_LECTURE = 60
DELAI_ECRITURE = 40

# Nombre de contacts créés par commande adb (ligne de commande de taille raisonnable)
LOT = 25

# Sauvegardes automatiques avant écriture : on garde les plus récentes
DOSSIER_SAUVEGARDES = DOSSIER_CONFIG
MOTIF_SAUVEGARDE = "sauvegarde-telephone-*.vcf"
SAUVEGARDES_GARDEES = 3

_COLONNES_DONNEES = ("raw_contact_id", "mimetype", "data1", "data2", "data3", "data4")
_DEBUT_LIGNE = re.compile(r"^Row: \d+ ", re.MULTILINE)
_COMPTE_SUR = re.compile(r"[A-Za-z0-9_.@+\- ]{1,100}")


def _decouper_lignes(sortie: str) -> list[str]:
    """Sépare la sortie de « content query » en lignes « Row: N … » (une valeur peut contenir un saut de ligne)."""
    debuts = [m.start() for m in _DEBUT_LIGNE.finditer(sortie)]
    fins = debuts[1:] + [len(sortie)]
    return [sortie[d:f].rstrip("\n") for d, f in zip(debuts, fins)]


def _lire_colonnes(ligne: str, colonnes: tuple[str, ...]) -> dict[str, str]:
    """Extrait {colonne: valeur} d'une ligne « Row: N a=1, b=2 » ; « NULL » devient une chaîne vide."""
    positions = []
    for colonne in colonnes:
        trouve = re.search(r"(?:^|[ ,])" + re.escape(colonne) + "=", ligne)
        if trouve:
            positions.append((trouve.start(), trouve.end(), colonne))
    positions.sort()
    valeurs = {}
    for i, (_debut, fin_nom, colonne) in enumerate(positions):
        fin = positions[i + 1][0] if i + 1 < len(positions) else len(ligne)
        valeur = ligne[fin_nom:fin].rstrip(",").rstrip()
        valeurs[colonne] = "" if valeur == "NULL" else valeur
    return valeurs


def lire_contacts_bruts(sortie: str) -> dict[str, dict]:
    """Analyse la sortie de la lecture de raw_contacts : {identifiant: {"deleted": bool, "compte": (type, nom)}}."""
    resultat = {}
    for ligne in _decouper_lignes(sortie):
        valeurs = _lire_colonnes(ligne, ("_id", "deleted", "account_type", "account_name"))
        identifiant = valeurs.get("_id", "")
        if identifiant.isdigit():
            resultat[identifiant] = {"deleted": valeurs.get("deleted", "0") not in ("0", ""), "compte": (valeurs.get("account_type", ""), valeurs.get("account_name", ""))}
    return resultat


def construire_contacts(sortie_donnees: str, bruts: dict[str, dict]) -> list[Contact]:
    """Assemble les contacts à partir des lignes de données ; les contacts supprimés sont ignorés."""
    par_id: dict[str, Contact] = {}
    for ligne in _decouper_lignes(sortie_donnees):
        v = _lire_colonnes(ligne, _COLONNES_DONNEES)
        identifiant = v.get("raw_contact_id", "")
        if not identifiant.isdigit() or identifiant not in bruts or bruts[identifiant]["deleted"]:
            continue
        contact = par_id.setdefault(identifiant, Contact(tel_id=identifiant, cree=float(identifiant)))
        mime = v.get("mimetype", "")
        if mime == MIME_NOM:
            contact.prenom, contact.nom = v.get("data2", ""), v.get("data3", "")
            # Seul un nom affiché est connu : on le garde comme prénom
            if not (contact.prenom or contact.nom):
                contact.prenom = v.get("data1", "")
        elif mime == MIME_TEL and v.get("data1"):
            try:
                genre = TYPE_SARAH.get(int(v.get("data2", "")), "autre")
            except ValueError:
                genre = "autre"
            contact.numeros.append({"type": genre, "numero": v["data1"]})
        elif mime == MIME_EMAIL and v.get("data1"):
            contact.emails.append(v["data1"])
        elif mime == MIME_SOCIETE:
            contact.societe = v.get("data1", "")
        elif mime == MIME_NOTE:
            contact.note = v.get("data1", "")
    # Un contact sans aucune ligne de données (donc sans nom ni numéro) existe aussi dans le téléphone
    for identifiant, brut in bruts.items():
        if not brut["deleted"] and identifiant not in par_id:
            par_id[identifiant] = Contact(tel_id=identifiant, cree=float(identifiant))
    return [c.nettoyer() for c in sorted(par_id.values(), key=lambda c: c.cree)]


# ---------- Commandes ----------

def commande_requete(identifiant: str, uri: str, projection: str) -> list[str]:
    """Commande adb de lecture d'une table de contacts."""
    return ["adb", "-s", identifiant, "shell", "content", "query", "--uri", uri, "--projection", projection]


def _lier(colonne: str, genre: str, valeur) -> str:
    """Un argument « --bind colonne:genre:valeur » protégé pour le shell du téléphone."""
    return "--bind " + shlex.quote(f"{colonne}:{genre}:{valeur}")


def _inserer(uri: str, liaisons: list[str]) -> str:
    return f"content insert --uri {shlex.quote(uri)} " + " ".join(liaisons)


def script_contact_brut(compte: tuple[str, str] | None) -> str:
    """Commande qui crée un contact brut vide (dans le compte donné, sinon sans compte : local au téléphone)."""
    liaisons = []
    if compte and compte[0] and compte[1] and _COMPTE_SUR.fullmatch(compte[0]) and _COMPTE_SUR.fullmatch(compte[1]):
        liaisons = [_lier("account_type", "s", compte[0]), _lier("account_name", "s", compte[1])]
    return _inserer(URI_CONTACTS_BRUTS, liaisons)


def commandes_donnees(tel_id: str, contact: Contact) -> list[str]:
    """Commandes qui écrivent les données (nom, numéros, e-mails, société, note) d'un contact brut du téléphone."""
    if not tel_id.isdigit():
        raise ValueError("Identifiant de contact invalide")
    base = [_lier("raw_contact_id", "i", tel_id)]
    lignes = []
    if contact.prenom or contact.nom:
        lignes.append(_inserer(URI_DONNEES, base + [
            _lier("mimetype", "s", MIME_NOM), _lier("data2", "s", contact.prenom), _lier("data3", "s", contact.nom),
            _lier("data1", "s", " ".join(p for p in (contact.prenom, contact.nom) if p))]))
    for n in contact.numeros:
        lignes.append(_inserer(URI_DONNEES, base + [
            _lier("mimetype", "s", MIME_TEL), _lier("data1", "s", n["numero"]), _lier("data2", "i", TYPE_ANDROID.get(n["type"], 7))]))
    for adresse in contact.emails:
        lignes.append(_inserer(URI_DONNEES, base + [_lier("mimetype", "s", MIME_EMAIL), _lier("data1", "s", adresse), _lier("data2", "i", 3)]))
    if contact.societe:
        lignes.append(_inserer(URI_DONNEES, base + [_lier("mimetype", "s", MIME_SOCIETE), _lier("data1", "s", contact.societe)]))
    if contact.note:
        lignes.append(_inserer(URI_DONNEES, base + [_lier("mimetype", "s", MIME_NOTE), _lier("data1", "s", contact.note)]))
    return lignes


def commandes_effacer_donnees(tel_id: str) -> list[str]:
    """Commandes qui effacent les données gérées par Sarah d'un contact (le reste, comme la photo, n'est pas touché)."""
    if not tel_id.isdigit():
        raise ValueError("Identifiant de contact invalide")
    return [
        f"content delete --uri {shlex.quote(URI_DONNEES)} --where " + shlex.quote(f"raw_contact_id={tel_id} AND mimetype='{mime}'")
        for mime in MIMES_GERES
    ]


def commande_supprimer(tel_id: str) -> str:
    """Commande qui supprime un contact du téléphone."""
    if not tel_id.isdigit():
        raise ValueError("Identifiant de contact invalide")
    return f"content delete --uri {shlex.quote(URI_CONTACTS_BRUTS)} --where " + shlex.quote(f"_id={tel_id}")


def _compte_principal(bruts: dict[str, dict]) -> tuple[str, str] | None:
    """Compte le plus utilisé par les contacts actuels (les nouveaux contacts y seront rangés, donc synchronisés comme eux)."""
    comptes = Counter(b["compte"] for b in bruts.values() if not b["deleted"] and b["compte"][0] and b["compte"][1])
    return comptes.most_common(1)[0][0] if comptes else None


# ---------- Opérations ----------

class Telephone:
    """Accès aux contacts du téléphone relié. « lanceur » permet de simuler adb dans les tests."""

    def __init__(self, ip: str, lanceur=_lancer, dossier_sauvegardes: Path = DOSSIER_SAUVEGARDES) -> None:
        self._ip = ip
        self._lanceur = lanceur
        self._dossier = Path(dossier_sauvegardes)

    def _identifiant(self) -> str:
        """Vérifie la liaison (la rétablit si besoin) et renvoie l'identifiant adb ; lève ErreurTelephone sinon."""
        verification = reseau.verifier_liaison_actuelle(self._ip)
        if verification.niveau != OK:
            raise ErreurTelephone(f"Téléphone injoignable : {verification.message}")
        liaison = reseau.liaison_actuelle(self._ip)
        if liaison is None:
            raise ErreurTelephone("Téléphone injoignable")
        return liaison[0]

    def _executer(self, commande: list[str], delai: int) -> str:
        try:
            code, sortie = self._lanceur(commande, delai)
        except OutilAbsent as erreur:
            raise ErreurTelephone("adb introuvable") from erreur
        except subprocess.TimeoutExpired as erreur:
            raise ErreurTelephone("Pas de réponse du téléphone") from erreur
        if code != 0:
            raise ErreurTelephone("Le téléphone a refusé la commande")
        return sortie

    def _script(self, identifiant: str, lignes: list[str]) -> None:
        """Envoie plusieurs commandes « content » au téléphone en un seul appel adb ; vérifie qu'aucune n'a échoué."""
        sortie = self._executer(["adb", "-s", identifiant, "shell", "; ".join(lignes)], DELAI_ECRITURE)
        minuscules = sortie.lower()
        if "exception" in minuscules or "error" in minuscules or "denied" in minuscules or "permission" in minuscules:
            raise ErreurTelephone("Le téléphone a refusé l'écriture des contacts (" + " ".join(sortie.split())[:120] + ")")

    def _lire(self, identifiant: str) -> tuple[list[Contact], dict[str, dict]]:
        bruts_sortie = self._executer(commande_requete(identifiant, URI_CONTACTS_BRUTS, "_id:deleted:account_type:account_name"), DELAI_LECTURE)
        bruts = lire_contacts_bruts(bruts_sortie)
        donnees = self._executer(commande_requete(identifiant, URI_DONNEES, ":".join(_COLONNES_DONNEES)), DELAI_LECTURE)
        return construire_contacts(donnees, bruts), bruts

    def lire(self) -> list[Contact]:
        """Lit tous les contacts du téléphone (lève ErreurTelephone en cas d'échec)."""
        contacts, _bruts = self._lire(self._identifiant())
        return contacts

    def sauvegarder(self, contacts: list[Contact]) -> Path:
        """Écrit une sauvegarde VCF des contacts du téléphone (les trois plus récentes sont gardées) et renvoie son chemin."""
        self._dossier.mkdir(parents=True, exist_ok=True)
        chemin = self._dossier / time.strftime("sauvegarde-telephone-%Y%m%d-%H%M%S.vcf")
        vcf.ecrire_fichier(chemin, contacts)
        anciennes = sorted(self._dossier.glob(MOTIF_SAUVEGARDE))
        for ancienne in anciennes[:-SAUVEGARDES_GARDEES]:
            try:
                ancienne.unlink()
            except OSError:
                pass
        return chemin

    def ecrire(self, ajouts: list[Contact], modifies: list[Contact], supprimes: list[str]) -> tuple[dict[str, str], Path]:
        """Envoie les changements au téléphone. Renvoie ({id Sarah: identifiant téléphone des nouveaux}, sauvegarde faite avant).

        Ordre de sécurité : sauvegarde VCF du téléphone, écriture, relecture de contrôle.
        """
        identifiant = self._identifiant()
        avant, bruts = self._lire(identifiant)
        sauvegarde = self.sauvegarder(avant)
        ids_avant = set(bruts)
        presents = {c.tel_id for c in avant}
        compte = _compte_principal(bruts)

        # Contacts déjà dans le téléphone : on remplace leurs données gérées par Sarah ; on n'efface que ce qui existe
        a_modifier = [c for c in modifies if c.tel_id in presents]
        for lot in _par_lots(a_modifier, 10):
            lignes = []
            for c in lot:
                lignes += commandes_effacer_donnees(c.tel_id) + commandes_donnees(c.tel_id, c)
            self._script(identifiant, lignes)
        a_supprimer = [s for s in supprimes if s in presents]
        for lot in _par_lots(a_supprimer, 50):
            self._script(identifiant, [commande_supprimer(s) for s in lot])

        nouveaux: dict[str, str] = {}
        for lot in _par_lots(ajouts, LOT):
            self._script(identifiant, [script_contact_brut(compte)] * len(lot))
            apres_brut = lire_contacts_bruts(self._executer(commande_requete(identifiant, URI_CONTACTS_BRUTS, "_id:deleted:account_type:account_name"), DELAI_LECTURE))
            crees = sorted((i for i in apres_brut if i not in ids_avant and i not in nouveaux.values()), key=int)
            # Les nouveaux identifiants montent dans l'ordre : on n'écrit que si le compte est exact
            if len(crees) != len(lot):
                raise ErreurTelephone("Le téléphone n'a pas créé le bon nombre de contacts : arrêt par précaution (rien d'autre n'a été écrit)")
            lignes = []
            for contact, tel_id in zip(lot, crees):
                lignes += commandes_donnees(tel_id, contact)
                nouveaux[contact.id] = tel_id
            self._script(identifiant, lignes)

        # Relecture de contrôle
        apres, _ = self._lire(identifiant)
        ids_apres = {c.tel_id for c in apres}
        manquants = [t for t in nouveaux.values() if t not in ids_apres]
        encore = [s for s in a_supprimer if s in ids_apres]
        if manquants or encore:
            raise ErreurTelephone("Contrôle après écriture : le téléphone n'a pas gardé tous les changements")
        return nouveaux, sauvegarde


class ErreurTelephone(Exception):
    """Échec d'une opération sur les contacts du téléphone ; le message est lisible par l'utilisateur."""


def _par_lots(elements: list, taille: int):
    """Découpe une liste en lots de « taille » éléments."""
    for i in range(0, len(elements), taille):
        yield elements[i:i + taille]


def resultat_depuis(exception: Exception) -> Resultat:
    """Transforme une erreur en Resultat (pour les tâches de fond de l'interface)."""
    return Resultat(ERREUR, str(exception))
