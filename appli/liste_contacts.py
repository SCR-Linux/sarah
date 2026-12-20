"""Liste des contacts avec ses titres de section (lettres) ; le contact choisi montre ses boutons Appeler / Modifier / Supprimer."""

from PyQt6.QtCore import QRect, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from .contact import Contact
from .theme import COULEUR_AVERTISSEMENT, COULEUR_NEUTRE

# Rôles de données d'un élément de la liste
ROLE_GENRE = Qt.ItemDataRole.UserRole
ROLE_ID = Qt.ItemDataRole.UserRole + 1
ROLE_TEXTE = Qt.ItemDataRole.UserRole + 2
ROLE_NUMEROS = Qt.ItemDataRole.UserRole + 3
ROLE_PREMIER = Qt.ItemDataRole.UserRole + 4

# Genres d'éléments
GENRE_ENTETE = "entete"
GENRE_CONTACT = "contact"
GENRE_CONSEIL = "conseil"
GENRE_INFO = "info"

# Conseil affiché sous le titre « Sans nom »
TEXTE_CONSEIL = "Ces contacts n'ont ni nom, ni prénom, ni société. Donne-leur un nom pour les retrouver facilement."

def _d(*drapeaux) -> int:
    """Réunit des drapeaux Qt (alignement, retour à la ligne…) en un entier, comme l'attendent drawText et boundingRect."""
    total = 0
    for drapeau in drapeaux:
        total |= int(drapeau.value)
    return total


# Séparateur entre deux numéros d'un même contact
SEPARATEUR_NUMEROS = "   ·   "


def textes_contact(contact: Contact) -> tuple[str, str]:
    """(nom affiché, numéros à montrer après le nom). Un contact sans nom est montré par son premier numéro."""
    nom = contact.nom_affiche or "(contact vide)"
    numeros = [n for _type, n in contact.numeros_affiches()]
    if contact.sans_nom and numeros:
        numeros = numeros[1:]
    return nom, SEPARATEUR_NUMEROS.join(numeros)


class LigneContact(QWidget):
    """Ligne du contact choisi : nom et numéros (sur la même ligne si ça tient, sinon numéros dessous), puis les trois boutons."""

    appeler = pyqtSignal(str)
    modifier = pyqtSignal(str)
    supprimer = pyqtSignal(str)

    def __init__(self, contact: Contact) -> None:
        super().__init__()
        self._id = contact.id
        nom, numeros = textes_contact(contact)
        self.setObjectName("ligne_contact")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QWidget#ligne_contact { background-color: #2d2d2d; border-radius: 6px; } QLabel { background: transparent; }")
        # Texte brut partout : les noms viennent d'un téléphone ou d'un fichier, jamais interprétés comme du HTML
        self._nom = QLabel(nom)
        self._nom.setTextFormat(Qt.TextFormat.PlainText)
        self._numeros_ligne = QLabel(numeros)
        self._numeros_ligne.setTextFormat(Qt.TextFormat.PlainText)
        self._numeros_ligne.setStyleSheet(f"color: {COULEUR_NEUTRE};")
        self._numeros_dessous = QLabel(numeros)
        self._numeros_dessous.setTextFormat(Qt.TextFormat.PlainText)
        self._numeros_dessous.setStyleSheet(f"color: {COULEUR_NEUTRE};")
        self._numeros_dessous.setWordWrap(True)
        self._numeros_dessous.setVisible(False)
        # Le nom et les numéros restent lisibles même si la ligne est étroite
        self._a_des_numeros = bool(numeros)
        self._numeros_ligne.setVisible(self._a_des_numeros)

        haut = QHBoxLayout()
        haut.setSpacing(0)
        haut.addWidget(self._nom)
        haut.addSpacing(16)
        haut.addWidget(self._numeros_ligne)
        haut.addStretch()

        self.bouton_appeler = self._creer_bouton("Appeler")
        self.bouton_modifier = self._creer_bouton("Modifier")
        self.bouton_supprimer = self._creer_bouton("Supprimer")
        self.bouton_appeler.clicked.connect(lambda _c=False: self.appeler.emit(self._id))
        self.bouton_modifier.clicked.connect(lambda _c=False: self.modifier.emit(self._id))
        self.bouton_supprimer.clicked.connect(lambda _c=False: self.supprimer.emit(self._id))
        boutons = QHBoxLayout()
        boutons.setSpacing(6)
        for bouton in (self.bouton_appeler, self.bouton_modifier, self.bouton_supprimer):
            boutons.addWidget(bouton)
        boutons.addStretch()

        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(12, 6, 12, 6)
        disposition.setSpacing(4)
        disposition.addLayout(haut)
        disposition.addWidget(self._numeros_dessous)
        disposition.addLayout(boutons)

    def _creer_bouton(self, texte: str) -> QPushButton:
        bouton = QPushButton(texte)
        bouton.setObjectName("action")
        bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return bouton

    def mettre_en_page(self, largeur: int) -> QSize:
        """Choisit où mettre les numéros d'après la largeur disponible, et renvoie la taille voulue."""
        if self._a_des_numeros:
            place = (self._nom.fontMetrics().horizontalAdvance(self._nom.text()) + 16
                     + self._numeros_ligne.fontMetrics().horizontalAdvance(self._numeros_ligne.text()) + 24)
            tient = place <= largeur
            self._numeros_ligne.setVisible(tient)
            self._numeros_dessous.setVisible(not tient)
        self.layout().activate()
        hauteur = self.layout().totalHeightForWidth(largeur) if self._numeros_dessous.isVisible() else self.sizeHint().height()
        return QSize(largeur, max(hauteur, self.sizeHint().height()))


