"""Liste des contacts + ligne de message, branchées sur le contrôleur de l'annuaire (partagée par les deux pages d'annuaire)."""

from PyQt6.QtCore import QEvent, QPoint, QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .contact import SECTION_SANS_NOM
from .controleur_annuaire import ControleurAnnuaire
from .liste_contacts import ListeContacts
from .theme import COULEUR_ERREUR, COULEUR_OK


class BarreLettres(QWidget):
    """Colonne des lettres présentes dans l'annuaire. Un clic (ou un glissé) mène au début de la section de la lettre.

    Les lettres sont dessinées en se partageant toute la hauteur : elles tiennent toujours, sans ascenseur.
    """

    choisie = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self._lettres: list[str] = []
        self._largeur_lettres = 22
        # À gauche de la liste, un espace est ajouté pour centrer les lettres ; à droite (près de l'ascenseur), non
        self._compenser_marge = True
        self.setFixedWidth(self._largeur_lettres)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def definir_lettres(self, lettres: list[str]) -> None:
        self._lettres = lettres
        self.setVisible(bool(lettres))
        self.update()

    def definir_compensation(self, active: bool) -> None:
        self._compenser_marge = active
        self.setFixedWidth(self._largeur_lettres)

    def showEvent(self, evenement) -> None:
        """Ajoute à droite des lettres un espace égal à la marge qui les sépare du bord de l'appli : elles sont ainsi centrées
        entre ce bord et le cadre du contact choisi."""
        super().showEvent(evenement)
        if not self._compenser_marge:
            return
        marge = self.mapTo(self.window(), QPoint(0, 0)).x()
        if marge > 0 and self.width() != self._largeur_lettres + marge:
            self.setFixedWidth(self._largeur_lettres + marge)

    def _lettre_a(self, y: float) -> str | None:
        if not self._lettres or self.height() <= 0:
            return None
        rang = int(y * len(self._lettres) / self.height())
        return self._lettres[max(0, min(rang, len(self._lettres) - 1))]

    def paintEvent(self, _evenement) -> None:
        if not self._lettres:
            return
        peintre = QPainter(self)
        peintre.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        case = self.height() / len(self._lettres)
        police = QFont(self.font())
        # Taille de police adaptée à la place disponible (jamais plus grosse que la normale)
        police.setPixelSize(max(6, min(int(case * 0.8), 15)))
        police.setBold(True)
        peintre.setFont(police)
        peintre.setPen(QColor("#9cc2ff"))
        for rang, lettre in enumerate(self._lettres):
            peintre.drawText(0, int(rang * case), self._largeur_lettres, int(case) + 1, int(Qt.AlignmentFlag.AlignCenter.value), lettre)

    def _agir(self, evenement) -> None:
        lettre = self._lettre_a(evenement.position().y())
        if lettre:
            self.choisie.emit(lettre)

    def mousePressEvent(self, evenement) -> None:
        self._agir(evenement)

    def mouseMoveEvent(self, evenement) -> None:
        if evenement.buttons() & Qt.MouseButton.LeftButton:
            self._agir(evenement)


