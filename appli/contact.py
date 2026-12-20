"""Un contact de l'annuaire : champs, validation, nom affiché, clé de comparaison des numéros, tri (sans Qt)."""

import unicodedata
import uuid
from dataclasses import dataclass, field

from .numero import LONGUEUR_MAX, filtrer, formater

# Types de numéro proposés (le premier sert par défaut)
TYPES_NUMERO = ("mobile", "domicile", "travail", "autre")

# Limites des champs (un contact vient aussi d'un fichier ou d'un téléphone : on ne leur fait pas confiance)
LONGUEUR_TEXTE = 100
LONGUEUR_NOTE = 1000
MAX_NUMEROS = 10
MAX_EMAILS = 10

# Nombre de chiffres comparés pour reconnaître un numéro (« 06 12… » et « +33 6 12… » ont les mêmes 9 derniers)
CHIFFRES_COMPARES = 9

# Noms des sections de la liste
SECTION_SANS_NOM = "Sans nom"
SECTION_CHIFFRES = "#"
SECTION_AUTRES = "Autres"


def _texte(valeur, maximum: int = LONGUEUR_TEXTE) -> str:
    """Nettoie un texte venant de l'extérieur : chaîne, sans caractère de contrôle (sauf saut de ligne), tronquée."""
    if not isinstance(valeur, str):
        return ""
    propre = "".join(c for c in valeur if c in "\n" or (c.isprintable()))
    return propre.strip()[:maximum]


def _texte_une_ligne(valeur, maximum: int = LONGUEUR_TEXTE) -> str:
    """Comme _texte, mais les sauts de ligne deviennent des espaces (noms, e-mails)."""
    return " ".join(_texte(valeur, maximum * 2).split())[:maximum]


def cle_numero(numero: str) -> str:
    """Clé de comparaison d'un numéro : ses chiffres seuls, et leurs 9 derniers s'il y en a au moins 9.

    Ainsi « 06 12 34 56 78 » et « +33 6 12 34 56 78 » ont la même clé. Un numéro court (« 3615 ») est comparé en entier.
    Une clé vide (rien de comparable) ne correspond à rien.
    """
    chiffres = "".join(c for c in numero if c in "0123456789")
    return chiffres[-CHIFFRES_COMPARES:] if len(chiffres) >= CHIFFRES_COMPARES else chiffres


def numeros_identiques(a: str, b: str) -> bool:
    """Vrai si les deux numéros désignent le même correspondant (voir cle_numero)."""
    cle = cle_numero(a)
    return bool(cle) and cle == cle_numero(b)


def sans_accents(texte: str) -> str:
    """Texte en minuscules sans accents (pour trier et chercher : « Éric » devient « eric »)."""
    decompose = unicodedata.normalize("NFKD", texte)
    return "".join(c for c in decompose if not unicodedata.combining(c)).casefold()


