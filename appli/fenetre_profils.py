"""Fenêtre « Gérer les profils » : les changements se font sur une copie et ne comptent qu'après « Enregistrer »."""

import time

from PyQt6.QtCore import QModelIndex, QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFontMetrics, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QAbstractItemView, QDialog, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLayout, QLineEdit, QListWidget,
    QListWidgetItem, QPushButton, QStyledItemDelegate, QVBoxLayout, QWidget,
)

from .annuaire import Annuaire, ErreurAnnuaire, LONGUEUR_NOM_PROFIL
from .dialogues_annuaire import confirmer
from .liste_contacts import _d
from .theme import COULEUR_ERREUR

# Rôles des données d'une ligne : nom du profil, texte « (N contacts) », profil actuellement chargé
ROLE_NOM = Qt.ItemDataRole.UserRole
ROLE_COMPTE = Qt.ItemDataRole.UserRole + 1
ROLE_ACTIF = Qt.ItemDataRole.UserRole + 2
ROLE_EDITION = Qt.ItemDataRole.UserRole + 3

# Mise en page d'une ligne : marge, colonne réservée à la coche (la même pour toutes les lignes, d'où l'alignement des noms)
MARGE = 8
LARGEUR_COCHE = 24
# Un deuxième clic en moins d'une seconde est un double-clic : il ne renomme pas
DELAI_DOUBLE_CLIC_S = 1.0
# Durée d'affichage d'un message d'erreur, en millisecondes
DUREE_MESSAGE_MS = 5000
# Nombre maximal de modifications mémorisées pour « annuler »
PROFONDEUR_HISTORIQUE = 100


class DelegueProfil(QStyledItemDelegate):
    """Dessine « ✔ Nom   (N contacts) » avec la coche dans une colonne fixe, et édite seulement le nom."""

    # Émis à la validation du nom édité : (ligne, texte saisi)
    renomme = pyqtSignal(int, str)

    def paint(self, peintre, option, index: QModelIndex) -> None:
        selectionne = self.parent().selectionModel().isSelected(index)
        peintre.save()
        if selectionne:
            peintre.fillRect(option.rect, option.palette.highlight())
        peintre.setPen(option.palette.highlightedText().color() if selectionne else option.palette.text().color())
        peintre.setFont(option.font)
        mesure = QFontMetrics(option.font)
        zone = option.rect
        haut, hauteur = zone.top(), zone.height()
        gauche = zone.left() + MARGE
        alignement = _d(Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignVCenter)
        if index.data(ROLE_ACTIF):
            peintre.drawText(QRect(gauche, haut, LARGEUR_COCHE, hauteur), alignement, "✔")
        nom = index.data(ROLE_NOM) or ""
        x = gauche + LARGEUR_COCHE
        largeur_nom = mesure.horizontalAdvance(nom)
        peintre.drawText(QRect(x, haut, largeur_nom + 2, hauteur), alignement, nom)
        if index.data(ROLE_EDITION):
            # Pendant le renommage, le compte se place juste après le cadre de saisie
            x_compte = x - 4 + self.largeur_editeur(nom, option.font) + 8
        else:
            x_compte = x + mesure.horizontalAdvance(nom + "   ")
        peintre.drawText(QRect(x_compte, haut, zone.right() - x_compte, hauteur), alignement, index.data(ROLE_COMPTE) or "")
        peintre.restore()

    def zone_nom(self, rect: QRect, nom: str, police) -> tuple[int, int]:
        """Abscisses (début, fin) de la zone du nom : de la fin de la colonne de la coche jusqu'à la parenthèse du compte."""
        debut = rect.left() + MARGE + LARGEUR_COCHE
        return debut, debut + QFontMetrics(police).horizontalAdvance(nom + "   ")

    @staticmethod
    def largeur_editeur(nom: str, police) -> int:
        return max(160, QFontMetrics(police).horizontalAdvance(nom) + 40)

    def createEditor(self, parent, option, index):
        editeur = QLineEdit(parent)
        # Cadre noir, texte et curseur blancs (lisible sur la ligne bleue)
        editeur.setStyleSheet(
            "QLineEdit { background-color: #000000; color: #ffffff; border: 1px solid #000000; border-radius: 0px;"
            " padding: 0px 4px; font-size: 10pt; selection-background-color: #3d6fb3; }")
        index.model().setData(index, True, ROLE_EDITION)
        editeur.setMaxLength(LONGUEUR_NOM_PROFIL)
        return editeur

    def setEditorData(self, editeur, index) -> None:
        editeur.setText(index.data(ROLE_NOM) or "")
        editeur.selectAll()

    def updateEditorGeometry(self, editeur, option, index) -> None:
        nom = index.data(ROLE_NOM) or ""
        debut, _fin = self.zone_nom(option.rect, nom, option.font)
        largeur = self.largeur_editeur(nom, option.font)
        editeur.setGeometry(debut - 4, option.rect.top() + 1, largeur, option.rect.height() - 2)

    def destroyEditor(self, editeur, index) -> None:
        if index.isValid():
            index.model().setData(index, False, ROLE_EDITION)
        super().destroyEditor(editeur, index)

    def setModelData(self, editeur, modele, index) -> None:
        # Le nom n'est pas écrit ici : la fenêtre le vérifie, puis l'applique à sa copie de travail
        self.renomme.emit(index.row(), editeur.text())


