"""Réglage du type de fenêtre sous X11 (sans Qt), pour qu'une fenêtre passe devant un jeu en plein écran.

Le gestionnaire de fenêtres de KDE (KWin) range les fenêtres « toujours au premier plan » SOUS une fenêtre en plein
écran, comme le veut la norme. Seules les fenêtres d'un type spécial (affichage à l'écran, comme l'indicateur de
volume de KDE) sont affichées au-dessus : c'est ce type que l'on demande ici.
"""

import ctypes
import ctypes.util

# Noms des atomes X11 utilisés
ATOME_TYPE = b"_NET_WM_WINDOW_TYPE"
# Types demandés, du préféré au moins préféré : si KWin ne connaît pas le premier, il prend le suivant
TYPES_DEMANDES = (b"_KDE_NET_WM_WINDOW_TYPE_ON_SCREEN_DISPLAY", b"_NET_WM_WINDOW_TYPE_NOTIFICATION", b"_NET_WM_WINDOW_TYPE_NORMAL")

# Constantes X11
_XA_ATOM = 4
_PROP_MODE_REPLACE = 0


def definir_type_affichage(identifiant_fenetre: int) -> bool:
    """Demande le type « affichage à l'écran » pour cette fenêtre. Renvoie False si X11 n'est pas utilisable."""
    try:
        nom = ctypes.util.find_library("X11")
        if not nom:
            return False
        x11 = ctypes.CDLL(nom)
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x11.XInternAtom.restype = ctypes.c_ulong
        x11.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        x11.XChangeProperty.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong,
            ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_int,
        ]
        x11.XFlush.argtypes = [ctypes.c_void_p]
        x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
        # Connexion séparée à l'écran X : elle ne gêne pas celle de Qt
        ecran = x11.XOpenDisplay(None)
        if not ecran:
            return False
        try:
            propriete = x11.XInternAtom(ecran, ATOME_TYPE, 0)
            atomes = (ctypes.c_ulong * len(TYPES_DEMANDES))(*[x11.XInternAtom(ecran, t, 0) for t in TYPES_DEMANDES])
            x11.XChangeProperty(ecran, identifiant_fenetre, propriete, _XA_ATOM, 32, _PROP_MODE_REPLACE, ctypes.byref(atomes), len(atomes))
            x11.XFlush(ecran)
        finally:
            x11.XCloseDisplay(ecran)
        return True
    except (OSError, AttributeError, ctypes.ArgumentError):
        return False
