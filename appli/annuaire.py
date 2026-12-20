"""L'annuaire de Sarah : profils, contacts, recherche, fusions et enregistrement (sans Qt, donc testable seul)."""

import json
import os
import tempfile
import time
import uuid
from pathlib import Path

from .config import DOSSIER_CONFIG
from . import doublons
from .contact import Contact, cle_numero, trier_en_sections

# Fichier de l'annuaire (lisible par l'utilisateur seul : il contient des données personnelles)
FICHIER_ANNUAIRE = DOSSIER_CONFIG / "annuaire.json"

# Profils créés au premier lancement
PROFILS_PAR_DEFAUT = ("Profil 1", "Profil 2", "Profil 3")

# Limites (le fichier peut avoir été modifié ou abîmé : on ne lui fait pas confiance)
LONGUEUR_NOM_PROFIL = 30
MAX_PROFILS = 20
MAX_CONTACTS = 20000
# Taille maximale du fichier lu
TAILLE_MAX_FICHIER = 60 * 1024 * 1024


class ErreurAnnuaire(Exception):
    """Une opération sur l'annuaire est refusée ; le message est lisible par l'utilisateur."""


def _profil_vide(nom: str) -> dict:
    """Crée un profil vide."""
    return {"nom": nom, "contacts": [], "supprimes": [], "telephone": ""}


