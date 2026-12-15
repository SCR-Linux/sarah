"""Thème sombre de Sarah : fond sombre, texte blanc, vert et rouge du plan conservés."""

from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication

# Couleurs des messages d'état (rouge et vert éclaircis pour rester lisibles sur fond sombre)
COULEUR_OK = "#3fb950"
COULEUR_ERREUR = "#ff6b6b"
COULEUR_AVERTISSEMENT = "#e0a030"
COULEUR_NEUTRE = "#9a9a9a"

# Feuille de style appliquée à toute l'application (couleurs écrites en dur, une par ligne)
FEUILLE_DE_STYLE = """
/* Fond sombre et texte blanc par défaut pour tous les éléments */
QWidget { background-color: #1e1e1e; color: #ffffff; }

/* Boutons de base : gris foncé avec un fin contour */
QPushButton { background-color: #3a3a3a; color: #ffffff; border: 1px solid #6a6a6a; border-radius: 3px; }
QPushButton:hover { background-color: #4a4a4a; }
QPushButton:pressed { background-color: #2a2a2a; }
QPushButton:disabled { background-color: #262626; color: #707070; border: 1px solid #444444; }

/* Onglets du haut : l'onglet actif est grisé comme un bouton enfoncé */
QPushButton#onglet { padding: 4px 8px; font-size: 11pt; }
QPushButton#onglet:checked { background-color: #151515; color: #9a9a9a; border: 1px inset #4a4a4a; }

/* Touches du pavé numérique : grand chiffre */
QPushButton#touche { font-size: 24pt; }

/* Boutons Copier / Coller / Effacer */
QPushButton#action { font-size: 10pt; padding: 3px 6px; }

/* Bouton retour arrière : aucun cadre, seule l'icône est visible */
QPushButton#retour { background: transparent; border: none; }
QPushButton#retour:pressed { background: transparent; }
QPushButton#retour:disabled { background: transparent; border: none; }

/* Bouton vert (appeler) */
QPushButton#vert { background-color: #008000; border: 1px solid #00a000; }
QPushButton#vert:hover { background-color: #00a000; }
/* Pendant un clic maintenu, le vert S'ÉCLAIRCIT (retour visuel, même quand il n'y a rien à faire) */
QPushButton#vert:pressed { background-color: #22c022; border: 1px solid #44e044; }
QPushButton#vert:disabled { background-color: #1a3a1a; border: 1px solid #2a4a2a; }

/* Bouton rouge (raccrocher) */
QPushButton#rouge { background-color: #800000; border: 1px solid #a00000; }
QPushButton#rouge:hover { background-color: #a00000; }
QPushButton#rouge:pressed { background-color: #c02222; border: 1px solid #e04444; }
QPushButton#rouge:disabled { background-color: #3a1a1a; border: 1px solid #4a2a2a; }

/* Bouton micro (mute) : couleur ambre quand le micro est coupé */
QPushButton#mute:checked { background-color: #b36b00; border: 1px solid #d98a00; }

/* Cadre du numéro : fond noir, gros texte blanc */
QLineEdit { background-color: #111111; color: #ffffff; border: 2px solid #6a6a6a; border-radius: 3px; padding: 4px 8px; font-size: 20pt; selection-background-color: #3d6fb3; }

/* Page Paramètres : titres de groupes et petits boutons Vérifier / Enregistrer */
QLabel#titre { font-size: 13pt; }
QPushButton#petit { font-size: 10pt; padding: 3px 8px; }
/* Petit bouton « ↺ » à côté d'un titre */
QPushButton#icone { font-size: 13pt; padding: 0px 6px; min-width: 0px; }
QCheckBox { spacing: 8px; }
QComboBox { background-color: #111111; color: #ffffff; border: 1px solid #6a6a6a; border-radius: 3px; padding: 2px 6px; min-height: 22px; }
QComboBox:disabled { color: #707070; }
QComboBox QAbstractItemView { background-color: #1e1e1e; color: #ffffff; border: 1px solid #6a6a6a; selection-background-color: #3d6fb3; }

/* Cadre de recherche, cadre du numéro de la page condensée et champs des formulaires : police plus petite */
QLineEdit#recherche { font-size: 14pt; padding: 3px 8px; }
QLineEdit#champ_moyen { font-size: 14pt; padding: 3px 8px; }
QLineEdit#champ_form, QPlainTextEdit#champ_form { font-size: 11pt; padding: 2px 6px; border: 1px solid #6a6a6a; border-radius: 3px; background-color: #111111; }

/* Liste des contacts : sans cadre ; la ligne choisie se dessine elle-même */
QListWidget#liste_contacts { background-color: #1e1e1e; border: none; outline: none; }
QListWidget#liste_contacts::item { border: none; background: transparent; }
QListWidget#liste_contacts::item:selected { background: transparent; }

/* Menus (burger, choix du numéro à appeler) */
QMenu { background-color: #1e1e1e; color: #ffffff; border: 1px solid #6a6a6a; padding: 3px; }
QMenu::item { padding: 5px 22px; }
QMenu::item:selected { background-color: #3d6fb3; }
QMenu::item:disabled { color: #707070; }
QMenu::separator { height: 1px; background: #4a4a4a; margin: 4px 6px; }
QRadioButton { spacing: 8px; }

/* Champ de l'adresse IP : police normale, au lieu du gros texte du cadre du numéro */
QLineEdit#champ_ip { font-size: 11pt; padding: 2px 6px; border: 1px solid #6a6a6a; }

/* Infobulles */
QToolTip { background-color: #2a2a2a; color: #ffffff; border: 1px solid #6a6a6a; }
"""


def appliquer_theme_sombre(app: QApplication) -> None:
    """Force le thème sombre, sans dépendre du thème de KDE."""
    # Utilise le style Fusion, le seul qui suit fidèlement la palette ci-dessous
    app.setStyle("Fusion")
    # Crée une palette vide à remplir
    palette = QPalette()
    # Fond des fenêtres et texte par défaut
    palette.setColor(QPalette.ColorRole.Window, QColor("#1e1e1e"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#ffffff"))
    # Fond et texte des champs de saisie
    palette.setColor(QPalette.ColorRole.Base, QColor("#111111"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#1e1e1e"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#ffffff"))
    # Fond et texte des boutons
    palette.setColor(QPalette.ColorRole.Button, QColor("#3a3a3a"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#ffffff"))
    # Infobulles
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#2a2a2a"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#ffffff"))
    # Texte d'indication des cadres vides (« Rechercher… »)
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#8a8a8a"))
    # Texte sélectionné
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#3d6fb3"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    # Texte grisé pour les éléments désactivés
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor("#707070"))
    # Applique la palette à toute l'application
    app.setPalette(palette)
    # Applique la feuille de style par-dessus
    app.setStyleSheet(FEUILLE_DE_STYLE)