class ListeProfils(QListWidget):
    """Liste des profils. Un clic sur le nom d'une ligne déjà choisie lance le renommage (comme dans un explorateur de fichiers),
    sauf s'il s'agit d'un double-clic : le deuxième clic doit venir plus d'une seconde après le premier."""

    # Émis quand on lâche une ligne : (ligne d'origine, ligne d'arrivée)
    deplace = pyqtSignal(int, int)

    def __init__(self) -> None:
        super().__init__()
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.IgnoreAction)
        self.delegue = DelegueProfil(self)
        self.setItemDelegate(self.delegue)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._dernier_clic = 0.0
        self._minuteur = QTimer(self)
        self._minuteur.setSingleShot(True)
        self._minuteur.setInterval(int(DELAI_DOUBLE_CLIC_S * 1000))
        self._minuteur.timeout.connect(self._lancer_renommage)
        self.itemSelectionChanged.connect(self._minuteur.stop)

    def renommer_ligne_courante(self) -> None:
        """Lance tout de suite l'édition du nom de la ligne choisie (bouton « Renommer », touche F2)."""
        self._minuteur.stop()
        element = self.currentItem()
        if element is not None:
            self.editItem(element)

    def _lancer_renommage(self) -> None:
        self.renommer_ligne_courante()

    def mousePressEvent(self, evenement) -> None:
        maintenant = time.monotonic()
        double = (maintenant - self._dernier_clic) < DELAI_DOUBLE_CLIC_S
        self._dernier_clic = maintenant
        element = self.itemAt(evenement.position().toPoint())
        # Un nouveau clic annule un renommage en attente (c'était un double-clic)
        self._minuteur.stop()
        sur_nom = False
        if element is not None and element.isSelected() and element is self.currentItem() and not double:
            debut, fin = self.delegue.zone_nom(self.visualItemRect(element), element.data(ROLE_NOM) or "", self.font())
            sur_nom = debut <= evenement.position().x() <= fin
        super().mousePressEvent(evenement)
        if sur_nom:
            # Le renommage démarre si aucun deuxième clic ne vient pendant l'attente
            self._minuteur.start()

    def startDrag(self, actions) -> None:
        self._minuteur.stop()
        super().startDrag(actions)

    def dropEvent(self, evenement) -> None:
        """Le déplacement est fait par la fenêtre (copie de travail, annulable) : Qt ne déplace rien lui-même."""
        self._minuteur.stop()
        source = self.currentRow()
        y = evenement.position().toPoint()
        cible = self.row(self.itemAt(y)) if self.itemAt(y) is not None else self.count() - 1
        evenement.ignore()
        if source >= 0 and cible >= 0 and cible != source:
            self.deplace.emit(source, cible)

    def mouseDoubleClickEvent(self, evenement) -> None:
        # Le double-clic ne fait rien (et annule le renommage que le premier clic avait mis en attente)
        self._minuteur.stop()
        evenement.accept()


