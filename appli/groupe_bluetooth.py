"""Groupe « Équipements Bluetooth » de la page Paramètres : liste des téléphones de Sarah et boutons associés."""

import threading
from html import escape

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QComboBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QToolTip, QVBoxLayout, QWidget

from . import bluetooth
from .config import Config
from .etats import ETAT_REPOS
from .reseau import ERREUR, OK, Resultat
from .theme import COULEUR_AVERTISSEMENT, COULEUR_ERREUR, COULEUR_OK


class _Signaux(QObject):
    """Porte le signal émis par les tâches de fond quand elles ont terminé."""

    # Émis avec le nom de la tâche et son résultat
    fini = pyqtSignal(str, object)


def _vert(texte: str) -> str:
    """Texte vert (réussite)."""
    return f'<span style="color:{COULEUR_OK}">{escape(texte)}</span>'


def _resultat_en_texte(resultat: Resultat) -> str:
    """Texte coloré selon le niveau du résultat."""
    couleur = COULEUR_OK if resultat.niveau == OK else COULEUR_ERREUR
    return f'<span style="color:{couleur}">{escape(resultat.message)}</span>'


# Durée d'affichage du message « Liste à jour », en millisecondes
DUREE_MESSAGE_LISTE = 3000

# Délai avant l'affichage de l'info-bulle (adresse du téléphone), en millisecondes
DELAI_INFO_BULLE = 1500

# Texte le plus large attendu dans la liste : sert à fixer la largeur du cadre (35 grands caractères)
TEXTE_LARGEUR_LISTE = "M" * 35

class ListeTelephones(QComboBox):
    """Liste déroulante qui montre l'adresse du téléphone sélectionné quand la souris reste immobile dessus."""

    def __init__(self) -> None:
        super().__init__()
        # Reçoit les mouvements de souris même sans bouton enfoncé
        self.setMouseTracking(True)
        # Minuteur de l'info-bulle : il repart à chaque mouvement de la souris
        self._minuteur = QTimer(self)
        self._minuteur.setSingleShot(True)
        self._minuteur.setInterval(DELAI_INFO_BULLE)
        self._minuteur.timeout.connect(self._montrer_info_bulle)

    def _montrer_info_bulle(self) -> None:
        """Affiche l'adresse du téléphone sélectionné près de la souris."""
        adresse = self.currentData()
        if adresse:
            QToolTip.showText(QCursor.pos(), adresse, self)

    def mouseMoveEvent(self, evenement) -> None:
        """La souris bouge : on cache l'info-bulle et on repart pour 1,5 s d'immobilité."""
        QToolTip.hideText()
        self._minuteur.start()
        super().mouseMoveEvent(evenement)

    def mousePressEvent(self, evenement) -> None:
        """Un clic (ouverture de la liste) annule l'info-bulle."""
        self._minuteur.stop()
        QToolTip.hideText()
        super().mousePressEvent(evenement)

    def leaveEvent(self, evenement) -> None:
        """La souris quitte la liste : plus d'info-bulle."""
        self._minuteur.stop()
        QToolTip.hideText()
        super().leaveEvent(evenement)


