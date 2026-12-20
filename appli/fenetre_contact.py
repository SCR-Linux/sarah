"""Formulaire d'un contact (réutilisable) et fenêtre de création / modification (Ajouter, Modifier, Enregistrer)."""

from PyQt6.QtCore import QPointF, QRegularExpression, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QPainter, QPen, QRegularExpressionValidator
from PyQt6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from .contact import LONGUEUR_NOTE, LONGUEUR_TEXTE, MAX_EMAILS, MAX_NUMEROS, TYPES_NUMERO, Contact
from .numero import LONGUEUR_MAX, filtrer, formater, limiter
from .dialogues_annuaire import confirmer
from .theme import COULEUR_AVERTISSEMENT, COULEUR_ERREUR

# Largeur commune des boutons ✕ et « + » : le « + » se place exactement sous le ✕ le plus bas
LARGEUR_BOUTON = 34
# Délai de survol immobile avant l'infobulle des ronds de numéro par défaut (millisecondes)
DELAI_INFOBULLE_MS = 2000
TEXTE_INFOBULLE = "Le numéro sélectionné sera appelé par défaut."
# Hauteur de la zone de note, fixe pour que les cadres ne changent jamais de taille
HAUTEUR_NOTE = 64


def _garder_place(widget: QWidget) -> None:
    """Le widget garde sa place même caché (pour que rien ne bouge quand il apparaît ou disparaît)."""
    politique = widget.sizePolicy()
    politique.setRetainSizeWhenHidden(True)
    widget.setSizePolicy(politique)


class RadioInfobulle(QRadioButton):
    """Rond « numéro par défaut » : une infobulle apparaît quand la souris reste immobile dessus plus de deux secondes."""

    def __init__(self) -> None:
        super().__init__()
        self.setMouseTracking(True)
        self._minuteur = QTimer(self)
        self._minuteur.setSingleShot(True)
        self._minuteur.setInterval(DELAI_INFOBULLE_MS)
        self._minuteur.timeout.connect(self._afficher)

    def _afficher(self) -> None:
        if self.underMouse():
            QToolTip.showText(QCursor.pos(), TEXTE_INFOBULLE, self)

    def enterEvent(self, evenement) -> None:
        self._minuteur.start()
        super().enterEvent(evenement)

    def leaveEvent(self, evenement) -> None:
        self._minuteur.stop()
        QToolTip.hideText()
        super().leaveEvent(evenement)

    def mouseMoveEvent(self, evenement) -> None:
        # Le moindre mouvement relance l'attente : l'infobulle ne vient que si la souris est immobile
        self._minuteur.start()
        QToolTip.hideText()
        super().mouseMoveEvent(evenement)

    def mousePressEvent(self, evenement) -> None:
        self._minuteur.stop()
        QToolTip.hideText()
        super().mousePressEvent(evenement)