class _Delegue(QStyledItemDelegate):
    """Dessine les éléments de la liste qui n'ont pas de widget : titres, conseil, contacts non choisis."""

    def __init__(self, liste: "ListeContacts") -> None:
        super().__init__(liste)
        self._liste = liste

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:
        # Un élément qui a reçu une taille explicite (le contact choisi) la garde
        explicite = index.data(Qt.ItemDataRole.SizeHintRole)
        if explicite is not None:
            return explicite
        genre = index.data(ROLE_GENRE)
        police = self._liste.font()
        hauteur_ligne = QFontMetrics(police).height()
        largeur = max(self._liste.viewport().width(), 100)
        if genre == GENRE_ENTETE:
            grande = QFontMetrics(self._police_titre())
            return QSize(largeur, grande.height() + 16)
        if genre in (GENRE_CONSEIL, GENRE_INFO):
            petite = QFontMetrics(self._police_petite())
            rect = petite.boundingRect(QRect(0, 0, largeur - 40, 1000), _d(Qt.TextFlag.TextWordWrap), index.data(ROLE_TEXTE) or "")
            return QSize(largeur, rect.height() + 12)
        return QSize(largeur, hauteur_ligne + 14)

    def _police_titre(self):
        police = self._liste.font()
        police.setPointSize(police.pointSize() + 8)
        return police

    def _police_petite(self):
        police = self._liste.font()
        police.setPointSize(max(police.pointSize() - 1, 7))
        police.setItalic(True)
        return police

    def paint(self, peintre: QPainter, option: QStyleOptionViewItem, index) -> None:
        genre = index.data(ROLE_GENRE)
        zone = option.rect
        peintre.save()
        peintre.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        if genre == GENRE_ENTETE:
            # Trait fin au-dessus de chaque titre, sauf le premier
            if not index.data(ROLE_PREMIER):
                peintre.setPen(QPen(QColor("#9a9a9a"), 1))
                peintre.drawLine(zone.left() + 6, zone.top() + 2, zone.right() - 6, zone.top() + 2)
            peintre.setFont(self._police_titre())
            peintre.setPen(QColor("#ffffff"))
            peintre.drawText(zone.adjusted(12, 6, -12, 0), _d(Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignVCenter), index.data(ROLE_TEXTE))
        elif genre in (GENRE_CONSEIL, GENRE_INFO):
            peintre.setFont(self._police_petite())
            peintre.setPen(QColor(COULEUR_AVERTISSEMENT if genre == GENRE_CONSEIL else COULEUR_NEUTRE))
            alignement = Qt.AlignmentFlag.AlignLeft if genre == GENRE_CONSEIL else Qt.AlignmentFlag.AlignHCenter
            peintre.drawText(zone.adjusted(20, 4, -20, 0), _d(alignement, Qt.AlignmentFlag.AlignTop, Qt.TextFlag.TextWordWrap), index.data(ROLE_TEXTE) or "")
        else:
            nom = index.data(ROLE_TEXTE) or ""
            numeros = index.data(ROLE_NUMEROS) or ""
            mesure = QFontMetrics(self._liste.font())
            x = zone.left() + 20
            largeur = zone.width() - 40
            peintre.setFont(self._liste.font())
            peintre.setPen(QColor("#ffffff"))
            texte_nom = mesure.elidedText(nom, Qt.TextElideMode.ElideRight, largeur)
            peintre.drawText(QRect(x, zone.top(), largeur, zone.height()), _d(Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignVCenter), texte_nom)
            reste = largeur - mesure.horizontalAdvance(texte_nom) - 16
            if numeros and reste > 40:
                peintre.setPen(QColor(COULEUR_NEUTRE))
                texte_numeros = mesure.elidedText(numeros, Qt.TextElideMode.ElideRight, reste)
                peintre.drawText(QRect(x + mesure.horizontalAdvance(texte_nom) + 16, zone.top(), reste, zone.height()), _d(Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignVCenter), texte_numeros)
        peintre.restore()


