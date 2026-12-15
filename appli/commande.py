"""Lancement de programmes externes (adb, avahi-browse, bluetoothctl), sans shell et avec un délai maximal."""

import subprocess


class OutilAbsent(Exception):
    """Un programme nécessaire (adb, avahi-browse ou bluetoothctl) n'est pas installé."""


def lancer(commande: list[str], delai: int) -> tuple[int, str]:
    """Lance une commande sans shell et renvoie (code de sortie, sortie standard + erreurs)."""
    try:
        # Exécute la commande avec un délai maximal et sans aucune saisie
        fini = subprocess.run(commande, capture_output=True, text=True, timeout=delai, stdin=subprocess.DEVNULL)
    except FileNotFoundError as erreur:
        # Programme absent
        raise OutilAbsent(commande[0]) from erreur
    # Réunit la sortie normale et les messages d'erreur
    return fini.returncode, (fini.stdout or "") + (fini.stderr or "")