@dataclass
class Contact:
    """Un contact : identité, numéros, e-mails, note, numéro par défaut."""

    # Identifiant propre à Sarah (unique dans un profil)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    # Identifiant du contact dans le téléphone (vide tant qu'il n'y est pas)
    tel_id: str = ""
    prenom: str = ""
    nom: str = ""
    societe: str = ""
    # Liste de {"type": "mobile", "numero": "0612345678"}
    numeros: list = field(default_factory=list)
    # Liste d'adresses e-mail
    emails: list = field(default_factory=list)
    note: str = ""
    # Position (dans « numeros ») du numéro appelé directement ; -1 = aucun, on demande à chaque appel
    defaut: int = -1
    # Ordre de création : identifiant interne du téléphone pour un contact venu de lui, sinon l'heure de création
    cree: float = 0.0
    # Vrai si le contact (déjà dans le téléphone) a été modifié dans Sarah depuis le dernier envoi
    tel_modifie: bool = False

    # ---------- Validation ----------

    def definir_defaut_import(self) -> None:
        """Numéro par défaut d'un contact importé, s'il n'en a pas déjà un (choisi dans le fichier) :
        le premier numéro « mobile » ; sinon le premier numéro de la liste (y compris s'il est seul)."""
        if self.defaut >= 0 or not self.numeros:
            return
        self.defaut = next((i for i, n in enumerate(self.numeros) if n["type"] == "mobile"), 0)

    def nettoyer(self) -> "Contact":
        """Remet tous les champs dans des formes et des limites sûres ; renvoie le contact lui-même."""
        self.id = _texte_une_ligne(self.id, 64) or uuid.uuid4().hex
        tel_id = _texte_une_ligne(self.tel_id, 20)
        self.tel_id = tel_id if tel_id.isdigit() else ""
        self.prenom = _texte_une_ligne(self.prenom)
        self.nom = _texte_une_ligne(self.nom)
        self.societe = _texte_une_ligne(self.societe)
        self.note = _texte(self.note, LONGUEUR_NOTE)
        numeros = []
        for element in self.numeros if isinstance(self.numeros, list) else []:
            if not isinstance(element, dict):
                continue
            numero = filtrer(str(element.get("numero", "")))
            if not numero:
                continue
            type_numero = element.get("type")
            numeros.append({"type": type_numero if type_numero in TYPES_NUMERO else "autre", "numero": numero})
        # Numéros conservés dans l'ordre ; le « défaut » suit son numéro si certains sont retirés
        if isinstance(self.defaut, int) and not isinstance(self.defaut, bool) and 0 <= self.defaut < len(self.numeros) and self.numeros:
            brut = self.numeros[self.defaut]
            visee = filtrer(str(brut.get("numero", ""))) if isinstance(brut, dict) else ""
        else:
            visee = ""
        self.numeros = numeros[:MAX_NUMEROS]
        self.defaut = next((i for i, n in enumerate(self.numeros) if visee and n["numero"] == visee), -1)
        emails = []
        for adresse in self.emails if isinstance(self.emails, list) else []:
            propre = _texte_une_ligne(adresse)
            if propre and propre not in emails:
                emails.append(propre)
        self.emails = emails[:MAX_EMAILS]
        try:
            self.cree = float(self.cree)
        except (TypeError, ValueError):
            self.cree = 0.0
        if self.cree != self.cree or self.cree in (float("inf"), float("-inf")):
            self.cree = 0.0
        self.tel_modifie = bool(self.tel_modifie)
        return self

    def copie(self) -> "Contact":
        """Copie indépendante du contact."""
        return Contact.depuis_dict(self.vers_dict())

    # ---------- Sauvegarde ----------

    def vers_dict(self) -> dict:
        """Forme enregistrée dans le fichier de l'annuaire."""
        return {
            "id": self.id, "tel_id": self.tel_id, "prenom": self.prenom, "nom": self.nom, "societe": self.societe,
            "numeros": [dict(n) for n in self.numeros], "emails": list(self.emails), "note": self.note,
            "defaut": self.defaut, "cree": self.cree, "tel_modifie": self.tel_modifie,
        }

    @staticmethod
    def depuis_dict(donnees) -> "Contact":
        """Reconstruit un contact depuis un dictionnaire (toute valeur invalide est corrigée ou ignorée)."""
        if not isinstance(donnees, dict):
            donnees = {}
        return Contact(
            id=donnees.get("id", ""), tel_id=donnees.get("tel_id", ""), prenom=donnees.get("prenom", ""),
            nom=donnees.get("nom", ""), societe=donnees.get("societe", ""), numeros=donnees.get("numeros", []),
            emails=donnees.get("emails", []), note=donnees.get("note", ""), defaut=donnees.get("defaut", -1),
            cree=donnees.get("cree", 0.0), tel_modifie=donnees.get("tel_modifie", False),
        ).nettoyer()

    # ---------- Affichage ----------

    @property
    def sans_nom(self) -> bool:
        """Vrai s'il n'y a ni prénom, ni nom, ni société."""
        return not (self.prenom or self.nom or self.societe)

    @property
    def nom_affiche(self) -> str:
        """Nom montré partout : « Prénom Nom », sinon la société, sinon le premier numéro (mis en forme), sinon vide."""
        identite = " ".join(partie for partie in (self.prenom, self.nom) if partie)
        if identite:
            return identite
        if self.societe:
            return self.societe
        if self.numeros:
            return formater(self.numeros[0]["numero"])
        return ""

    def numeros_affiches(self) -> list[tuple[str, str]]:
        """Liste (type, numéro mis en forme) pour l'affichage."""
        return [(n["type"], formater(n["numero"])) for n in self.numeros]

    def a_ce_numero(self, numero: str) -> bool:
        """Vrai si un des numéros du contact correspond à celui-ci."""
        return any(numeros_identiques(n["numero"], numero) for n in self.numeros)

    def correspond(self, recherche: str) -> bool:
        """Vrai si la recherche (sans accents ni casse) se trouve dans le nom, la société ou un numéro."""
        texte = sans_accents(recherche).strip()
        if not texte:
            return True
        identite = sans_accents(" ".join((self.prenom, self.nom, self.societe)))
        if texte in identite or texte in sans_accents(f"{self.nom} {self.prenom}"):
            return True
        chiffres = "".join(c for c in texte if c in "0123456789")
        if chiffres:
            return any(chiffres in "".join(c for c in n["numero"] if c in "0123456789") for n in self.numeros)
        return False

    def empreinte(self) -> tuple:
        """Identité et numéros réduits à l'essentiel (sans accents, sans casse, numéros par clé) : deux contacts identiques ont la même."""
        return (sans_accents(self.prenom), sans_accents(self.nom), sans_accents(self.societe), tuple(sorted(cle_numero(n["numero"]) for n in self.numeros)))

    def meme_contenu(self, autre: "Contact") -> bool:
        """Vrai si les deux contacts ont même identité et mêmes numéros (pour éviter les doublons à l'import)."""
        return self.empreinte() == autre.empreinte()

    # ---------- Tri ----------

    @property
    def section(self) -> str:
        """Section de la liste : « Sans nom », « # » (commence par un chiffre), une lettre A-Z ou « Autres »."""
        if self.sans_nom:
            return SECTION_SANS_NOM
        premier = sans_accents(self.nom_affiche)[:1]
        if premier.isdigit():
            return SECTION_CHIFFRES
        if "a" <= premier <= "z":
            return premier.upper()
        return SECTION_AUTRES

    @property
    def cle_alphabetique(self) -> tuple:
        """Clé de tri alphabétique (sans accents, sans casse) ; l'ordre de création départage."""
        return (sans_accents(self.nom_affiche), self.cree, self.id)


