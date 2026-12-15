"""Fenêtre de création / modification d'un contact (utilisée par Ajouter, Modifier et Enregistrer)."""

from PyQt6.QtCore import QRegularExpression, Qt
from PyQt6.QtGui import QRegularExpressionValidator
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
    QVBoxLayout,
    QWidget,
)

from .contact import LONGUEUR_NOTE, LONGUEUR_TEXTE, MAX_EMAILS, MAX_NUMEROS, TYPES_NUMERO, Contact
from .numero import LONGUEUR_MAX, filtrer, formater
from .theme import COULEUR_AVERTISSEMENT, COULEUR_ERREUR


class _LigneNumero(QWidget):
    """Une ligne de numéro : bouton radio « numéro par défaut », type, numéro, bouton ✕."""

    def __init__(self, type_numero: str, numero: str) -> None:
        super().__init__()
        self.radio = QRadioButton()
        self.radio.setToolTip("Numéro appelé directement quand on clique sur « Appeler »")
        self.type = QComboBox()
        self.type.addItems(TYPES_NUMERO)
        self.type.setCurrentText(type_numero if type_numero in TYPES_NUMERO else "autre")
        self.numero = QLineEdit(formater(numero))
        self.numero.setObjectName("champ_form")
        self.numero.setMaxLength(LONGUEUR_MAX * 2)
        self.numero.setPlaceholderText("Numéro")
        # Seuls les caractères d'un numéro de téléphone (et l'espace d'affichage) sont acceptés
        self.numero.setValidator(QRegularExpressionValidator(QRegularExpression(r"[0-9+*# ]*")))
        self.numero.editingFinished.connect(self._mettre_en_forme)
        self.retirer = QPushButton("✕")
        self.retirer.setObjectName("icone")
        self.retirer.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.retirer.setToolTip("Retirer ce numéro")
        ligne = QHBoxLayout(self)
        ligne.setContentsMargins(0, 0, 0, 0)
        ligne.setSpacing(8)
        ligne.addWidget(self.radio)
        ligne.addWidget(self.type)
        ligne.addWidget(self.numero, 1)
        ligne.addWidget(self.retirer)

    def _mettre_en_forme(self) -> None:
        """Espace le numéro pour l'affichage (« 01 23 45 67 89 »)."""
        self.numero.setText(formater(filtrer(self.numero.text())))

    def valeur(self) -> dict:
        return {"type": self.type.currentText(), "numero": filtrer(self.numero.text())}


class _LigneEmail(QWidget):
    """Une ligne d'adresse e-mail avec son bouton ✕."""

    def __init__(self, adresse: str) -> None:
        super().__init__()
        self.adresse = QLineEdit(adresse)
        self.adresse.setObjectName("champ_form")
        self.adresse.setMaxLength(LONGUEUR_TEXTE)
        self.adresse.setPlaceholderText("Adresse e-mail")
        self.retirer = QPushButton("✕")
        self.retirer.setObjectName("icone")
        self.retirer.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.retirer.setToolTip("Retirer cette adresse")
        ligne = QHBoxLayout(self)
        ligne.setContentsMargins(0, 0, 0, 0)
        ligne.setSpacing(8)
        ligne.addWidget(self.adresse, 1)
        ligne.addWidget(self.retirer)