class _DialogueNom(QDialog):
    """Demande le nom d'un nouveau profil ; en cas de nom refusé (déjà pris, vide…), elle reste ouverte et explique pourquoi."""

    def __init__(self, parent: QWidget, titre: str, question: str, verifier) -> None:
        super().__init__(parent)
        self.setWindowTitle(titre)
        self.setModal(True)
        # Fonction qui lève ErreurAnnuaire si le nom est refusé
        self._verifier = verifier
        self.nom = ""
        self._champ = QLineEdit()
        self._champ.setMaxLength(LONGUEUR_NOM_PROFIL)
        self._erreur = QLabel("")
        self._erreur.setStyleSheet(f"color: {COULEUR_ERREUR};")
        self._erreur.setWordWrap(True)
        self._champ.textEdited.connect(lambda _t: self._erreur.setText(""))
        ok, annuler = QPushButton("OK"), QPushButton("Annuler")
        for bouton in (ok, annuler):
            bouton.setObjectName("petit")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        annuler.clicked.connect(self.reject)
        boutons = QHBoxLayout()
        boutons.addStretch()
        boutons.addWidget(ok)
        boutons.addWidget(annuler)
        page = QVBoxLayout(self)
        page.setContentsMargins(16, 14, 16, 14)
        page.setSpacing(8)
        etiquette = QLabel(question)
        page.addWidget(etiquette)
        # Cadre de saisie à la même taille de police que la question (et donc plus bas que le grand cadre du thème)
        points = etiquette.font().pointSizeF()
        taille = f"{points}pt" if points > 0 else f"{etiquette.font().pixelSize()}px"
        self._champ.setStyleSheet(f"QLineEdit {{ font-size: {taille}; padding: 2px 6px; border-width: 1px; }}")
        page.addWidget(self._champ)
        page.addWidget(self._erreur)
        page.addLayout(boutons)
        self.setMinimumWidth(320)

    def accept(self) -> None:
        try:
            self._verifier(self._champ.text())
        except ErreurAnnuaire as erreur:
            # Nom refusé : la fenêtre reste ouverte pour qu'on le corrige
            self._erreur.setText(str(erreur))
            self._champ.setFocus()
            return
        self.nom = self._champ.text()
        super().accept()