class _BoutonPlus(QPushButton):
    """Bouton « + » : même cadre que le bouton ✕ (même style, même taille), avec un plus dessiné au trait."""

    LONGUEUR = 12  # longueur d'une branche du plus, en pixels
    EPAISSEUR = 1.8

    def paintEvent(self, evenement) -> None:
        # Le cadre (fond, contour, survol, enfoncé) est dessiné par le style, exactement comme pour ✕
        super().paintEvent(evenement)
        peintre = QPainter(self)
        peintre.setRenderHint(QPainter.RenderHint.Antialiasing)
        couleur = QColor("#ffffff" if self.isEnabled() else "#707070")
        peintre.setPen(QPen(couleur, self.EPAISSEUR, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        centre = QPointF(self.width() / 2, self.height() / 2)
        moitie = self.LONGUEUR / 2
        peintre.drawLine(QPointF(centre.x() - moitie, centre.y()), QPointF(centre.x() + moitie, centre.y()))
        peintre.drawLine(QPointF(centre.x(), centre.y() - moitie), QPointF(centre.x(), centre.y() + moitie))
        peintre.end()


def _hauteur_bouton() -> int:
    """Hauteur naturelle du bouton ✕ (celle des cadres de saisie voisins) : « + » et ✕ la partagent."""
    modele = QPushButton("✕")
    modele.setObjectName("icone")
    modele.ensurePolished()
    return modele.sizeHint().height()


def _fixer_taille(bouton: QPushButton) -> None:
    """Cadre carré imposé, de la même taille pour ✕ et « + » (le côté est la hauteur naturelle du ✕)."""
    cote = _hauteur_bouton()
    bouton.setFixedSize(cote, cote)


def _bouton_croix(aide: str) -> QPushButton:
    bouton = QPushButton("✕")
    bouton.setObjectName("icone")
    bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    bouton.setToolTip(aide)
    _fixer_taille(bouton)
    return bouton


def _bouton_plus(aide: str) -> QPushButton:
    bouton = _BoutonPlus()
    # Même objet de style que ✕ : même police, même cadre
    bouton.setObjectName("icone")
    bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    bouton.setToolTip(aide)
    _fixer_taille(bouton)
    return bouton


class _LigneNumero(QWidget):
    """Une ligne de numéro : rond « par défaut », type, numéro, bouton ✕."""

    def __init__(self, type_numero: str, numero: str) -> None:
        super().__init__()
        self.radio = RadioInfobulle()
        self.type = QComboBox()
        self.type.addItems(TYPES_NUMERO)
        self.type.setCurrentText(type_numero if type_numero in TYPES_NUMERO else "autre")
        self.numero = QLineEdit(formater(limiter(filtrer(numero))))
        self.numero.setObjectName("champ_form")
        self.numero.setMaxLength(LONGUEUR_MAX * 2)
        # Seuls les caractères d'un numéro de téléphone (et l'espace d'affichage) sont acceptés
        self.numero.setValidator(QRegularExpressionValidator(QRegularExpression(r"[0-9+*# ]*")))
        self.numero.textEdited.connect(self._limiter)
        self.numero.editingFinished.connect(self._mettre_en_forme)
        self.retirer = _bouton_croix("Retirer ce numéro")
        ligne = QHBoxLayout(self)
        ligne.setContentsMargins(0, 0, 0, 0)
        ligne.setSpacing(8)
        ligne.addWidget(self.radio)
        ligne.addWidget(self.type)
        ligne.addWidget(self.numero, 1)
        ligne.addWidget(self.retirer)

    def _limiter(self, texte: str) -> None:
        """15 caractères au plus (le « + » et les espaces ne comptent pas)."""
        brut = filtrer(texte)
        court = limiter(brut)
        if court != brut:
            self.numero.setText(court)

    def _mettre_en_forme(self) -> None:
        """Espace le numéro pour l'affichage (« 01 23 45 67 89 »)."""
        self.numero.setText(formater(limiter(filtrer(self.numero.text()))))

    def valeur(self) -> dict:
        return {"type": self.type.currentText(), "numero": limiter(filtrer(self.numero.text()))}


class _LigneEmail(QWidget):
    """Une ligne d'adresse e-mail avec son bouton ✕."""

    def __init__(self, adresse: str) -> None:
        super().__init__()
        self.adresse = QLineEdit(adresse)
        self.adresse.setObjectName("champ_form")
        self.adresse.setMaxLength(LONGUEUR_TEXTE)
        self.retirer = _bouton_croix("Retirer cette adresse")
        ligne = QHBoxLayout(self)
        ligne.setContentsMargins(0, 0, 0, 0)
        ligne.setSpacing(8)
        ligne.addWidget(self.adresse, 1)
        ligne.addWidget(self.retirer)


class FormulaireContact(QWidget):
    """Formulaire d'un contact : identité, numéros (avec le numéro par défaut), e-mails, note.

    Les éléments sont alignés en haut : ajouter ou retirer une ligne fait descendre ou remonter ce qui est dessous,
    sans rien déplacer au-dessus ; les cadres ne changent jamais de taille.
    """

    # Émis quand une ligne est ajoutée (la fenêtre qui contient le formulaire peut alors grandir)
    lignes_changees = pyqtSignal()

    def __init__(self, contact: Contact, nouveau: bool = False) -> None:
        super().__init__()
        self._origine = contact
        self._lignes_numeros: list[_LigneNumero] = []
        self._lignes_emails: list[_LigneEmail] = []
        # Un seul bouton radio coché parmi tous les numéros et la ligne « pas de numéro par défaut »
        self._groupe = QButtonGroup(self)
        self._groupe.setExclusive(True)

        # Identité
        self.prenom = self._champ(contact.prenom)
        self.nom = self._champ(contact.nom)
        self.societe = self._champ(contact.societe)
        for champ in (self.prenom, self.nom, self.societe):
            champ.textChanged.connect(self._mettre_a_jour_avertissement)
        identite = QGridLayout()
        identite.setHorizontalSpacing(10)
        identite.setVerticalSpacing(6)
        for ligne, (texte, champ) in enumerate((("Prénom", self.prenom), ("Nom", self.nom), ("Société", self.societe))):
            identite.addWidget(QLabel(texte), ligne, 0)
            identite.addWidget(champ, ligne, 1)
        identite.setColumnStretch(1, 1)
        # Avertissement affiché tant que le contact n'a ni nom, ni prénom, ni société (il garde sa place quand il disparaît)
        self.avertissement = QLabel("Sans nom, ce contact sera rangé tout en haut de la liste, dans « Sans nom ».")
        self.avertissement.setWordWrap(True)
        self.avertissement.setStyleSheet(f"color: {COULEUR_AVERTISSEMENT}; font-size: 9pt;")
        _garder_place(self.avertissement)

        self.bouton_ajouter_email = _bouton_plus("Ajouter une adresse e-mail")
        self.bouton_ajouter_email.clicked.connect(lambda _c=False: self._ajouter_email("", focus=True))

        # Numéros : une ligne par numéro, puis « pas de numéro par défaut » avec le « + » sous les ✕
        self._zone_numeros = QVBoxLayout()
        self._zone_numeros.setSpacing(6)
        self.radio_aucun = QRadioButton("Pas de numéro par défaut, choisir à chaque appel.")
        self._groupe.addButton(self.radio_aucun)
        self.bouton_ajouter_numero = _bouton_plus("Ajouter un numéro")
        self.bouton_ajouter_numero.clicked.connect(lambda _c=False: self._ajouter_numero("mobile", "", focus=True))
        pied_numeros = QHBoxLayout()
        pied_numeros.setContentsMargins(0, 0, 0, 0)
        pied_numeros.setSpacing(8)
        pied_numeros.addWidget(self.radio_aucun, 1)
        pied_numeros.addWidget(self.bouton_ajouter_numero)
        for numero in contact.numeros:
            self._ajouter_numero(numero["type"], numero["numero"], notifier=False)
        if not self._lignes_numeros:
            self._ajouter_numero("mobile", "", notifier=False)
        if 0 <= contact.defaut < len(self._lignes_numeros):
            self._lignes_numeros[contact.defaut].radio.setChecked(True)
        elif nouveau or not contact.numeros:
            # Contact qui vient d'être créé : le premier numéro est coché d'office
            self._lignes_numeros[0].radio.setChecked(True)
        else:
            self.radio_aucun.setChecked(True)

        # E-mails
        self._zone_emails = QVBoxLayout()
        self._zone_emails.setSpacing(6)
        pied_emails = QHBoxLayout()
        pied_emails.setContentsMargins(0, 0, 0, 0)
        pied_emails.addStretch()
        pied_emails.addWidget(self.bouton_ajouter_email)
        for adresse in contact.emails:
            self._ajouter_email(adresse, notifier=False)
        if not self._lignes_emails:
            self._ajouter_email("", notifier=False)

        # Note (hauteur fixe)
        self.note = QPlainTextEdit(contact.note)
        self.note.setObjectName("champ_form")
        self.note.setFixedHeight(HAUTEUR_NOTE)
        self.note.textChanged.connect(self._limiter_note)

        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(8)
        page.addLayout(identite)
        page.addWidget(self.avertissement)
        page.addSpacing(6)
        page.addWidget(self._titre("Numéros"))
        page.addLayout(self._zone_numeros)
        page.addLayout(pied_numeros)
        page.addSpacing(6)
        page.addWidget(self._titre("E-mails"))
        page.addLayout(self._zone_emails)
        page.addLayout(pied_emails)
        page.addSpacing(6)
        page.addWidget(self._titre("Note"))
        page.addWidget(self.note)
        # L'espace en trop (fenêtre agrandie, ligne retirée) va en bas, jamais dans les cadres
        page.addStretch(1)
        self._mettre_a_jour_avertissement()
        self._mettre_a_jour_boutons_ajout()

    # ---------- Création des éléments ----------

    def _champ(self, texte: str) -> QLineEdit:
        champ = QLineEdit(texte)
        champ.setObjectName("champ_form")
        champ.setMaxLength(LONGUEUR_TEXTE)
        return champ

    def _titre(self, texte: str) -> QLabel:
        titre = QLabel(texte)
        titre.setObjectName("titre")
        return titre

    def _ajouter_numero(self, type_numero: str, numero: str, focus: bool = False, notifier: bool = True) -> None:
        if len(self._lignes_numeros) >= MAX_NUMEROS:
            return
        ligne = _LigneNumero(type_numero, numero)
        self._groupe.addButton(ligne.radio)
        ligne.radio.setChecked(False)
        ligne.retirer.clicked.connect(lambda _c=False, l=ligne: self._retirer_numero(l))
        self._lignes_numeros.append(ligne)
        self._zone_numeros.addWidget(ligne)
        self._mettre_a_jour_boutons_ajout()
        if focus:
            ligne.numero.setFocus()
        if notifier:
            self.lignes_changees.emit()

    def _retirer_numero(self, ligne: _LigneNumero) -> None:
        # La dernière ligne n'est pas supprimée : elle est seulement vidée
        if len(self._lignes_numeros) == 1:
            ligne.numero.clear()
            return
        if ligne.radio.isChecked():
            self.radio_aucun.setChecked(True)
        self._groupe.removeButton(ligne.radio)
        self._lignes_numeros.remove(ligne)
        self._zone_numeros.removeWidget(ligne)
        ligne.hide()
        ligne.deleteLater()
        self._mettre_a_jour_boutons_ajout()
        self.lignes_changees.emit()

    def _ajouter_email(self, adresse: str, focus: bool = False, notifier: bool = True) -> None:
        if len(self._lignes_emails) >= MAX_EMAILS:
            return
        ligne = _LigneEmail(adresse)
        ligne.retirer.clicked.connect(lambda _c=False, l=ligne: self._retirer_email(l))
        self._lignes_emails.append(ligne)
        self._zone_emails.addWidget(ligne)
        self._mettre_a_jour_boutons_ajout()
        if focus:
            ligne.adresse.setFocus()
        if notifier:
            self.lignes_changees.emit()

    def _retirer_email(self, ligne: _LigneEmail) -> None:
        if len(self._lignes_emails) == 1:
            ligne.adresse.clear()
            return
        self._lignes_emails.remove(ligne)
        self._zone_emails.removeWidget(ligne)
        ligne.hide()
        ligne.deleteLater()
        self._mettre_a_jour_boutons_ajout()
        self.lignes_changees.emit()

    def _mettre_a_jour_boutons_ajout(self) -> None:
        self.bouton_ajouter_numero.setEnabled(len(self._lignes_numeros) < MAX_NUMEROS)
        self.bouton_ajouter_email.setEnabled(len(self._lignes_emails) < MAX_EMAILS)

    def _mettre_a_jour_avertissement(self) -> None:
        """Montre l'avertissement tant qu'il n'y a ni prénom, ni nom, ni société."""
        self.avertissement.setVisible(not (self.prenom.text().strip() or self.nom.text().strip() or self.societe.text().strip()))

    def _limiter_note(self) -> None:
        """Garde la note dans sa longueur maximale."""
        texte = self.note.toPlainText()
        if len(texte) > LONGUEUR_NOTE:
            self.note.setPlainText(texte[:LONGUEUR_NOTE])
            curseur = self.note.textCursor()
            curseur.movePosition(curseur.MoveOperation.End)
            self.note.setTextCursor(curseur)

    # ---------- Résultat ----------

    def contact(self) -> Contact:
        """Le contact décrit par le formulaire (nettoyé), avec l'identité technique du contact d'origine."""
        numeros = [ligne.valeur() for ligne in self._lignes_numeros]
        defaut = -1
        for position, ligne in enumerate(self._lignes_numeros):
            if ligne.radio.isChecked() and numeros[position]["numero"]:
                defaut = position
        return Contact(
            id=self._origine.id, tel_id=self._origine.tel_id, prenom=self.prenom.text(), nom=self.nom.text(),
            societe=self.societe.text(), numeros=numeros, emails=[ligne.adresse.text() for ligne in self._lignes_emails],
            note=self.note.toPlainText(), defaut=defaut, cree=self._origine.cree, tel_modifie=self._origine.tel_modifie,
        ).nettoyer()

    def erreur(self) -> str | None:
        """Message d'erreur si le contact est entièrement vide (seul cas refusé ; un contact sans nom est permis)."""
        contact = self.contact()
        if not (contact.prenom or contact.nom or contact.societe or contact.numeros or contact.emails or contact.note):
            return "Le contact est vide : remplis au moins un champ."
        return None


def fixer_taille_minimale(fenetre: QDialog, largeur_min: int) -> None:
    """À l'ouverture : la fenêtre ne peut pas être plus petite que son contenu ; la largeur minimale reste ensuite fixe."""
    taille = fenetre.sizeHint().expandedTo(QSize(largeur_min, 0))
    fenetre.setMinimumSize(taille)
    fenetre.resize(taille.expandedTo(fenetre.size()))


def grandir_si_besoin(fenetre: QDialog) -> None:
    """Après l'ajout ou le retrait d'une ligne : la hauteur minimale suit la hauteur du contenu (dans les deux sens), pour
    que les cadres de saisie ne soient jamais écrasés ; la fenêtre grandit si elle est devenue trop basse, sans jamais rétrécir seule."""
    def ajuster() -> None:
        besoin = fenetre.layout().sizeHint().height()
        fenetre.setMinimumHeight(besoin)
        if fenetre.height() < besoin:
            fenetre.resize(fenetre.width(), besoin)
    QTimer.singleShot(0, ajuster)


class FenetreContact(QDialog):
    """Fenêtre « Nouveau contact » / « Modifier le contact ».

    Avec « navigation » (modification), les flèches ← → et les touches Gauche / Droite passent au contact précédent / suivant.
    « navigation » est un objet qui offre voisin(identifiant, decalage) -> Contact | None et enregistrer(contact).
    """

    def __init__(self, parent, contact: Contact, titre: str, nouveau: bool = False, navigation=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(titre)
        self.setModal(True)
        self._navigation = navigation
        self._reference = contact.copie()
        self.formulaire = FormulaireContact(contact, nouveau)
        self.formulaire.lignes_changees.connect(lambda: grandir_si_besoin(self))
        # Message d'erreur : sa place est réservée pour ne rien décaler quand il apparaît
        self.message = QLabel(" ")
        self.message.setStyleSheet(f"color: {COULEUR_ERREUR};")
        self.message.setWordWrap(True)
        self.bouton_ok = QPushButton("Enregistrer")
        self.bouton_ok.setObjectName("petit")
        self.bouton_ok.setDefault(True)
        self.bouton_ok.clicked.connect(self._valider)
        bouton_annuler = QPushButton("Annuler")
        bouton_annuler.setObjectName("petit")
        bouton_annuler.clicked.connect(self.reject)
        boutons = QHBoxLayout()
        boutons.addStretch()
        boutons.addWidget(self.bouton_ok)
        boutons.addWidget(bouton_annuler)
        self._page = QVBoxLayout(self)
        page = self._page
        page.setContentsMargins(16, 14, 16, 14)
        page.setSpacing(8)
        page.addWidget(self.formulaire, 1)
        if navigation is not None:
            # Flèches « précédent / suivant » entre la note et les boutons Enregistrer / Annuler
            self.bouton_precedent = self._bouton_fleche("←", "Contact précédent (flèche gauche)", -1)
            self.bouton_suivant = self._bouton_fleche("→", "Contact suivant (flèche droite)", 1)
            fleches = QHBoxLayout()
            fleches.addStretch()
            fleches.addWidget(self.bouton_precedent)
            fleches.addWidget(self.bouton_suivant)
            fleches.addStretch()
            page.addLayout(fleches)
        page.addWidget(self.message)
        page.addLayout(boutons)
        self._taille_fixee = False
        if navigation is None:
            # Le curseur démarre dans le champ du prénom
            self.formulaire.prenom.setFocus()

    def _bouton_fleche(self, texte: str, aide: str, decalage: int) -> QPushButton:
        bouton = QPushButton(texte)
        bouton.setObjectName("petit")
        bouton.setFixedWidth(40)
        bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        bouton.setToolTip(aide)
        bouton.clicked.connect(lambda _c=False: self._aller(decalage))
        return bouton

    def showEvent(self, evenement) -> None:
        super().showEvent(evenement)
        if not self._taille_fixee:
            self._taille_fixee = True
            fixer_taille_minimale(self, 460)
            if self._navigation is not None:
                # En modification, aucun cadre n'a le curseur au départ : les flèches du clavier servent tout de suite
                QTimer.singleShot(0, self._sans_curseur)

    def _sans_curseur(self) -> None:
        actif = self.focusWidget()
        if actif is not None:
            actif.clearFocus()
        self.setFocus()

    def keyPressEvent(self, evenement) -> None:
        if self._navigation is not None and evenement.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right) \
                and not evenement.modifiers():
            actif = self.focusWidget()
            # Pas de navigation pendant une saisie (cadres de texte, liste de types)
            if not isinstance(actif, (QLineEdit, QPlainTextEdit, QComboBox)):
                self._aller(-1 if evenement.key() == Qt.Key.Key_Left else 1)
                evenement.accept()
                return
        super().keyPressEvent(evenement)

    def _modifie(self) -> bool:
        return self.formulaire.contact().vers_dict() != self._reference.copie().nettoyer().vers_dict()

    def _aller(self, decalage: int) -> None:
        """Passe au contact précédent (-1) ou suivant (+1) ; propose d'enregistrer les modifications en cours."""
        voisin = self._navigation.voisin(self._reference.id, decalage)
        if voisin is None:
            return
        if self._modifie() and confirmer(self, "Contact modifié", "Enregistrer les modifications de ce contact ?",
                                         oui="Enregistrer", non="Ignorer"):
            erreur = self.formulaire.erreur()
            if erreur:
                self.message.setText(erreur)
                return
            self._navigation.enregistrer(self.formulaire.contact())
        self._charger(voisin.copie())

    def _charger(self, contact: Contact) -> None:
        """Remplace le formulaire par celui du contact donné."""
        ancien = self.formulaire
        self._page.removeWidget(ancien)
        ancien.hide()
        ancien.deleteLater()
        self._reference = contact.copie()
        self.formulaire = FormulaireContact(contact)
        self.formulaire.lignes_changees.connect(lambda: grandir_si_besoin(self))
        self._page.insertWidget(0, self.formulaire, 1)
        self.message.setText(" ")
        grandir_si_besoin(self)
        self._sans_curseur()

    def contact(self) -> Contact:
        return self.formulaire.contact()

    def _valider(self) -> None:
        erreur = self.formulaire.erreur()
        if erreur:
            self.message.setText(erreur)
            return
        self.accept()