class FenetreContact(QDialog):
    """Formulaire du contact : identité, numéros (avec le numéro par défaut), e-mails, note."""

    def __init__(self, parent, contact: Contact, titre: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(titre)
        self.setModal(True)
        self._origine = contact
        self._lignes_numeros: list[_LigneNumero] = []
        self._lignes_emails: list[_LigneEmail] = []
        # Un seul bouton radio coché parmi tous les numéros et la ligne « Aucun »
        self._groupe = QButtonGroup(self)
        self._groupe.setExclusive(True)

        # Identité
        self.prenom = self._champ(contact.prenom, "Prénom")
        self.nom = self._champ(contact.nom, "Nom")
        self.societe = self._champ(contact.societe, "Société")
        for champ in (self.prenom, self.nom, self.societe):
            champ.textChanged.connect(self._mettre_a_jour_conseil)
        identite = QGridLayout()
        identite.setHorizontalSpacing(10)
        identite.setVerticalSpacing(6)
        for ligne, (texte, champ) in enumerate((("Prénom", self.prenom), ("Nom", self.nom), ("Société", self.societe))):
            identite.addWidget(QLabel(texte), ligne, 0)
            identite.addWidget(champ, ligne, 1)
        identite.setColumnStretch(1, 1)
        # Conseil affiché tant que le contact n'a ni nom, ni prénom, ni société
        self.conseil = QLabel("Sans nom, ce contact sera rangé tout en haut de la liste, dans « Sans nom ». Pense à lui donner un nom.")
        self.conseil.setWordWrap(True)
        self.conseil.setStyleSheet(f"color: {COULEUR_AVERTISSEMENT}; font-size: 9pt;")

        self.bouton_ajouter_email = QPushButton("+ E-mail")
        self.bouton_ajouter_email.setObjectName("petit")
        self.bouton_ajouter_email.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.bouton_ajouter_email.clicked.connect(lambda _c=False: self._ajouter_email("", focus=True))
        # Numéros : une ligne par numéro, puis « Aucun »
        self._zone_numeros = QVBoxLayout()
        self._zone_numeros.setSpacing(6)
        self.radio_aucun = QRadioButton("Aucun (choisir à chaque appel)")
        self._groupe.addButton(self.radio_aucun)
        self.bouton_ajouter_numero = QPushButton("+ Numéro")
        self.bouton_ajouter_numero.setObjectName("petit")
        self.bouton_ajouter_numero.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.bouton_ajouter_numero.clicked.connect(lambda _c=False: self._ajouter_numero("mobile", "", coche=False, focus=True))
        for numero in contact.numeros:
            self._ajouter_numero(numero["type"], numero["numero"])
        if not self._lignes_numeros:
            self._ajouter_numero("mobile", "")
        if 0 <= contact.defaut < len(self._lignes_numeros):
            self._lignes_numeros[contact.defaut].radio.setChecked(True)
        else:
            self.radio_aucun.setChecked(True)

        # E-mails
        self._zone_emails = QVBoxLayout()
        self._zone_emails.setSpacing(6)
        for adresse in contact.emails:
            self._ajouter_email(adresse)
        if not self._lignes_emails:
            self._ajouter_email("")

        # Note
        self.note = QPlainTextEdit(contact.note)
        self.note.setObjectName("champ_form")
        self.note.setFixedHeight(64)
        self.note.setPlaceholderText("Note")
        self.note.textChanged.connect(self._limiter_note)

        # Boutons du bas et message d'erreur
        self.message = QLabel("")
        self.message.setStyleSheet(f"color: {COULEUR_ERREUR};")
        self.message.setWordWrap(True)
        self.message.setVisible(False)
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

        titre_numeros = QHBoxLayout()
        titre_numeros.addWidget(self._titre("Numéros"))
        titre_numeros.addWidget(QLabel("(le rond coché = numéro appelé directement)"))
        titre_numeros.addStretch()
        titre_numeros.addWidget(self.bouton_ajouter_numero)
        titre_emails = QHBoxLayout()
        titre_emails.addWidget(self._titre("E-mails"))
        titre_emails.addStretch()
        titre_emails.addWidget(self.bouton_ajouter_email)

        page = QVBoxLayout(self)
        page.setContentsMargins(16, 14, 16, 14)
        page.setSpacing(8)
        page.addLayout(identite)
        page.addWidget(self.conseil)
        page.addSpacing(6)
        page.addLayout(titre_numeros)
        page.addLayout(self._zone_numeros)
        page.addWidget(self.radio_aucun)
        page.addSpacing(6)
        page.addLayout(titre_emails)
        page.addLayout(self._zone_emails)
        page.addSpacing(6)
        page.addWidget(self._titre("Note"))
        page.addWidget(self.note)
        page.addWidget(self.message)
        page.addLayout(boutons)
        self.setMinimumWidth(460)
        self._mettre_a_jour_conseil()
        self._mettre_a_jour_boutons_ajout()
        # Le curseur démarre dans le champ du prénom
        self.prenom.setFocus()

    # ---------- Création des éléments ----------

    def _champ(self, texte: str, indication: str) -> QLineEdit:
        champ = QLineEdit(texte)
        champ.setObjectName("champ_form")
        champ.setMaxLength(LONGUEUR_TEXTE)
        champ.setPlaceholderText(indication)
        return champ

    def _titre(self, texte: str) -> QLabel:
        titre = QLabel(texte)
        titre.setObjectName("titre")
        return titre

    def _ajouter_numero(self, type_numero: str, numero: str, coche: bool = False, focus: bool = False) -> None:
        if len(self._lignes_numeros) >= MAX_NUMEROS:
            return
        ligne = _LigneNumero(type_numero, numero)
        self._groupe.addButton(ligne.radio)
        ligne.radio.setChecked(coche)
        ligne.retirer.clicked.connect(lambda _c=False, l=ligne: self._retirer_numero(l))
        self._lignes_numeros.append(ligne)
        self._zone_numeros.addWidget(ligne)
        self._mettre_a_jour_boutons_ajout()
        if focus:
            ligne.numero.setFocus()

    def _retirer_numero(self, ligne: _LigneNumero) -> None:
        # La dernière ligne n'est pas supprimée : elle est seulement vidée
        if len(self._lignes_numeros) == 1:
            ligne.numero.clear()
            if ligne.radio.isChecked():
                self.radio_aucun.setChecked(True)
            return
        if ligne.radio.isChecked():
            self.radio_aucun.setChecked(True)
        self._groupe.removeButton(ligne.radio)
        self._lignes_numeros.remove(ligne)
        self._zone_numeros.removeWidget(ligne)
        ligne.deleteLater()
        self._mettre_a_jour_boutons_ajout()

    def _ajouter_email(self, adresse: str, focus: bool = False) -> None:
        if len(self._lignes_emails) >= MAX_EMAILS:
            return
        ligne = _LigneEmail(adresse)
        ligne.retirer.clicked.connect(lambda _c=False, l=ligne: self._retirer_email(l))
        self._lignes_emails.append(ligne)
        self._zone_emails.addWidget(ligne)
        self._mettre_a_jour_boutons_ajout()
        if focus:
            ligne.adresse.setFocus()

    def _retirer_email(self, ligne: _LigneEmail) -> None:
        if len(self._lignes_emails) == 1:
            ligne.adresse.clear()
            return
        self._lignes_emails.remove(ligne)
        self._zone_emails.removeWidget(ligne)
        ligne.deleteLater()
        self._mettre_a_jour_boutons_ajout()

    def _mettre_a_jour_boutons_ajout(self) -> None:
        self.bouton_ajouter_numero.setEnabled(len(self._lignes_numeros) < MAX_NUMEROS)
        self.bouton_ajouter_email.setEnabled(len(self._lignes_emails) < MAX_EMAILS)

    def _mettre_a_jour_conseil(self) -> None:
        """Montre le conseil tant qu'il n'y a ni prénom, ni nom, ni société."""
        sans_nom = not (self.prenom.text().strip() or self.nom.text().strip() or self.societe.text().strip())
        self.conseil.setVisible(sans_nom)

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

    def _valider(self) -> None:
        """Refuse seulement un contact entièrement vide ; un contact sans nom est permis (avec un conseil)."""
        contact = self.contact()
        if not (contact.prenom or contact.nom or contact.societe or contact.numeros or contact.emails or contact.note):
            self.message.setText("Le contact est vide : remplis au moins un champ.")
            self.message.setVisible(True)
            return
        self.accept()