class FenetreProfils(QDialog):
    """Liste des profils et boutons Créer, Renommer, Copier, Dupliquer, Vider, Supprimer ; ▲ ▼ pour l'ordre, ← → pour annuler / refaire."""

    def __init__(self, parent: QWidget, annuaire: Annuaire, apres_changement) -> None:
        super().__init__(parent)
        self.setWindowTitle("Gérer les profils")
        self.setModal(True)
        self._annuaire = annuaire
        # Copie de travail : l'annuaire réel n'est touché qu'au clic sur « Enregistrer »
        self._brouillon = annuaire.brouillon()
        # Historique : états précédents (pour annuler) et états annulés (pour refaire)
        self._annuler: list[tuple] = []
        self._refaire: list[tuple] = []
        # Fonction appelée après l'enregistrement (pour que les listes et menus se remettent à jour)
        self._apres_changement = apres_changement

        self._liste = ListeProfils()
        self._liste.setMinimumHeight(140)
        self._liste.itemSelectionChanged.connect(self._mettre_a_jour_boutons)
        self._liste.delegue.renomme.connect(self._nom_edite)
        self._liste.deplace.connect(self._deplacer_vers)
        self.bouton_monter = self._bouton("▲", lambda: self._deplacer(-1))
        self.bouton_descendre = self._bouton("▼", lambda: self._deplacer(1))
        for bouton in (self.bouton_monter, self.bouton_descendre):
            bouton.setFixedWidth(34)
        fleches = QVBoxLayout()
        fleches.addStretch()
        fleches.addWidget(self.bouton_monter)
        fleches.addWidget(self.bouton_descendre)
        fleches.addStretch()
        centre = QHBoxLayout()
        centre.addWidget(self._liste, 1)
        centre.addLayout(fleches)
        # Message d'erreur sous les boutons : il disparaît seul au bout de 5 secondes
        self.message = QLabel("")
        self.message.setWordWrap(True)
        self.message.setStyleSheet(f"color: {COULEUR_ERREUR};")
        self._minuteur_message = QTimer(self)
        self._minuteur_message.setSingleShot(True)
        self._minuteur_message.timeout.connect(lambda: self.message.setText(""))

        self.bouton_creer = self._bouton("Créer", self._creer)
        self.bouton_renommer = self._bouton("Renommer", self._liste.renommer_ligne_courante)
        self.bouton_copier = self._bouton("Copier", self._copier)
        self.bouton_dupliquer = self._bouton("Dupliquer", self._dupliquer)
        self.bouton_vider = self._bouton("Vider", self._vider)
        self.bouton_supprimer = self._bouton("Supprimer", self._supprimer)
        self.bouton_enregistrer = self._bouton("Enregistrer", self._enregistrer)
        self.bouton_defaire = self._bouton("←", self._defaire)
        self.bouton_refaire = self._bouton("→", self._refaire_modif)
        self.bouton_defaire.setToolTip("Annuler la dernière modification (Ctrl+Z)")
        self.bouton_refaire.setToolTip("Refaire la modification annulée (Ctrl+Y)")
        for bouton in (self.bouton_defaire, self.bouton_refaire):
            bouton.setFixedWidth(40)
        self.bouton_fermer = self._bouton("Fermer", self.close)
        # « Enregistrer » garde sa place quand il est caché : les flèches restent au centre
        politique = self.bouton_enregistrer.sizePolicy()
        politique.setRetainSizeWhenHidden(True)
        self.bouton_enregistrer.setSizePolicy(politique)

        # Une seule ligne de boutons : sa largeur fixe la largeur minimale de la fenêtre
        boutons = QHBoxLayout()
        boutons.setSpacing(6)
        for bouton in (self.bouton_creer, self.bouton_renommer, self.bouton_copier, self.bouton_dupliquer, self.bouton_vider, self.bouton_supprimer):
            boutons.addWidget(bouton)
        # Pied : Enregistrer à gauche, ← → au centre (à la hauteur de Fermer), Fermer à droite
        centre_pied = QHBoxLayout()
        centre_pied.setSpacing(6)
        centre_pied.addWidget(self.bouton_defaire)
        centre_pied.addWidget(self.bouton_refaire)
        pied = QGridLayout()
        pied.addWidget(self.bouton_enregistrer, 0, 0, Qt.AlignmentFlag.AlignLeft)
        pied.addLayout(centre_pied, 0, 1, Qt.AlignmentFlag.AlignHCenter)
        pied.addWidget(self.bouton_fermer, 0, 2, Qt.AlignmentFlag.AlignRight)
        for colonne in range(3):
            pied.setColumnStretch(colonne, 1)

        page = QVBoxLayout(self)
        page.setContentsMargins(16, 14, 16, 14)
        page.setSpacing(8)
        page.addLayout(centre)
        page.addLayout(boutons)
        page.addWidget(self.message)
        page.addLayout(pied)
        # La fenêtre ne peut pas devenir plus étroite que sa ligne de boutons
        page.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

        # Raccourcis : F2 renomme, Ctrl+Z annule, Ctrl+Y refait
        QShortcut(QKeySequence("F2"), self, activated=self._liste.renommer_ligne_courante)
        QShortcut(QKeySequence("Ctrl+Z"), self, activated=self._defaire)
        QShortcut(QKeySequence("Ctrl+Y"), self, activated=self._refaire_modif)
        # Autres raccourcis : chacun agit seulement si le bouton correspondant est actif
        for touches, bouton in (
            ("Ctrl+S", self.bouton_enregistrer), ("Ctrl+N", self.bouton_creer), ("Ctrl+R", self.bouton_renommer),
            ("Ctrl+C", self.bouton_copier), ("Ctrl+D", self.bouton_dupliquer), ("Shift+Del", self.bouton_vider),
            ("Del", self.bouton_supprimer), ("Shift+Up", self.bouton_monter), ("Shift+Down", self.bouton_descendre),
        ):
            QShortcut(QKeySequence(touches), self, activated=lambda b=bouton: self._raccourci(b))
        QShortcut(QKeySequence("Ctrl+W"), self, activated=self.close)
        self._remplir(self._brouillon.indice_actif)
        self._rafraichir_pied()

    def _raccourci(self, bouton: QPushButton) -> None:
        """Appuie sur le bouton, sauf pendant le renommage en place (les touches servent alors à la saisie)."""
        if self._liste.state() == QAbstractItemView.State.EditingState:
            return
        if bouton.isEnabled() and bouton.isVisible():
            bouton.click()

    def _bouton(self, texte: str, action) -> QPushButton:
        bouton = QPushButton(texte)
        bouton.setObjectName("petit")
        bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        bouton.clicked.connect(lambda _c=False: action())
        return bouton

    @property
    def _modifie(self) -> bool:
        """Vrai tant qu'il reste des modifications à enregistrer."""
        return bool(self._annuler)

    # ---------- Affichage ----------

    def _remplir(self, selection: int) -> None:
        """Recharge la liste (nom, nombre de contacts, coche sur le profil chargé) et choisit une ligne."""
        self._liste.clear()
        for position, nom in enumerate(self._brouillon.noms_profils):
            element = QListWidgetItem()
            element.setData(ROLE_NOM, nom)
            element.setData(ROLE_COMPTE, self._brouillon.texte_nombre_contacts(position))
            element.setData(ROLE_ACTIF, position == self._brouillon.indice_actif)
            element.setFlags(element.flags() | Qt.ItemFlag.ItemIsEditable)
            self._liste.addItem(element)
        self._liste.setCurrentRow(max(0, min(selection, self._liste.count() - 1)))
        self._mettre_a_jour_boutons()

    def _mettre_a_jour_boutons(self) -> None:
        ligne, total = self._liste.currentRow(), self._liste.count()
        choisi = ligne >= 0
        for bouton in (self.bouton_renommer, self.bouton_dupliquer, self.bouton_vider):
            bouton.setEnabled(choisi)
        self.bouton_copier.setEnabled(choisi and total > 1)
        self.bouton_supprimer.setEnabled(choisi and total > 1)
        self.bouton_monter.setEnabled(choisi and ligne > 0)
        self.bouton_descendre.setEnabled(choisi and ligne < total - 1)

    def _rafraichir_pied(self) -> None:
        """« Enregistrer » n'existe que s'il y a des changements ; « Fermer » devient « Annuler » dans ce cas ; ← → selon l'historique."""
        self.bouton_enregistrer.setVisible(self._modifie)
        self.bouton_fermer.setText("Annuler" if self._modifie else "Fermer")
        self.bouton_defaire.setEnabled(bool(self._annuler))
        self.bouton_refaire.setEnabled(bool(self._refaire))

    def _montrer(self, texte: str) -> None:
        """Affiche un message d'erreur sous les boutons pendant 5 secondes."""
        self.message.setText(texte)
        if texte:
            self._minuteur_message.start(DUREE_MESSAGE_MS)

    # ---------- Modifications (sur la copie de travail) ----------

    def _essayer(self, action) -> None:
        """Exécute une modification ; si elle réussit, elle est mémorisée (pour annuler) et la fenêtre se met à jour."""
        avant = self._brouillon.etat()
        try:
            selection = action()
        except (ErreurAnnuaire, OSError) as erreur:
            self._montrer(str(erreur))
            return
        self._annuler.append(avant)
        del self._annuler[:-PROFONDEUR_HISTORIQUE]
        self._refaire.clear()
        self._remplir(selection)
        self._rafraichir_pied()
        self._montrer("")

    def _creer(self) -> None:
        def verifier(nom: str) -> None:
            self._brouillon._nom_valide(nom, exclure=None)
        boite = _DialogueNom(self, "Créer un profil", "Nom du nouveau profil :", verifier)
        if boite.exec() == QDialog.DialogCode.Accepted:
            self._essayer(lambda: self._brouillon.creer_profil(boite.nom))

    def _nom_edite(self, ligne: int, texte: str) -> None:
        """Le nom d'une ligne a été modifié sur place : il est vérifié, puis appliqué à la copie de travail."""
        # Reporté d'un instant : la liste est reconstruite, ce qui ne doit pas se faire pendant la fermeture de l'éditeur
        QTimer.singleShot(0, lambda: self._appliquer_nom(ligne, texte))

    def _appliquer_nom(self, ligne: int, texte: str) -> None:
        if ligne >= len(self._brouillon.noms_profils) or " ".join(texte.split()) == self._brouillon.noms_profils[ligne]:
            return
        def renommer() -> int:
            # Un nom refusé laisse l'ancien nom en place (rien n'a changé) et le message s'affiche sous les boutons
            self._brouillon.renommer_profil(ligne, texte)
            return ligne
        self._essayer(renommer)

    def _copier(self) -> None:
        source = self._liste.currentRow()
        noms = self._brouillon.noms_profils
        autres = [n for i, n in enumerate(noms) if i != source]
        choix, ok = QInputDialog.getItem(self, "Copier le profil", f"Copier « {noms[source]} » vers :", autres, 0, False)
        if not ok:
            return
        cible = noms.index(choix)
        def copier() -> int:
            self._brouillon.copier_profil(source, cible)
            return cible
        self._essayer(copier)

    def _dupliquer(self) -> None:
        self._essayer(lambda: self._brouillon.dupliquer_profil(self._liste.currentRow()))

    def _vider(self) -> None:
        ligne = self._liste.currentRow()
        def vider() -> int:
            self._brouillon.vider_profil(ligne)
            return ligne
        self._essayer(vider)

    def _supprimer(self) -> None:
        ligne = self._liste.currentRow()
        def supprimer() -> int:
            self._brouillon.supprimer_profil(ligne)
            return ligne
        self._essayer(supprimer)

    def _deplacer(self, decalage: int) -> None:
        self._essayer(lambda: self._brouillon.deplacer_profil(self._liste.currentRow(), decalage))

    def _deplacer_vers(self, source: int, cible: int) -> None:
        """Glisser-déposer : le profil passe à la position de la ligne où il est lâché."""
        def deplacer() -> int:
            position = source
            while position != cible:
                position = self._brouillon.deplacer_profil(position, 1 if cible > position else -1)
            return cible
        self._essayer(deplacer)

    # ---------- Annuler / refaire ----------

    def _defaire(self) -> None:
        """Revient à l'état précédent de la copie de travail."""
        if not self._annuler:
            return
        self._refaire.append(self._brouillon.etat())
        self._brouillon.restaurer(self._annuler.pop())
        self._apres_historique()

    def _refaire_modif(self) -> None:
        """Rétablit la modification qui vient d'être annulée."""
        if not self._refaire:
            return
        self._annuler.append(self._brouillon.etat())
        self._brouillon.restaurer(self._refaire.pop())
        self._apres_historique()

    def _apres_historique(self) -> None:
        self._remplir(self._liste.currentRow())
        self._rafraichir_pied()
        self._montrer("")

    # ---------- Enregistrement ----------

    def _enregistrer(self) -> None:
        """Après confirmation, applique la copie de travail à l'annuaire réel."""
        if not confirmer(self, "Appliquer les modifications ?", "Appliquer les modifications ?", oui="Oui", non="Non"):
            return
        try:
            self._annuaire.appliquer_brouillon(self._brouillon)
        except OSError as erreur:
            self._montrer(f"Enregistrement impossible : {erreur.strerror or erreur}")
            return
        # Nouvelle copie de travail (l'ancienne appartient maintenant à l'annuaire réel), historique remis à zéro
        self._brouillon = self._annuaire.brouillon()
        self._annuler.clear()
        self._refaire.clear()
        self._remplir(self._liste.currentRow())
        self._rafraichir_pied()
        self._apres_changement()
