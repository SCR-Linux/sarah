"""Lecture et écriture de fichiers vCard 3.0 (.vcf) : sans Qt, donc testable seule."""

from pathlib import Path

from .contact import MAX_EMAILS, MAX_NUMEROS, Contact

# Limites de lecture : un fichier venant de l'extérieur ne doit pas pouvoir saturer l'ordinateur
TAILLE_MAX = 5 * 1024 * 1024
CONTACTS_MAX = 5000

# Correspondance entre les types vCard et les types de Sarah
_TYPES_VCARD = {"mobile": "CELL", "domicile": "HOME", "travail": "WORK", "autre": "OTHER"}


class ErreurVcf(Exception):
    """Fichier .vcf illisible ou trop gros ; le message est lisible par l'utilisateur."""


def _echapper(texte: str) -> str:
    """Échappe un texte pour une valeur vCard (\\, ;, , et sauts de ligne)."""
    return texte.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n")


def _decouper(texte: str, separateur: str) -> list[str]:
    """Coupe un texte sur un séparateur non échappé, puis retire les échappements de chaque morceau."""
    morceaux, courant, i = [], [], 0
    while i < len(texte):
        c = texte[i]
        if c == "\\" and i + 1 < len(texte):
            suivant = texte[i + 1]
            courant.append("\n" if suivant in "nN" else suivant)
            i += 2
            continue
        if c == separateur:
            morceaux.append("".join(courant))
            courant = []
        else:
            courant.append(c)
        i += 1
    morceaux.append("".join(courant))
    return morceaux


def _replier(ligne: str) -> str:
    """Replie une ligne de plus de 75 octets (suite des lignes : un espace en tête), sans couper un caractère."""
    octets = ligne.encode("utf-8")
    if len(octets) <= 75:
        return ligne
    lignes, courant, taille = [], "", 0
    for caractere in ligne:
        n = len(caractere.encode("utf-8"))
        limite = 75 if not lignes else 74
        if taille + n > limite:
            lignes.append(courant)
            courant, taille = "", 0
        courant += caractere
        taille += n
    lignes.append(courant)
    return "\r\n ".join(lignes)


def exporter(contacts: list[Contact]) -> str:
    """Texte d'un fichier vCard 3.0 contenant ces contacts."""
    lignes: list[str] = []
    for c in contacts:
        lignes += ["BEGIN:VCARD", "VERSION:3.0"]
        lignes.append(f"N:{_echapper(c.nom)};{_echapper(c.prenom)};;;")
        # FN est obligatoire en vCard 3.0
        lignes.append(f"FN:{_echapper(c.nom_affiche)}")
        if c.societe:
            lignes.append(f"ORG:{_echapper(c.societe)}")
        for i, n in enumerate(c.numeros):
            types = _TYPES_VCARD.get(n["type"], "OTHER") + (",PREF" if i == c.defaut else "")
            lignes.append(f"TEL;TYPE={types}:{n['numero']}")
        for adresse in c.emails:
            lignes.append(f"EMAIL;TYPE=INTERNET:{_echapper(adresse)}")
        if c.note:
            lignes.append(f"NOTE:{_echapper(c.note)}")
        lignes.append("END:VCARD")
    return "\r\n".join(_replier(ligne) for ligne in lignes) + ("\r\n" if lignes else "")


def _lignes_depliees(texte: str) -> list[str]:
    """Recolle les lignes repliées (celles qui commencent par un espace ou une tabulation)."""
    resultat: list[str] = []
    for ligne in texte.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if ligne[:1] in (" ", "\t") and resultat:
            resultat[-1] += ligne[1:]
        else:
            resultat.append(ligne)
    return resultat


def _type_numero(parametres: list[str]) -> tuple[str, bool]:
    """(type Sarah, préféré ?) d'après les paramètres d'une ligne TEL."""
    valeurs = set()
    for parametre in parametres:
        valeur = parametre.split("=", 1)[1] if "=" in parametre else parametre
        valeurs.update(v.strip().upper() for v in valeur.split(","))
    prefere = "PREF" in valeurs
    if valeurs & {"CELL", "MOBILE"}:
        return "mobile", prefere
    if "HOME" in valeurs:
        return "domicile", prefere
    if "WORK" in valeurs:
        return "travail", prefere
    return "autre", prefere


def importer_texte(texte: str) -> list[Contact]:
    """Lit des contacts dans un texte vCard (2.1, 3.0 ou 4.0 simple). Les lignes incomprises sont ignorées."""
    contacts: list[Contact] = []
    courant: Contact | None = None
    prefere: int | None = None
    complet = ""
    for ligne in _lignes_depliees(texte):
        if ":" not in ligne:
            continue
        nom_complet, valeur = ligne.split(":", 1)
        morceaux = nom_complet.split(";")
        # Retire un éventuel préfixe de groupe (« item1.TEL »)
        propriete = morceaux[0].split(".")[-1].strip().upper()
        parametres = morceaux[1:]
        if propriete == "BEGIN" and valeur.strip().upper() == "VCARD":
            courant, prefere, complet = Contact(), None, ""
            continue
        if propriete == "END" and valeur.strip().upper() == "VCARD":
            if courant is not None:
                # Sans N, on utilise FN comme prénom
                if not (courant.prenom or courant.nom) and complet and not courant.societe:
                    courant.prenom = complet
                if prefere is not None:
                    courant.defaut = prefere
                courant.nettoyer()
                contacts.append(courant)
                if len(contacts) >= CONTACTS_MAX:
                    break
            courant = None
            continue
        if courant is None:
            continue
        if propriete == "N":
            champs = _decouper(valeur, ";")
            courant.nom = champs[0] if champs else ""
            courant.prenom = champs[1] if len(champs) > 1 else ""
        elif propriete == "FN":
            complet = _decouper(valeur, "\0")[0]
        elif propriete == "ORG":
            courant.societe = " ".join(p for p in _decouper(valeur, ";") if p)
        elif propriete == "TEL" and len(courant.numeros) < MAX_NUMEROS:
            type_numero, est_prefere = _type_numero(parametres)
            courant.numeros.append({"type": type_numero, "numero": valeur.strip()})
            if est_prefere and prefere is None:
                prefere = len(courant.numeros) - 1
        elif propriete == "EMAIL" and len(courant.emails) < MAX_EMAILS:
            courant.emails.append(_decouper(valeur, "\0")[0])
        elif propriete == "NOTE":
            courant.note = _decouper(valeur, "\0")[0]
    return contacts


def lire_fichier(chemin: Path) -> list[Contact]:
    """Lit un fichier .vcf ; lève ErreurVcf s'il est illisible, trop gros ou ne contient aucun contact."""
    try:
        if Path(chemin).stat().st_size > TAILLE_MAX:
            raise ErreurVcf("Fichier trop gros (5 Mo au maximum).")
        brut = Path(chemin).read_bytes()
    except OSError as erreur:
        raise ErreurVcf(f"Lecture impossible : {erreur.strerror or erreur}") from erreur
    texte = brut.decode("utf-8", errors="replace").lstrip("\ufeff")
    contacts = importer_texte(texte)
    if not contacts:
        raise ErreurVcf("Aucun contact trouvé dans ce fichier.")
    return contacts


def ecrire_fichier(chemin: Path, contacts: list[Contact]) -> None:
    """Écrit un fichier .vcf (lisible par l'utilisateur seul : il contient des données personnelles)."""
    import os
    texte = exporter(contacts)
    descripteur = os.open(chemin, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descripteur, "w", encoding="utf-8", newline="") as sortie:
        sortie.write(texte)