class Annuaire:
    """Profils d'annuaire et contacts du profil actif. Chaque changement est enregistré aussitôt."""

    def __init__(self, fichier: Path = FICHIER_ANNUAIRE, enregistrer_auto: bool = True) -> None:
        self._fichier = Path(fichier)
        self._auto = enregistrer_auto
        # Profils : liste de {"nom", "contacts": [Contact], "supprimes": [tel_id], "telephone": adresse BT}
        self._profils: list[dict] = []
        self._actif = 0
        # Dernier tri choisi dans l'interface (enregistré avec l'annuaire)
        self.tri = "az"
        # Nom du fichier mis de côté si l'annuaire était illisible (vide sinon)
        self.fichier_illisible = ""
        self._charger()

    # ---------- Fichier ----------

    def _charger(self) -> None:
        """Lit le fichier ; s'il manque ou est illisible, crée les trois profils par défaut."""
        brut = None
        # « abime » : le fichier existe mais son contenu est inutilisable (alors qu'un fichier absent ou inaccessible est normal)
        abime = False
        try:
            if self._fichier.stat().st_size <= TAILLE_MAX_FICHIER:
                brut = json.loads(self._fichier.read_text(encoding="utf-8"))
                abime = not (isinstance(brut, dict) and isinstance(brut.get("profils"), list))
            else:
                abime = True
        except ValueError:
            abime = True
        except OSError:
            brut = None
        if abime:
            self._mettre_de_cote()
            brut = None
        if isinstance(brut, dict) and isinstance(brut.get("profils"), list):
            for profil in brut["profils"][:MAX_PROFILS]:
                if isinstance(profil, dict):
                    self._profils.append(self._profil_depuis_dict(profil))
            actif = brut.get("profil_actif")
            self._actif = actif if isinstance(actif, int) and not isinstance(actif, bool) and 0 <= actif < len(self._profils) else 0
            tri = brut.get("tri")
            if tri in ("az", "za", "recent", "ancien"):
                self.tri = tri
        if not self._profils:
            self._profils = [_profil_vide(nom) for nom in PROFILS_PAR_DEFAUT]
            self._actif = 0

    def _mettre_de_cote(self) -> None:
        """Un fichier présent mais illisible est conservé à part (« .illisible ») : le prochain enregistrement ne l'écrase pas."""
        cible = self._fichier.with_name(self._fichier.name + ".illisible")
        try:
            os.replace(self._fichier, cible)
            self.fichier_illisible = cible.name
        except OSError:
            pass

    def _profil_depuis_dict(self, donnees: dict) -> dict:
        """Reconstruit un profil depuis le fichier (nom unique, contacts nettoyés, identifiants uniques)."""
        nom = self._nom_valide(donnees.get("nom"), exclure=None) if isinstance(donnees.get("nom"), str) and donnees["nom"].strip() else self._nom_libre("Profil")
        contacts, vus = [], set()
        for element in donnees.get("contacts", [])[:MAX_CONTACTS] if isinstance(donnees.get("contacts"), list) else []:
            contact = Contact.depuis_dict(element)
            if contact.id in vus:
                contact.id = uuid.uuid4().hex
            vus.add(contact.id)
            contacts.append(contact)
        supprimes = [s for s in donnees.get("supprimes", []) if isinstance(s, str) and s.isdigit()] if isinstance(donnees.get("supprimes"), list) else []
        telephone = donnees.get("telephone", "")
        return {"nom": nom, "contacts": contacts, "supprimes": supprimes[:MAX_CONTACTS], "telephone": telephone if isinstance(telephone, str) and len(telephone) <= 40 else ""}

    def enregistrer(self) -> None:
        """Écrit le fichier de façon atomique, en lecture et écriture pour l'utilisateur seul."""
        donnees = {
            "version": 1, "profil_actif": self._actif, "tri": self.tri,
            "profils": [
                {"nom": p["nom"], "contacts": [c.vers_dict() for c in p["contacts"]], "supprimes": list(p["supprimes"]), "telephone": p["telephone"]}
                for p in self._profils
            ],
        }
        self._fichier.parent.mkdir(parents=True, exist_ok=True)
        descripteur, temporaire = tempfile.mkstemp(dir=self._fichier.parent, suffix=".tmp")
        try:
            with os.fdopen(descripteur, "w", encoding="utf-8") as sortie:
                json.dump(donnees, sortie, ensure_ascii=False)
            os.chmod(temporaire, 0o600)
            os.replace(temporaire, self._fichier)
        except OSError:
            try:
                os.unlink(temporaire)
            except OSError:
                pass
            raise

    def _sauver(self) -> None:
        """Enregistre après un changement (sauf si désactivé, pour les tests)."""
        if self._auto:
            self.enregistrer()

    # ---------- Profils ----------

    @property
    def noms_profils(self) -> list[str]:
        return [p["nom"] for p in self._profils]

    @property
    def indice_actif(self) -> int:
        return self._actif

    @property
    def nom_actif(self) -> str:
        return self._profils[self._actif]["nom"]

    def _nom_valide(self, nom, exclure: int | None) -> str:
        """Vérifie un nom de profil : non vide, court, unique (sans tenir compte de la casse)."""
        propre = " ".join(str(nom).split())[:LONGUEUR_NOM_PROFIL]
        if not propre:
            raise ErreurAnnuaire("Le nom du profil est vide.")
        for i, profil in enumerate(self._profils):
            if i != exclure and profil["nom"].casefold() == propre.casefold():
                raise ErreurAnnuaire(f"Un profil s'appelle déjà « {propre} ».")
        return propre

    def _nom_libre(self, base: str) -> str:
        """Premier nom « base », « base 2 », « base 3 »… qui n'existe pas encore."""
        existants = {p["nom"].casefold() for p in self._profils}
        candidat, numero = base, 1
        while candidat.casefold() in existants:
            numero += 1
            candidat = f"{base} {numero}"
        return candidat[:LONGUEUR_NOM_PROFIL]

    def charger_profil(self, indice: int) -> None:
        """Rend le profil actif."""
        if not 0 <= indice < len(self._profils):
            raise ErreurAnnuaire("Profil inconnu.")
        self._actif = indice
        self._sauver()

    def creer_profil(self, nom: str) -> int:
        """Crée un profil vide et renvoie sa position."""
        if len(self._profils) >= MAX_PROFILS:
            raise ErreurAnnuaire(f"Pas plus de {MAX_PROFILS} profils.")
        self._profils.append(_profil_vide(self._nom_valide(nom, exclure=None)))
        self._sauver()
        return len(self._profils) - 1

    def supprimer_profil(self, indice: int) -> None:
        """Supprime un profil (il en reste toujours au moins un)."""
        if len(self._profils) <= 1:
            raise ErreurAnnuaire("Il faut garder au moins un profil.")
        if not 0 <= indice < len(self._profils):
            raise ErreurAnnuaire("Profil inconnu.")
        actif_nom = self._profils[self._actif]["nom"]
        del self._profils[indice]
        # Le profil actif reste le même s'il existe encore, sinon le premier
        self._actif = next((i for i, p in enumerate(self._profils) if p["nom"] == actif_nom), 0)
        self._sauver()

    def dupliquer_profil(self, indice: int) -> int:
        """Copie un profil sous le nom « Nom (copie) » et renvoie la position de la copie."""
        if len(self._profils) >= MAX_PROFILS:
            raise ErreurAnnuaire(f"Pas plus de {MAX_PROFILS} profils.")
        source = self._profils[indice]
        nouveau = {
            "nom": self._nom_libre(f"{source['nom'][:LONGUEUR_NOM_PROFIL - 9]} (copie)"),
            "contacts": [c.copie() for c in source["contacts"]], "supprimes": list(source["supprimes"]), "telephone": source["telephone"],
        }
        self._profils.append(nouveau)
        self._sauver()
        return len(self._profils) - 1

    def copier_profil(self, source: int, cible: int) -> None:
        """Remplace le contenu du profil « cible » par celui du profil « source »."""
        if source == cible:
            raise ErreurAnnuaire("Choisis deux profils différents.")
        self._profils[cible]["contacts"] = [c.copie() for c in self._profils[source]["contacts"]]
        self._profils[cible]["supprimes"] = list(self._profils[source]["supprimes"])
        self._profils[cible]["telephone"] = self._profils[source]["telephone"]
        self._sauver()

    def renommer_profil(self, indice: int, nom: str) -> None:
        """Change le nom d'un profil."""
        self._profils[indice]["nom"] = self._nom_valide(nom, exclure=indice)
        self._sauver()

    def vider_profil(self, indice: int) -> None:
        """Vide un profil (contacts, suppressions en attente et lien avec le téléphone) en gardant son nom."""
        if not 0 <= indice < len(self._profils):
            raise ErreurAnnuaire("Profil inconnu.")
        self._profils[indice] = _profil_vide(self._profils[indice]["nom"])
        self._sauver()

    def deplacer_profil(self, indice: int, decalage: int) -> int:
        """Monte (-1) ou descend (+1) un profil dans la liste ; renvoie sa nouvelle position."""
        cible = indice + decalage
        if not (0 <= indice < len(self._profils) and 0 <= cible < len(self._profils)):
            return indice
        self._profils[indice], self._profils[cible] = self._profils[cible], self._profils[indice]
        # Le profil actif reste le même profil, même s'il a changé de place
        if self._actif == indice:
            self._actif = cible
        elif self._actif == cible:
            self._actif = indice
        self._sauver()
        return cible

    def texte_nombre_contacts(self, indice: int) -> str:
        """« (N contacts) » d'un profil."""
        nombre = self.nombre_contacts_profil(indice)
        return f"({nombre} contact{'s' if nombre > 1 else ''})"

    def libelle_profil(self, indice: int) -> str:
        """« Nom   (N contacts) », comme dans la fenêtre de gestion des profils et dans le menu."""
        return f"{self._profils[indice]['nom']}   {self.texte_nombre_contacts(indice)}"

    def etat(self) -> tuple:
        """Instantané léger des profils (pour annuler / refaire dans la fenêtre de gestion). Les contacts ne sont pas copiés :
        les opérations sur les profils remplacent des listes sans modifier les contacts eux-mêmes."""
        return ([{**p, "contacts": list(p["contacts"]), "supprimes": list(p["supprimes"])} for p in self._profils], self._actif)

    def restaurer(self, etat: tuple) -> None:
        """Remet les profils dans l'état d'un instantané pris avec etat()."""
        profils, actif = etat
        self._profils = [{**p, "contacts": list(p["contacts"]), "supprimes": list(p["supprimes"])} for p in profils]
        self._actif = actif

    def brouillon(self) -> "Annuaire":
        """Copie de travail des profils, qui n'écrit jamais dans le fichier (pour la fenêtre de gestion des profils)."""
        copie = Annuaire.__new__(Annuaire)
        copie._fichier, copie._auto, copie.tri, copie._actif = self._fichier, False, self.tri, self._actif
        copie._profils = [
            {"nom": p["nom"], "contacts": [c.copie() for c in p["contacts"]], "supprimes": list(p["supprimes"]), "telephone": p["telephone"]}
            for p in self._profils
        ]
        return copie

    def appliquer_brouillon(self, brouillon: "Annuaire") -> None:
        """Remplace les profils par ceux du brouillon (ordre, noms, contenus, profil actif) et enregistre."""
        self._profils, self._actif = brouillon._profils, brouillon._actif
        self._sauver()

    def profil_vide(self, indice: int) -> bool:
        """Vrai si le profil n'a aucun contact."""
        return not self._profils[indice]["contacts"]

    def nombre_contacts_profil(self, indice: int) -> int:
        return len(self._profils[indice]["contacts"])

    # ---------- Contacts du profil actif ----------

    @property
    def _profil(self) -> dict:
        return self._profils[self._actif]

    @property
    def contacts(self) -> list[Contact]:
        """Contacts du profil actif (la liste elle-même : ne pas la modifier hors de cette classe)."""
        return self._profil["contacts"]

    @property
    def supprimes(self) -> list[str]:
        """Identifiants téléphone des contacts supprimés dans Sarah et pas encore supprimés du téléphone."""
        return list(self._profil["supprimes"])

    @property
    def telephone(self) -> str:
        """Adresse Bluetooth du téléphone auquel le profil actif est lié (vide : aucun)."""
        return self._profil["telephone"]

    def lier_telephone(self, adresse: str) -> None:
        """Lie le profil actif à un téléphone (la première synchronisation s'en charge)."""
        self._profil["telephone"] = adresse
        self._sauver()

    def verifier_telephone(self, adresse_actuelle: str) -> None:
        """Refuse l'échange si le profil est lié à un autre téléphone que celui qui est branché."""
        lie = self._profil["telephone"]
        if lie and adresse_actuelle and lie.upper() != adresse_actuelle.upper():
            raise ErreurAnnuaire("Ce profil est lié à un autre téléphone : choisis ou crée un autre profil pour ce téléphone.")

    def trouver(self, identifiant: str) -> Contact | None:
        """Le contact portant cet identifiant, ou None."""
        return next((c for c in self.contacts if c.id == identifiant), None)

    def ajouter(self, contact: Contact) -> Contact:
        """Ajoute un contact (il reçoit l'heure de création si elle manque)."""
        contact.nettoyer()
        if len(self.contacts) >= MAX_CONTACTS:
            raise ErreurAnnuaire("Annuaire plein.")
        if any(c.id == contact.id for c in self.contacts):
            contact.id = uuid.uuid4().hex
        if not contact.cree:
            contact.cree = time.time()
        self.contacts.append(contact)
        self._sauver()
        return contact

    def modifier(self, contact: Contact) -> None:
        """Remplace le contact de même identifiant ; s'il est déjà dans le téléphone, il sera renvoyé à l'export."""
        contact.nettoyer()
        for i, ancien in enumerate(self.contacts):
            if ancien.id == contact.id:
                contact.tel_id = ancien.tel_id
                contact.cree = ancien.cree or contact.cree
                contact.tel_modifie = bool(ancien.tel_id)
                self.contacts[i] = contact
                self._sauver()
                return
        raise ErreurAnnuaire("Contact introuvable.")

    def supprimer(self, identifiant: str) -> None:
        """Supprime un contact ; s'il venait du téléphone, sa suppression pourra y être répercutée à l'export."""
        for i, contact in enumerate(self.contacts):
            if contact.id == identifiant:
                if contact.tel_id and contact.tel_id not in self._profil["supprimes"]:
                    self._profil["supprimes"].append(contact.tel_id)
                del self.contacts[i]
                self._sauver()
                return
        raise ErreurAnnuaire("Contact introuvable.")

    def doublons(self) -> list[tuple[Contact, Contact]]:
        """Contacts en double du profil actif : [(gardé, supprimé)] (rien n'est modifié)."""
        return doublons.planifier(self.contacts)

    def supprimer_doublons(self, plan: list[tuple[Contact, Contact]]) -> int:
        """Supprime les doublons d'un plan (un seul enregistrement). Renvoie le nombre de contacts supprimés.

        Le numéro par défaut du contact supprimé est repris par le contact gardé si celui-ci n'en a pas.
        Un contact supprimé qui venait du téléphone y sera supprimé à l'export des suppressions.
        """
        ids_supprimes = set()
        for garde, supprime in plan:
            # Reprend le numéro par défaut du doublon, s'il se retrouve chez le contact gardé
            if garde.defaut < 0 <= supprime.defaut < len(supprime.numeros):
                cle = doublons.cle_numero_stricte(supprime.numeros[supprime.defaut]["numero"])
                for position, numero in enumerate(garde.numeros):
                    if doublons.cle_numero_stricte(numero["numero"]) == cle:
                        garde.defaut = position
                        garde.tel_modifie = bool(garde.tel_id)
                        break
            ids_supprimes.add(supprime.id)
        for contact in [c for c in self.contacts if c.id in ids_supprimes]:
            if contact.tel_id and contact.tel_id not in self._profil["supprimes"]:
                self._profil["supprimes"].append(contact.tel_id)
        self._profil["contacts"] = [c for c in self.contacts if c.id not in ids_supprimes]
        self._sauver()
        return len(ids_supprimes)

    def a_envoyer(self) -> tuple[list[Contact], list[Contact], list[str]]:
        """Ce que l'export vers le téléphone aurait à faire : (contacts à ajouter, contacts à mettre à jour, suppressions)."""
        ajouts = [c for c in self.contacts if not c.tel_id]
        modifies = [c for c in self.contacts if c.tel_id and c.tel_modifie]
        return ajouts, modifies, self.supprimes

    def marquer_envoyes(self, nouveaux_ids: dict[str, str], mis_a_jour: list[str], supprimes: list[str]) -> None:
        """Note le résultat d'un export réussi : identifiants téléphone reçus, contacts à jour, suppressions faites."""
        for contact in self.contacts:
            if contact.id in nouveaux_ids:
                contact.tel_id = nouveaux_ids[contact.id]
                contact.tel_modifie = False
            elif contact.id in mis_a_jour:
                contact.tel_modifie = False
        if supprimes:
            self._profil["supprimes"] = [s for s in self._profil["supprimes"] if s not in supprimes]
        self._sauver()

    # ---------- Recherche ----------

    def chercher(self, texte: str) -> list[Contact]:
        """Contacts dont le nom, la société ou un numéro contient le texte."""
        return [c for c in self.contacts if c.correspond(texte)]

    def sections(self, texte: str = "", tri: str | None = None) -> list[tuple[str, list[Contact]]]:
        """Contacts (filtrés par la recherche) rangés en sections pour l'affichage."""
        return trier_en_sections(self.chercher(texte), tri or self.tri)

    def definir_tri(self, tri: str) -> None:
        if tri not in ("az", "za", "recent", "ancien"):
            raise ErreurAnnuaire("Tri inconnu.")
        self.tri = tri
        self._sauver()

    def trouver_par_numero(self, numero: str) -> Contact | None:
        """Contact (du profil actif) qui possède ce numéro ; None si inconnu ou si le numéro est vide."""
        if not cle_numero(numero):
            return None
        return next((c for c in self.contacts if c.a_ce_numero(numero)), None)

    # ---------- Fusions ----------

    def plan_rapprochement(self, lus: list[Contact]) -> tuple[list[tuple[str, str]], list[Contact], list[Contact]]:
        """Compare les contacts du téléphone à ceux de Sarah, sans rien modifier.

        Renvoie (liens, pour_sarah, pour_telephone) :
        - liens : [(identifiant Sarah, identifiant téléphone)] pour les contacts de Sarah pas encore liés mais identiques
          (même nom et mêmes numéros) à un contact du téléphone : ils sont reliés, pas dupliqués ;
        - pour_sarah : contacts du téléphone absents de Sarah (un contact supprimé dans Sarah ne revient pas) ;
        - pour_telephone : contacts de Sarah absents du téléphone (jamais envoyés).
        """
        connus = {c.tel_id for c in self.contacts if c.tel_id}
        retires = set(self._profil["supprimes"])
        libres: dict[tuple, list[Contact]] = {}
        for contact in self.contacts:
            if not contact.tel_id:
                libres.setdefault(contact.empreinte(), []).append(contact)
        liens: list[tuple[str, str]] = []
        pour_sarah: list[Contact] = []
        pris: set[str] = set()
        for lu in lus:
            lu.nettoyer()
            lu.definir_defaut_import()
            if lu.tel_id in connus or lu.tel_id in retires:
                continue
            cible = next((c for c in libres.get(lu.empreinte(), []) if c.id not in pris), None)
            if cible is not None:
                liens.append((cible.id, lu.tel_id))
                pris.add(cible.id)
            else:
                pour_sarah.append(lu)
        pour_telephone = [c for c in self.contacts if not c.tel_id and c.id not in pris]
        return liens, pour_sarah, pour_telephone

    def appliquer_rapprochement(self, liens: list[tuple[str, str]], pour_sarah: list[Contact]) -> int:
        """Relie les contacts identiques et ajoute à Sarah ceux du téléphone qui lui manquent ; renvoie le nombre d'ajouts."""
        for identifiant, tel_id in liens:
            contact = self.trouver(identifiant)
            if contact is not None:
                contact.tel_id = tel_id
        ajoutes = 0
        for lu in pour_sarah:
            if len(self.contacts) < MAX_CONTACTS:
                self.contacts.append(lu)
                ajoutes += 1
        self._sauver()
        return ajoutes

    def importer_du_telephone(self, lus: list[Contact]) -> tuple[int, int]:
        """Importe les contacts lus dans le téléphone ; renvoie (ajoutés, remplacés).

        Un contact déjà connu (même identifiant téléphone) est remplacé par la version du téléphone ;
        un contact de Sarah identique à un contact du téléphone est relié à lui ; les contacts créés seulement
        dans Sarah ne sont jamais touchés.
        """
        par_tel = {c.tel_id: i for i, c in enumerate(self.contacts) if c.tel_id}
        remplaces = 0
        restants = []
        for lu in lus:
            lu.nettoyer()
            if lu.tel_id in par_tel:
                ancien = self.contacts[par_tel[lu.tel_id]]
                # Le numéro par défaut déjà choisi dans Sarah est conservé s'il existe encore dans la version du téléphone
                if 0 <= ancien.defaut < len(ancien.numeros):
                    cle = doublons.cle_numero_stricte(ancien.numeros[ancien.defaut]["numero"])
                    lu.defaut = next((i for i, n in enumerate(lu.numeros) if doublons.cle_numero_stricte(n["numero"]) == cle), -1)
                lu.definir_defaut_import()
                lu.id, lu.cree, lu.tel_modifie = ancien.id, ancien.cree or lu.cree, False
                self.contacts[par_tel[lu.tel_id]] = lu
                remplaces += 1
            else:
                restants.append(lu)
        liens, pour_sarah, _ = self.plan_rapprochement(restants)
        ajoutes = self.appliquer_rapprochement(liens, pour_sarah)
        return ajoutes, remplaces + len(liens)

    def importer_fichier(self, lus: list[Contact]) -> tuple[int, int]:
        """Ajoute les contacts d'un fichier, sauf les doublons exacts (même identité et mêmes numéros) ; renvoie (ajoutés, ignorés)."""
        ajoutes = ignores = 0
        maintenant = time.time()
        for lu in lus:
            lu.nettoyer()
            lu.definir_defaut_import()
            if any(lu.meme_contenu(c) for c in self.contacts) or len(self.contacts) >= MAX_CONTACTS:
                ignores += 1
                continue
            # Un contact venu d'un fichier est neuf : ni identifiant téléphone, ni identifiant déjà pris
            lu.tel_id, lu.tel_modifie = "", False
            lu.id = uuid.uuid4().hex
            lu.cree = maintenant + ajoutes * 1e-3
            self.contacts.append(lu)
            ajoutes += 1
        self._sauver()
        return ajoutes, ignores