class ZoneListe(QWidget):
    """Affiche les contacts du profil actif (filtrés par la recherche) et le dernier message du contrôleur."""

    def __init__(self, controleur: ControleurAnnuaire) -> None:
        super().__init__()
        self._controleur = controleur
        self._recherche = ""
        self.liste = ListeContacts()
        self.liste.appeler.connect(controleur.appeler)
        self.liste.modifier.connect(controleur.modifier)
        self.liste.supprimer.connect(controleur.supprimer)
        # Message de résultat (caché tant qu'il est vide, disparaît seul)
        self.message = QLabel("")
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setVisible(False)
        self._minuteur = QTimer(self)
        self._minuteur.setSingleShot(True)
        self._minuteur.timeout.connect(lambda: self.message.setVisible(False))
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(4)
        # Lettres à gauche, liste à droite, message dessous
        self.barre = BarreLettres()
        self.barre.choisie.connect(lambda t: self.liste.aller_a_section(SECTION_SANS_NOM if t == "?" else t))
        corps = QHBoxLayout()
        corps.setContentsMargins(0, 0, 0, 0)
        corps.setSpacing(0)
        self._corps = corps
        corps.addWidget(self.barre)
        corps.addWidget(self.liste, 1)
        self._disposition = "gauche"
        # À droite, la barre est posée sur la marge réservée entre la liste et son ascenseur : elle suit le redimensionnement
        self.liste.viewport().installEventFilter(self)
        page.addLayout(corps, 1)
        page.addWidget(self.message)
        controleur.change.connect(self.rafraichir)
        controleur.message.connect(self.montrer_message)
        self.rafraichir()

    def definir_disposition(self, disposition: str) -> None:
        """« gauche » : lettres à gauche de la liste ; « droite » : lettres juste à gauche de l'ascenseur."""
        if disposition not in ("gauche", "droite"):
            return
        self._disposition = disposition
        if disposition == "droite":
            self._corps.removeWidget(self.barre)
            self.barre.setParent(self.liste)
            self.barre.definir_compensation(False)
            self.liste.setViewportMargins(0, 0, self.barre.width(), 0)
            self._placer_barre()
        else:
            self.liste.setViewportMargins(0, 0, 0, 0)
            self.barre.setParent(self)
            self._corps.insertWidget(0, self.barre)
            self.barre.definir_compensation(True)
        # Un changement de parent cache le widget : il est remontré s'il a des lettres
        self.barre.setVisible(bool(self.barre._lettres))
        self._ajuster_marge()

    def _ajuster_marge(self) -> None:
        """À droite, la marge de la liste n'est réservée que si la barre est visible (donc s'il y a des lettres)."""
        if self._disposition == "droite":
            self.liste.setViewportMargins(0, 0, self.barre.width() if self.barre._lettres else 0, 0)
            self._placer_barre()

    def _placer_barre(self) -> None:
        zone = self.liste.viewport().geometry()
        self.barre.setGeometry(QRect(zone.right() + 1, zone.top(), self.barre.width(), zone.height()))

    def eventFilter(self, objet, evenement) -> bool:
        if self._disposition == "droite" and objet is self.liste.viewport() and evenement.type() in (QEvent.Type.Resize, QEvent.Type.Move):
            QTimer.singleShot(0, self._placer_barre)
        return super().eventFilter(objet, evenement)

    def definir_recherche(self, texte: str) -> None:
        """Filtre la liste (nom ou numéro)."""
        self._recherche = texte
        self.rafraichir()

    def rafraichir(self) -> None:
        """Redessine la liste d'après l'annuaire."""
        annuaire = self._controleur.annuaire
        vide = "Aucun résultat." if annuaire.contacts else "Aucun contact. Utilise « Ajouter » ou « Importer »."
        sections = annuaire.sections(self._recherche)
        self.liste.afficher(sections, vide)
        # Seules les lettres (et « # ») qui ont au moins un contact ; rien pour les tris par date
        lettres = [t for t, _ in sections if len(t) == 1 and (t.isalpha() or t == "#")]
        # « ? » en tête (comme la section « Sans nom », toujours en premier) : mène aux contacts sans nom
        if lettres and any(t == SECTION_SANS_NOM for t, _ in sections):
            lettres.insert(0, "?")
        self.barre.definir_lettres(lettres)
        self._ajuster_marge()

    def montrer_message(self, texte: str, erreur: bool) -> None:
        """Affiche un message en vert (réussite) ou en rouge (erreur) pendant 8 secondes."""
        self.message.setStyleSheet(f"color: {COULEUR_ERREUR if erreur else COULEUR_OK}; padding: 2px 10px;")
        self.message.setText(texte)
        self.message.setVisible(bool(texte))
        self._minuteur.start(8000)
