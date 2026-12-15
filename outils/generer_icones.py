#!/usr/bin/env python3
"""Génère les icônes de Sarah (PNG 512x512) à partir de dessins vectoriels originaux.

Le combiné vient du tracé « call » des Material Icons (Apache 2.0, voir
THIRD_PARTY_NOTICES.md). Tout le reste (cercle, ondes, « ?! ») est dessiné ici.
Usage : python3 outils/generer_icones.py [dossier_de_sortie]   (nécessite rsvg-convert)
"""
import subprocess
import sys
from pathlib import Path

# Tracé du combiné (grille 24x24) : Material Icons « call », Apache 2.0
COMBINE = (
    "M6.62 10.79c1.44 2.83 3.76 5.14 6.59 6.59l2.2-2.2c.27-.27.67-.36 1.02-.24 1.12.37 2.33.57 3.57.57.55 0 1 .45 1 1V20"
    "c0 .55-.45 1-1 1-9.39 0-17-7.61-17-17 0-.55.45-1 1-1h3.5c.55 0 1 .45 1 1 0 1.25.2 2.45.57 3.57.11.35.03.74-.25 1.02l-2.2 2.2z"
)

# Couleurs de fond des quatre états
FONDS = {"passif": "#0046c5", "avertissement": "#ffa300", "pb": "#9f0000", "appel": "#4caf50"}
GRIS = "#e2e2e2"   # couleur du combiné sur fond coloré
NOIR = "#000000"   # contour des variantes « claires »


def _combine(cx, cy, echelle, remplissage, clair):
    """Combiné centré en (cx, cy) aux angles arrondis ; contour noir en thème clair."""
    transf = f'transform="translate({cx - 12 * echelle:.1f} {cy - 12 * echelle:.1f}) scale({echelle})"'
    rond = 'stroke-linejoin="round" stroke-linecap="round"'
    epais = 10 / echelle   # épaisseur du trait d'arrondi (en unités de la grille 24)
    sortie = ""
    if clair:
        # Contour noir : trait noir plus épais dessiné sous le combiné
        sortie += f'<path {transf} d="{COMBINE}" fill="{NOIR}" stroke="{NOIR}" stroke-width="{epais + 14 / echelle:.3f}" {rond}/>'
    sortie += f'<path {transf} d="{COMBINE}" fill="{remplissage}" stroke="{remplissage}" stroke-width="{epais:.3f}" {rond}/>'
    return sortie


def _trait(d, largeur, clair, couleur="#ffffff"):
    """Trait arrondi blanc ; en thème clair, un trait noir plus épais passe dessous."""
    base = ""
    if clair:
        base = (f'<path d="{d}" fill="none" stroke="{NOIR}" stroke-width="{largeur + 16}" '
                f'stroke-linecap="round" stroke-linejoin="round"/>')
    return base + (f'<path d="{d}" fill="none" stroke="{couleur}" stroke-width="{largeur}" '
                   f'stroke-linecap="round" stroke-linejoin="round"/>')


def _point(x, y, r, clair):
    """Point rond blanc (avec contour noir en thème clair)."""
    contour = f' stroke="{NOIR}" stroke-width="16"' if clair else ""
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="#ffffff"{contour}/>'


def _ondes(clair):
    """Trois ondes sonores en arcs, qui partent du combiné vers le haut à droite."""
    import math
    cx, cy = 268, 250
    morceaux = []
    for rayon in (42, 92, 142):
        a0, a1 = math.radians(-80), math.radians(-8)
        x0, y0 = cx + rayon * math.cos(a0), cy + rayon * math.sin(a0)
        x1, y1 = cx + rayon * math.cos(a1), cy + rayon * math.sin(a1)
        morceaux.append(_trait(f"M{x0:.1f} {y0:.1f} A{rayon} {rayon} 0 0 1 {x1:.1f} {y1:.1f}", 17, clair))
    return "".join(morceaux)


def _point_interrogation_exclamation(clair):
    """Signes « ? » et « ! » en gras, dessinés à la main."""
    interro = _trait("M262 128 C262 88 338 86 338 132 C338 168 304 170 304 204", 30, clair)
    interro += _point(304, 250, 17, clair)
    excl = _trait("M392 92 L392 194", 30, clair) + _point(392, 250, 17, clair)
    return interro + excl


def _svg(contenu, clair, cercle=None):
    """Assemble le SVG 512x512, avec un disque coloré si `cercle` est donné."""
    fond = ""
    if cercle:
        contour = f' stroke="{NOIR}" stroke-width="10"' if clair else ""
        fond = f'<circle cx="256" cy="256" r="{251 if clair else 256}" fill="{cercle}"{contour}/>'
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">'
            f"{fond}{contenu}</svg>")


def construire(clair):
    """Retourne {nom_de_fichier: svg} pour un thème (clair=True : contours noirs)."""
    suffixe = "l" if clair else "d"
    icones = {}
    # Icône principale (fenêtre) : disque bleu + combiné
    icones[f"sarah-{suffixe}"] = _svg(_combine(256, 272, 16, GRIS, clair), clair, FONDS["passif"])
    # Passif : combiné blanc seul, sans disque
    icones[f"sarah_passif-{suffixe}"] = _svg(_combine(256, 272, 16, "#ffffff", clair), clair)
    # Avertissement : combiné + « ?! »
    icones[f"sarah_avertissement-{suffixe}"] = _svg(
        _combine(236, 292, 15, GRIS, clair) + _point_interrogation_exclamation(clair), clair, FONDS["avertissement"])
    # Problème majeur : combiné sur disque rouge
    icones[f"sarah_pb-{suffixe}"] = _svg(_combine(256, 272, 16, GRIS, clair), clair, FONDS["pb"])
    # Appel : combiné + ondes
    icones[f"sarah_appel-{suffixe}"] = _svg(_combine(236, 292, 15, GRIS, clair) + _ondes(clair), clair, FONDS["appel"])
    return icones


def main():
    sortie = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "icons"
    for clair, dossier in ((False, "dark"), (True, "light")):
        (sortie / dossier).mkdir(parents=True, exist_ok=True)
        for nom, svg in construire(clair).items():
            cible = sortie / dossier / f"{nom}.png"
            # Rend le SVG en PNG 512x512 transparent
            subprocess.run(["rsvg-convert", "-w", "512", "-h", "512", "-o", str(cible)],
                           input=svg.encode(), check=True)
            print("écrit", cible)


if __name__ == "__main__":
    main()