class ListeContacts(QListWidget):
    """Contacts rangés par sections. Un clic sur un contact le choisit et montre ses boutons."""

    appeler = pyqtSignal(str)
    modifier = pyqtSignal(str)
    supprimer = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("liste_contacts")
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFrameShape(QListWidget.Shape.NoFrame)
        self.setUniformItemSizes(False)
        self.setItemDelegate(_Delegue(self))
        self._contacts: dict[str, Contact] = {}
        self._courant: QListWidgetItem | None = None
        self._en_cours = False
        self.itemSelectionChanged.connect(self._selection_changee)

    # ---------- Remplissage ----------

    def identifiant_choisi(self) -> str | None:
        """Identifiant du contact choisi, ou None."""
        return self._courant.data(ROLE_ID) if self._courant is not None else None

    def afficher(self, sections: list[tuple[str, list[Contact]]], message_vide: str = "", garder: str | None = None) -> None:
        """Remplace le contenu de la liste ; garde le contact « garder » (ou celui déjà choisi) s'il existe encore."""
        if garder is None:
            garder = self.identifiant_choisi()
        self._en_cours = True
        self._courant = None
        self.clear()
        self._contacts = {}
        a_choisir = None
        if not sections:
            self._ajouter(GENRE_INFO, texte=message_vide, selectionnable=False)
        for numero, (titre, contacts) in enumerate(sections):
            if titre:
                self._ajouter(GENRE_ENTETE, texte=titre, premier=(numero == 0), selectionnable=False)
            for contact in contacts:
                self._contacts[contact.id] = contact
                nom, numeros = textes_contact(contact)
                element = self._ajouter(GENRE_CONTACT, identifiant=contact.id, texte=nom, numeros=numeros)
                if contact.id == garder:
                    a_choisir = element
        self._en_cours = False
        if a_choisir is not None:
            self.setCurrentItem(a_choisir)
            QTimer.singleShot(0, lambda: self.scrollToItem(a_choisir))
        else:
            self._selection_changee()

    def aller_a_section(self, titre: str) -> None:
        """Fait défiler la liste pour mettre le début de la section « titre » en haut."""
        for rang in range(self.count()):
            element = self.item(rang)
            if element.data(ROLE_GENRE) == GENRE_ENTETE and element.data(ROLE_TEXTE) == titre:
                self.scrollToItem(element, QAbstractItemView.ScrollHint.PositionAtTop)
                return

    def _ajouter(self, genre: str, identifiant: str = "", texte: str = "", numeros: str = "", premier: bool = False, selectionnable: bool = True) -> QListWidgetItem:
        element = QListWidgetItem()
        element.setData(ROLE_GENRE, genre)
        element.setData(ROLE_ID, identifiant)
        element.setData(ROLE_TEXTE, texte)
        element.setData(ROLE_NUMEROS, numeros)
        element.setData(ROLE_PREMIER, premier)
        element.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable if selectionnable else Qt.ItemFlag.ItemIsEnabled)
        self.addItem(element)
        return element

    # ---------- Sélection ----------

    def _selection_changee(self) -> None:
        """Retire les boutons de l'ancien contact et les montre sur le nouveau."""
        if self._en_cours:
            return
        if self._courant is not None:
            self.removeItemWidget(self._courant)
            self._courant.setData(Qt.ItemDataRole.SizeHintRole, None)
            self._courant = None
        choisis = self.selectedItems()
        if not choisis or choisis[0].data(ROLE_GENRE) != GENRE_CONTACT:
            self.doItemsLayout()
            return
        element = choisis[0]
        contact = self._contacts.get(element.data(ROLE_ID))
        if contact is None:
            return
        ligne = LigneContact(contact)
        ligne.appeler.connect(self.appeler)
        ligne.modifier.connect(self.modifier)
        ligne.supprimer.connect(self.supprimer)
        taille = ligne.mettre_en_page(self._largeur_utile())
        element.setSizeHint(taille)
        self.setItemWidget(element, ligne)
        self._courant = element
        self.doItemsLayout()

    def _largeur_utile(self) -> int:
        return max(self.viewport().width(), 100)

    def resizeEvent(self, evenement) -> None:
        """Quand la liste change de largeur, la ligne du contact choisi se remet en page."""
        super().resizeEvent(evenement)
        if self._courant is not None:
            QTimer.singleShot(0, self._remettre_en_page)

    def _remettre_en_page(self) -> None:
        if self._courant is None:
            return
        ligne = self.itemWidget(self._courant)
        if isinstance(ligne, LigneContact):
            taille = ligne.mettre_en_page(self._largeur_utile())
            if taille != self._courant.sizeHint():
                self._courant.setSizeHint(taille)
                self.doItemsLayout()