# Ordres de tri proposés
TRI_AZ = "az"
TRI_ZA = "za"
TRI_RECENT = "recent"
TRI_ANCIEN = "ancien"
TRIS = (TRI_AZ, TRI_ZA, TRI_RECENT, TRI_ANCIEN)


def _ordre_sections(tri: str) -> list[str]:
    """Ordre des sections nommées : « # » d'abord, les lettres, puis « Autres » (inversé pour Z→A)."""
    ordre = [SECTION_CHIFFRES] + [chr(c) for c in range(ord("A"), ord("Z") + 1)] + [SECTION_AUTRES]
    return ordre[::-1] if tri == TRI_ZA else ordre


def trier_en_sections(contacts: list[Contact], tri: str = TRI_AZ) -> list[tuple[str, list[Contact]]]:
    """Range les contacts en sections [(titre, [contacts])].

    - « Sans nom » est toujours tout en haut, du plus ancien au plus récent, quel que soit le tri ;
    - A→Z / Z→A : sections « # », A…Z, « Autres » (inversées pour Z→A), seulement celles qui ne sont pas vides ;
    - plus récent / plus ancien : une seule section de titre vide (pas de lettres).
    """
    if tri not in TRIS:
        tri = TRI_AZ
    sections: list[tuple[str, list[Contact]]] = []
    sans_nom = sorted((c for c in contacts if c.sans_nom), key=lambda c: (c.cree, c.id))
    if sans_nom:
        sections.append((SECTION_SANS_NOM, sans_nom))
    nommes = [c for c in contacts if not c.sans_nom]
    if tri in (TRI_RECENT, TRI_ANCIEN):
        if nommes:
            sections.append(("", sorted(nommes, key=lambda c: (c.cree, c.id), reverse=(tri == TRI_RECENT))))
        return sections
    par_section: dict[str, list[Contact]] = {}
    for contact in nommes:
        par_section.setdefault(contact.section, []).append(contact)
    for titre in _ordre_sections(tri):
        if titre in par_section:
            sections.append((titre, sorted(par_section[titre], key=lambda c: c.cle_alphabetique, reverse=(tri == TRI_ZA))))
    return sections


# Rappel : les numéros sont limités à LONGUEUR_MAX caractères par numero.filtrer
__all__ = ["Contact", "LONGUEUR_MAX", "cle_numero", "numeros_identiques", "sans_accents", "trier_en_sections"]
