"""Réglages de Sarah, enregistrés dans ~/.config/sarah/config.json (sans Qt)."""

import json
import os
import tempfile
from pathlib import Path

from .bluetooth import mac_valide, nettoyer_liste
from .ip import normaliser

# Dossier des réglages (respecte XDG_CONFIG_HOME s'il est défini)
DOSSIER_CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sarah"

# Fichier des réglages
FICHIER_CONFIG = DOSSIER_CONFIG / "config.json"

# Adresse IP du téléphone avant tout réglage (à changer dans la page Paramètres)
IP_PAR_DEFAUT = "192.168.1.31"

# Réglages et leurs valeurs par défaut (le type de la valeur par défaut fixe le type accepté)
VALEURS_PAR_DEFAUT = {
    "demarrage_session": True,
    "demarrage_arriere_plan": True,
    "toujours_arriere_plan": True,
    "ip_telephone": IP_PAR_DEFAUT,
    # Adresse Bluetooth du téléphone (vide = pas encore choisi)
    "bt_telephone": "",
    # Adresse Bluetooth du téléphone par défaut (vide = aucun)
    "bt_defaut": "",
    # Liste propre à Sarah : [[adresse, nom], ...], tenue d'accord avec les appairages de l'ordinateur
    "bt_liste": [],
    # Jeu d'icônes : « sombre » (icônes pour un fond sombre) ou « clair »
    "theme_icones": "sombre",
    # Copier un numéro avec ses espaces d'affichage (« 01 23 45 67 89 ») ou sans (« 0123456789 »)
    "copie_avec_espaces": True,
    # Interface condensée : une seule page « Appel + Annuaire » (redémarrage nécessaire)
    "interface_condensee": False,
    # Proposer d'enregistrer un numéro inconnu à la fin d'un appel reçu
    "proposer_enregistrer": True,
    # Garder affiché le dernier numéro après un appel
    "garder_dernier_numero": False,
    # Disposition des touches 1 à 9 du pavé : « ordinateur » (789 / 456 / 123) ou « telephone » (123 / 456 / 789)
    "disposition_clavier": "ordinateur",
    # Place des lettres-repères de l'annuaire : « gauche » (à gauche de la liste) ou « droite » (juste à gauche de l'ascenseur)
    "disposition_lettres": "gauche",
}

# Valeurs permises pour le thème des icônes
THEMES_ICONES = ("sombre", "clair")

# Valeurs permises pour la disposition du pavé
DISPOSITIONS_CLAVIER = ("ordinateur", "telephone")
DISPOSITIONS_LETTRES = ("gauche", "droite")

# Réglages contenant une adresse Bluetooth
CLES_BLUETOOTH = ("bt_telephone", "bt_defaut")


class Config:
    """Lit et écrit les réglages ; une valeur absente ou invalide retombe sur sa valeur par défaut."""

    def __init__(self, fichier: Path = FICHIER_CONFIG) -> None:
        # Fichier utilisé (modifiable pour les tests)
        self._fichier = Path(fichier)
        # Part des valeurs par défaut
        self._valeurs = dict(VALEURS_PAR_DEFAUT)
        # Lit le fichier s'il existe
        self._charger()

    def _charger(self) -> None:
        """Lit le fichier et ne garde que les valeurs valides."""
        try:
            # Lit et décode le JSON
            brut = json.loads(self._fichier.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            # Fichier absent ou illisible : garde les valeurs par défaut
            return
        # Un fichier qui n'est pas un dictionnaire est ignoré
        if not isinstance(brut, dict):
            return
        for cle, defaut in VALEURS_PAR_DEFAUT.items():
            valeur = brut.get(cle)
            # Ne garde que les valeurs du bon type
            if isinstance(valeur, type(defaut)):
                self._valeurs[cle] = valeur
        # Une adresse IP invalide retombe sur la valeur par défaut, sinon elle est normalisée
        self._valeurs["ip_telephone"] = normaliser(self._valeurs["ip_telephone"]) or IP_PAR_DEFAUT
        # Une adresse Bluetooth invalide est oubliée
        for cle in CLES_BLUETOOTH:
            self._valeurs[cle] = mac_valide(self._valeurs[cle]) or ""
        # La liste de Sarah est nettoyée (paires valides, sans doublon)
        self._valeurs["bt_liste"] = nettoyer_liste(self._valeurs["bt_liste"])
        # Un thème inconnu retombe sur « sombre »
        if self._valeurs["theme_icones"] not in THEMES_ICONES:
            self._valeurs["theme_icones"] = "sombre"
        # Une disposition inconnue retombe sur « ordinateur »
        if self._valeurs["disposition_clavier"] not in DISPOSITIONS_CLAVIER:
            self._valeurs["disposition_clavier"] = "ordinateur"
        if self._valeurs["disposition_lettres"] not in DISPOSITIONS_LETTRES:
            self._valeurs["disposition_lettres"] = "gauche"

    def get(self, cle: str):
        """Renvoie la valeur d'un réglage."""
        valeur = self._valeurs[cle]
        # Une liste est rendue en copie pour qu'on ne puisse pas modifier les réglages sans passer par set()
        return [list(element) for element in valeur] if isinstance(valeur, list) else valeur

    def set(self, cle: str, valeur) -> None:
        """Change un réglage et l'enregistre aussitôt."""
        # Refuse une clé inconnue ou une valeur du mauvais type
        if cle not in VALEURS_PAR_DEFAUT or not isinstance(valeur, type(VALEURS_PAR_DEFAUT[cle])):
            raise ValueError(f"Réglage invalide : {cle}")
        # Refuse une adresse IP invalide
        if cle == "ip_telephone":
            valeur = normaliser(valeur)
            if valeur is None:
                raise ValueError("Adresse IP invalide")
        # Refuse une adresse Bluetooth invalide (vide acceptée : « pas de choix »)
        if cle in CLES_BLUETOOTH and valeur != "":
            valeur = mac_valide(valeur)
            if valeur is None:
                raise ValueError("Adresse Bluetooth invalide")
        # Refuse un thème inconnu
        if cle == "theme_icones" and valeur not in THEMES_ICONES:
            raise ValueError("Thème invalide")
        if cle == "disposition_clavier" and valeur not in DISPOSITIONS_CLAVIER:
            raise ValueError("Disposition invalide")
        if cle == "disposition_lettres" and valeur not in DISPOSITIONS_LETTRES:
            raise ValueError("Disposition invalide")
        # La liste de Sarah est nettoyée avant d'être gardée
        if cle == "bt_liste":
            valeur = nettoyer_liste(valeur)
        # Applique et enregistre
        self._valeurs[cle] = valeur
        self.enregistrer()

    def enregistrer(self) -> None:
        """Écrit le fichier de façon atomique (jamais de fichier à moitié écrit)."""
        # Crée le dossier si besoin
        self._fichier.parent.mkdir(parents=True, exist_ok=True)
        # Écrit d'abord dans un fichier temporaire du même dossier
        descripteur, chemin_temporaire = tempfile.mkstemp(dir=self._fichier.parent, suffix=".tmp")
        try:
            with os.fdopen(descripteur, "w", encoding="utf-8") as sortie:
                json.dump(self._valeurs, sortie, indent=2, ensure_ascii=False)
            # Remplace l'ancien fichier d'un seul coup
            os.replace(chemin_temporaire, self._fichier)
        except OSError:
            # Supprime le fichier temporaire en cas d'échec, puis remonte l'erreur
            try:
                os.unlink(chemin_temporaire)
            except OSError:
                pass
            raise