class GroupeBluetooth(QWidget):
    """Liste des téléphones connus de Sarah (copie de ceux de l'ordinateur) et boutons Utiliser, Défaut, Connecter, Rafraîchir."""

    # Émis quand l'utilisateur déconnecte un téléphone (la reconnexion automatique s'arrête) ou demande sa connexion (elle reprend)
    deconnexion_voulue = pyqtSignal(str)
    connexion_voulue = pyqtSignal(str)

    def __init__(self, config: Config) -> None:
        super().__init__()
        # Réglages enregistrés sur disque
        self._config = config
        # Vrai pendant un appel (sonnerie comprise) : connecter et déconnecter sont alors bloqués
        self._appel_en_cours = False
        # Vrai pendant une connexion ou déconnexion, et pendant une mise à jour de la liste
        self._connexion_en_cours = False
        # Vrai si l'action en cours est une déconnexion (pour afficher le bon message)
        self._deconnexion_en_cours = False
        self._synchro_en_cours = False
        # Le téléphone sélectionné est-il connecté à l'ordinateur ? (None = on ne sait pas encore)
        self._connecte: bool | None = None
        # Messages affichés à côté des boutons (effacés quand la sélection change)
        self._message_utiliser = ""
        self._message_defaut = ""
        self._message_connexion = ""
        # Au premier passage, le téléphone par défaut devient le téléphone utilisé
        self._premiere_synchro = True
        # Relie les tâches de fond à ce groupe
        self._signaux = _Signaux()
        self._signaux.fini.connect(self._tache_finie)

        # ---------- Éléments ----------
        titre = QLabel("Équipements Bluetooth")
        titre.setObjectName("titre")
        self.liste = ListeTelephones()
        self.liste.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        # Largeur fixe : 35 grands caractères, plus la flèche et les marges
        self.liste.ensurePolished()
        self.liste.setFixedWidth(self.liste.fontMetrics().horizontalAdvance(TEXTE_LARGEUR_LISTE) + 60)
        # « activated » ne part que pour un choix fait par l'utilisateur
        self.liste.activated.connect(self._selection_changee)
        # Petit bouton « ↺ » à côté du titre (il remplace l'ancien bouton « Rafraîchir »)
        self.bouton_rafraichir = QPushButton("↺")
        self.bouton_rafraichir.setObjectName("icone")
        self.bouton_rafraichir.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.bouton_rafraichir.setToolTip("Rafraîchir la liste")
        self.bouton_utiliser = self._creer_bouton("Utiliser")
        self.bouton_defaut = self._creer_bouton("Définir par défaut")
        self.bouton_connexion = self._creer_bouton("Déconnecter")
        self.bouton_utiliser.clicked.connect(self._utiliser)
        self.bouton_defaut.clicked.connect(self._definir_defaut)
        self.bouton_connexion.clicked.connect(self._basculer_connexion)
        self.bouton_rafraichir.clicked.connect(lambda: self._lancer_synchro(manuel=True))
        # Tous les boutons ont la même largeur, y compris « Connecter » et « Déconnecter »
        largeurs = [bouton.sizeHint().width() for bouton in (self.bouton_utiliser, self.bouton_defaut)]
        for texte in ("Connecter", "Déconnecter"):
            self.bouton_connexion.setText(texte)
            largeurs.append(self.bouton_connexion.sizeHint().width())
        for bouton in (self.bouton_utiliser, self.bouton_defaut, self.bouton_connexion):
            bouton.setFixedWidth(max(largeurs))
        # Messages à droite des boutons (retour à la ligne automatique si trop longs)
        self.texte_utiliser = self._creer_message()
        self.texte_defaut = self._creer_message()
        self.texte_connexion = self._creer_message()
        self.texte_rafraichir = self._creer_message()
        # Efface « Liste à jour » au bout de 3 secondes (le minuteur repart à chaque nouveau message)
        self._minuteur_liste = QTimer(self)
        self._minuteur_liste.setSingleShot(True)
        self._minuteur_liste.setInterval(DUREE_MESSAGE_LISTE)
        self._minuteur_liste.timeout.connect(lambda: self.texte_rafraichir.setText(""))

        # ---------- Mise en page : un bouton par ligne, son message à droite ----------
        grille = QGridLayout()
        grille.setContentsMargins(0, 0, 0, 0)
        grille.setHorizontalSpacing(10)
        grille.setVerticalSpacing(6)
        for ligne, (bouton, texte) in enumerate((
            (self.bouton_utiliser, self.texte_utiliser),
            (self.bouton_defaut, self.texte_defaut),
            (self.bouton_connexion, self.texte_connexion),
        )):
            grille.addWidget(bouton, ligne, 0)
            grille.addWidget(texte, ligne, 1)
        grille.setColumnStretch(1, 1)
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(6)
        # Titre, puis « ↺ » et son message « Liste à jour » juste après
        ligne_titre = QHBoxLayout()
        ligne_titre.setSpacing(8)
        ligne_titre.addWidget(titre)
        ligne_titre.addWidget(self.bouton_rafraichir)
        ligne_titre.addWidget(self.texte_rafraichir, 1)
        page.addLayout(ligne_titre)
        # La liste garde sa taille fixe, alignée à gauche
        page.addWidget(self.liste, 0, Qt.AlignmentFlag.AlignLeft)
        page.addLayout(grille)

        # Affiche la liste déjà connue de Sarah, puis la met à jour auprès de l'ordinateur
        self._remplir_liste()
        self._lancer_synchro(manuel=False)

    # ---------- Création des éléments ----------

    def _creer_bouton(self, texte: str) -> QPushButton:
        """Crée un petit bouton, sans focus clavier."""
        bouton = QPushButton(texte)
        bouton.setObjectName("petit")
        bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return bouton

    def _creer_message(self) -> QLabel:
        """Crée un message coloré qui passe à la ligne si besoin."""
        message = QLabel()
        message.setTextFormat(Qt.TextFormat.RichText)
        message.setWordWrap(True)
        return message

    # ---------- Tâches de fond ----------

    def _lancer_tache(self, nom: str, fonction) -> None:
        """Exécute une fonction dans un fil séparé, pour ne jamais bloquer la fenêtre."""

        def travail() -> None:
            try:
                # Exécute la fonction demandée
                resultat = fonction()
            except Exception:  # noqa: BLE001 - une erreur imprévue ne doit jamais figer l'interface
                resultat = None
            # Renvoie le résultat à la fenêtre
            self._signaux.fini.emit(nom, resultat)

        # Le fil s'arrête avec l'application (pas d'attente à la fermeture)
        threading.Thread(target=travail, daemon=True).start()

    def _tache_finie(self, nom: str, resultat) -> None:
        """Reçoit le résultat d'une tâche de fond."""
        if nom == "synchro":
            self._synchro_en_cours = False
            if isinstance(resultat, tuple):
                self._appliquer_synchro(*resultat)
            else:
                self._appliquer_synchro(False, None)
        elif nom == "etat":
            # Ne garde l'état que s'il concerne toujours le téléphone sélectionné
            if isinstance(resultat, tuple) and resultat[0] == self._adresse_selectionnee():
                self._connecte = resultat[1]
        elif nom == "connexion":
            self._connexion_en_cours = False
            if isinstance(resultat, tuple):
                adresse, reponse, etat, etait_connecte = resultat
                # Une déconnexion qui a échoué ne doit pas bloquer la reconnexion automatique
                if etait_connecte and reponse.niveau != OK:
                    self.connexion_voulue.emit(adresse)
                # Un résultat qui ne concerne plus le téléphone sélectionné n'est pas affiché
                if adresse == self._adresse_selectionnee():
                    self._connecte = etat
                    self._message_connexion = _resultat_en_texte(reponse)
            else:
                self._message_connexion = _resultat_en_texte(Resultat(ERREUR, "ERREUR INCONNUE"))
        self._afficher()

    # ---------- Liste des téléphones ----------

    def _lancer_synchro(self, manuel: bool) -> None:
        """Lit la liste de l'ordinateur (lecture seule) et met celle de Sarah d'accord avec elle."""
        if self._synchro_en_cours:
            return
        self._synchro_en_cours = True
        if manuel:
            self._minuteur_liste.stop()
            self.texte_rafraichir.setText("")
        self._mettre_a_jour_boutons()
        self._lancer_tache("synchro", lambda: (manuel, bluetooth.lister_telephones()))

    def _appliquer_synchro(self, manuel: bool, telephones) -> None:
        """Enregistre la liste mise à jour et réaffiche le groupe."""
        if telephones is None:
            # Lecture impossible : la liste de Sarah est gardée telle quelle
            if manuel:
                self.texte_rafraichir.setText(f'<span style="color:{COULEUR_AVERTISSEMENT}">Bluetooth indisponible : liste inchangée</span>')
            return
        try:
            liste = bluetooth.synchroniser(self._config.get("bt_liste"), telephones)
            self._config.set("bt_liste", liste)
            adresses = [adresse for adresse, _nom in liste]
            utilise, defaut = self._config.get("bt_telephone"), self._config.get("bt_defaut")
            # Un défaut qui n'existe plus est oublié
            if defaut not in adresses:
                self._config.set("bt_defaut", "")
                defaut = ""
            # Au lancement, le téléphone par défaut est utilisé en premier ; sinon on garde le dernier utilisé
            if self._premiere_synchro and defaut:
                utilise = defaut
            # Un téléphone utilisé qui n'existe plus est oublié ; un téléphone seul est utilisé d'office
            if utilise not in adresses:
                utilise = adresses[0] if len(adresses) == 1 else ""
            if utilise != self._config.get("bt_telephone"):
                self._config.set("bt_telephone", utilise)
            self._premiere_synchro = False
            if manuel:
                self.texte_rafraichir.setText(_vert("Liste à jour"))
                self._minuteur_liste.start()
        except (OSError, ValueError) as erreur:
            detail = escape(str(getattr(erreur, "strerror", None) or erreur))
            self.texte_rafraichir.setText(f'<span style="color:{COULEUR_ERREUR}">Enregistrement impossible : {detail}</span>')
        self._remplir_liste()

    def _remplir_liste(self) -> None:
        """Remplit la liste d'après celle de Sarah, en gardant la sélection si possible."""
        # Liste de Sarah
        telephones = self._config.get("bt_liste")
        adresses = [adresse for adresse, _nom in telephones]
        # Sélection à garder : l'actuelle, sinon le téléphone utilisé, sinon le premier
        voulue = self._adresse_selectionnee()
        if voulue not in adresses:
            voulue = self._config.get("bt_telephone")
        self.liste.blockSignals(True)
        self.liste.clear()
        for adresse, nom in telephones:
            # Seul le nom est affiché : l'adresse est dans l'info-bulle
            self.liste.addItem(nom, adresse)
        rang = self.liste.findData(voulue) if voulue in adresses else 0
        self.liste.setCurrentIndex(max(rang, 0))
        self.liste.blockSignals(False)
        self._selection_changee()

    def _adresse_selectionnee(self) -> str:
        """Adresse du téléphone sélectionné dans la liste (vide s'il n'y en a pas)."""
        return self.liste.currentData() or ""

    def relire_connexion(self) -> None:
        """Relit l'état de connexion du téléphone sélectionné (la surveillance a pu le changer entre-temps)."""
        adresse = self._adresse_selectionnee()
        if adresse and not self._connexion_en_cours:
            self._lancer_tache("etat", lambda: (adresse, bluetooth.etat_connexion(adresse)))

    def _selection_changee(self, _rang: int = 0) -> None:
        """La sélection a changé : les anciens messages ne valent plus rien, l'état de connexion est relu."""
        self._message_utiliser = ""
        self._message_defaut = ""
        self._message_connexion = ""
        self._connecte = None
        adresse = self._adresse_selectionnee()
        if adresse:
            # Lit en arrière-plan si ce téléphone est connecté à l'ordinateur
            self._lancer_tache("etat", lambda: (adresse, bluetooth.etat_connexion(adresse)))
        self._afficher()

    # ---------- Boutons ----------

    def _enregistrer(self, cle: str, adresse: str) -> str | None:
        """Enregistre un réglage ; renvoie un message d'erreur coloré en cas d'échec, sinon None."""
        try:
            self._config.set(cle, adresse)
        except (OSError, ValueError) as erreur:
            detail = escape(str(getattr(erreur, "strerror", None) or erreur))
            return f'<span style="color:{COULEUR_ERREUR}">Enregistrement impossible : {detail}</span>'
        return None

    def _utiliser(self) -> None:
        """Le téléphone sélectionné devient celui que Sarah utilise."""
        adresse = self._adresse_selectionnee()
        # Le bouton est grisé si c'est déjà le cas
        if not adresse or adresse == self._config.get("bt_telephone"):
            return
        self._message_utiliser = self._enregistrer("bt_telephone", adresse) or _vert("Enregistré !")
        self._afficher()

    def _definir_defaut(self) -> None:
        """Le téléphone sélectionné devient le téléphone par défaut."""
        adresse = self._adresse_selectionnee()
        # Le bouton est grisé si c'est déjà le cas
        if not adresse or adresse == self._config.get("bt_defaut"):
            return
        self._message_defaut = self._enregistrer("bt_defaut", adresse) or _vert("Enregistré !")
        self._afficher()

    def _basculer_connexion(self) -> None:
        """Connecte le téléphone sélectionné s'il est déconnecté, sinon le déconnecte."""
        adresse = self._adresse_selectionnee()
        # Jamais pendant un appel, ni si une action est déjà en cours
        if not adresse or self._appel_en_cours or self._connexion_en_cours:
            return
        self._connexion_en_cours = True
        self._message_connexion = ""
        etait_connecte = bool(self._connecte)
        self._deconnexion_en_cours = etait_connecte
        # La surveillance est prévenue AVANT l'action : sinon elle pourrait reconnecter le téléphone dans l'intervalle
        if etait_connecte:
            self.deconnexion_voulue.emit(adresse)
        else:
            self.connexion_voulue.emit(adresse)
        action = bluetooth.deconnecter if etait_connecte else bluetooth.connecter
        self._afficher()
        self._lancer_tache("connexion", lambda: (adresse, action(adresse), bluetooth.etat_connexion(adresse), etait_connecte))

    # ---------- Affichage ----------

    def _afficher(self) -> None:
        """Met à jour les messages, le texte du bouton Connecter/Déconnecter et les boutons grisés."""
        adresse = self._adresse_selectionnee()
        # Après un clic, « Enregistré ! » ; sinon « Déjà ... ! » en permanence si la condition est remplie
        deja_utilise = adresse and adresse == self._config.get("bt_telephone")
        deja_defaut = adresse and adresse == self._config.get("bt_defaut")
        self.texte_utiliser.setText(self._message_utiliser or (_vert("Déjà utilisé !") if deja_utilise else ""))
        self.texte_defaut.setText(self._message_defaut or (_vert("Déjà par défaut !") if deja_defaut else ""))
        if self._connexion_en_cours:
            en_cours = "Déconnexion en cours …" if self._deconnexion_en_cours else "Connexion en cours …"
        else:
            en_cours = self._message_connexion
        self.texte_connexion.setText(en_cours)
        self.bouton_connexion.setText("Déconnecter" if self._connecte else "Connecter")
        self._mettre_a_jour_boutons()

    def definir_etat_appel(self, etat: int) -> None:
        """Reçoit l'état de l'appel : pendant un appel, Connecter et Déconnecter sont grisés."""
        self._appel_en_cours = etat != ETAT_REPOS
        self._mettre_a_jour_boutons()

    def _mettre_a_jour_boutons(self) -> None:
        """Grise ou dégrise les boutons selon la sélection, l'appel et les actions en cours."""
        adresse = self._adresse_selectionnee()
        possede = bool(adresse)
        # Grisés quand la sélection est déjà le téléphone utilisé, ou déjà le téléphone par défaut
        self.bouton_utiliser.setEnabled(possede and adresse != self._config.get("bt_telephone"))
        self.bouton_defaut.setEnabled(possede and adresse != self._config.get("bt_defaut"))
        self.bouton_connexion.setEnabled(possede and not self._appel_en_cours and not self._connexion_en_cours)
        self.bouton_connexion.setToolTip("Indisponible pendant un appel" if self._appel_en_cours else "")
        self.bouton_rafraichir.setEnabled(not self._synchro_en_cours)
