"""Fenêtre principale de Sarah : onglets du haut et pages."""

import sys

from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QPushButton, QStackedWidget, QVBoxLayout, QWidget
from PyQt6.QtCore import Qt, QTimer, pyqtSignal

from .appel import APPELER, CORRIGER_MICRO, DECROCHER, MICRO_COUPE, MICRO_ACTIF, MUTE, RACCROCHER
from .config import Config
from .notification_appel import NotificationAppel
from .suivi_appel import SuiviAppel
from .annuaire import Annuaire
from .controleur_annuaire import ControleurAnnuaire
from .fenetre_proposition import FenetreProposition
from .page_annuaire import PageAnnuaire
from .page_appel import PageAppel
from .page_condensee import PageCondensee
from .page_parametres import PageParametres
from .dialogues_annuaire import confirmer
from .etats import ETAT_EN_APPEL, ETAT_REPOS, ETAT_SONNE
from .numero import formater
from .icone import icone_fenetre


class FenetrePrincipale(QMainWindow):
    """Fenêtre avec les boutons du haut (Appel, Annuaire, Paramètres, Quitter) et la page active dessous ; en mode condensé, une seule page d'appel + annuaire."""

    # Émis quand l'utilisateur veut quitter Sarah (bouton Quitter ou fermeture de la fenêtre)
    quitter_demande = pyqtSignal()

    def __init__(self, config: Config, demo: bool = False) -> None:
        super().__init__()
        # Titre et icône de la fenêtre (sa taille est réglée plus bas, d'après son contenu)
        self.setWindowTitle("Sarah")
        self.setWindowIcon(icone_fenetre())
        # Vrai si une icône de zone de notification existe : fermer la fenêtre la masque alors au lieu de quitter
        self.masquer_a_la_fermeture = False

        # Annuaire (profil actif) et chef d'orchestre des actions sur les contacts
        self.annuaire = Annuaire()
        self.controleur = ControleurAnnuaire(self.annuaire, config)
        self.controleur.definir_fenetre(self)
        self._config = config
        # Mode condensé : une page « Appel + Annuaire » au lieu de deux pages
        self.condense = config.get("interface_condensee")
        if self.condense:
            self.page_appel = PageCondensee(self.controleur)
            self.page_annuaire = self.page_appel
        else:
            self.page_appel = PageAppel()
            self.page_annuaire = PageAnnuaire(self.controleur)
        self.page_parametres = PageParametres(config, condense=self.condense)
        self.pile = QStackedWidget()
        self.pile.addWidget(self.page_appel)
        if not self.condense:
            self.pile.addWidget(self.page_annuaire)
        self.pile.addWidget(self.page_parametres)

        # Boutons du haut (absents en mode condensé : la page Paramètres a alors ses propres boutons retour et quitter)
        self.bouton_appel = self._creer_onglet("Appel")
        self.bouton_annuaire = self._creer_onglet("Annuaire")
        self.bouton_parametres = self._creer_onglet("Paramètres")
        self.bouton_quitter = QPushButton("Quitter")
        self.bouton_quitter.setObjectName("onglet")
        self.bouton_quitter.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        # Un seul onglet à la fois peut être enfoncé
        self._groupe_onglets = QButtonGroup(self)
        self._groupe_onglets.setExclusive(True)
        for bouton in (self.bouton_appel, self.bouton_annuaire, self.bouton_parametres):
            self._groupe_onglets.addButton(bouton)

        self.bouton_appel.clicked.connect(self.afficher_appel)
        self.bouton_annuaire.clicked.connect(self.afficher_annuaire)
        self.bouton_parametres.clicked.connect(self.afficher_parametres)
        self.bouton_quitter.clicked.connect(self.quitter_demande)

        barre = QHBoxLayout()
        barre.setSpacing(6)
        for bouton in (self.bouton_appel, self.bouton_annuaire, self.bouton_parametres, self.bouton_quitter):
            barre.addWidget(bouton)
            bouton.setVisible(not self.condense)

        # Boutons du haut, puis la page active en dessous
        central = QWidget()
        disposition = QVBoxLayout(central)
        disposition.setContentsMargins(10, 10, 10, 0)
        if not self.condense:
            disposition.addLayout(barre)
        disposition.addWidget(self.pile)
        # Message d'échec d'une action (caché tant qu'il est vide, disparaît seul)
        self.message_action = QLabel("")
        self.message_action.setWordWrap(True)
        self.message_action.setStyleSheet("color: #ff6b6b; padding: 4px 10px;")
        self.message_action.hide()
        self._minuteur_message = QTimer(self)
        self._minuteur_message.setSingleShot(True)
        self._minuteur_message.timeout.connect(self.message_action.hide)
        disposition.addWidget(self.message_action)
        self.setCentralWidget(central)

        # Taille par défaut ET minimale : la plus petite qui montre tout le contenu, sur toutes les pages.
        # (Qt empêche ensuite de rétrécir la fenêtre sous la taille minimale de son contenu.)
        self.ensurePolished()
        minimum = self.minimumSizeHint()
        largeur = minimum.width()
        # Un texte qui passe à la ligne peut demander plus de hauteur à cette largeur
        hauteur = max(minimum.height(), self.heightForWidth(largeur) if self.hasHeightForWidth() else 0)
        self.resize(largeur, hauteur)

        # Appels réels (en mode démonstration, rien n'est envoyé au téléphone)
        self.demo = demo
        self.suivi = SuiviAppel(config)
        self.notification = NotificationAppel()
        self.page_appel.appel_demande.connect(lambda numero: self._action(APPELER, numero))
        self.page_appel.decrocher_demande.connect(lambda: self._action(DECROCHER))
        self.page_appel.raccrocher_demande.connect(lambda: self._action(RACCROCHER))
        self.page_appel.mute_demande.connect(lambda: self._action(MUTE))
        self.notification.decrocher_demande.connect(lambda: self._action(DECROCHER))
        self.notification.raccrocher_demande.connect(lambda: self._action(RACCROCHER))
        self.suivi.etat_change.connect(self.appliquer_etat_appel)
        self.suivi.action_finie.connect(self._action_finie)
        # Option « espaces à la copie » : valeur enregistrée au départ, puis à chaque changement
        self.page_appel.definir_copie_avec_espaces(config.get("copie_avec_espaces"))
        self.page_parametres.copie_espaces_change.connect(self.page_appel.definir_copie_avec_espaces)
        # Option « garder le dernier numéro »
        self.page_appel.definir_garder_dernier_numero(config.get("garder_dernier_numero"))
        self.page_parametres.garder_numero_change.connect(self.page_appel.definir_garder_dernier_numero)
        # Annuaire : enregistrer un numéro, appeler un contact, proposition après un appel reçu
        self.page_appel.enregistrer_demande.connect(self.controleur.enregistrer_numero)
        self.controleur.appeler_demande.connect(self._appeler_numero)
        # Redémarrage demandé depuis les Paramètres (changement d'interface) : Sarah se ferme puis se relance
        self.redemarrage_demande = False
        self.page_parametres.redemarrer_demande.connect(self.redemarrer)
        # Disposition du pavé numérique (absent en mode condensé)
        if hasattr(self.page_appel, "definir_disposition"):
            self.page_appel.definir_disposition(config.get("disposition_clavier"))
            self.page_parametres.disposition_change.connect(self.page_appel.definir_disposition)
        # Annuaire illisible au démarrage : il a été mis de côté, l'utilisateur en est prévenu
        if self.annuaire.fichier_illisible:
            self.controleur.message.emit(
                f"L'annuaire était illisible : il est conservé sous « {self.annuaire.fichier_illisible} » (dossier ~/.config/sarah).", True)
        # Place des lettres-repères de l'annuaire
        self.page_annuaire.zone.definir_disposition(config.get("disposition_lettres"))
        self.page_parametres.disposition_lettres_change.connect(self.page_annuaire.zone.definir_disposition)
        self.controleur.parametres_demande.connect(self.afficher_parametres)
        self.proposition = FenetreProposition()
        self.proposition.acceptee.connect(self.ouvrir_creation)
        # Numéro de l'appel reçu en cours, et vrai s'il a été décroché (pour proposer de l'enregistrer à la fin)
        self._numero_entrant = None
        self._entrant_decroche = False
        # Mode condensé : boutons retour et quitter
        if self.condense:
            self.page_parametres.retour_demande.connect(self.afficher_appel)
            self.page_parametres.quitter_demande.connect(self.quitter_demande)
            self.page_appel.quitter_demande.connect(self.quitter_demande)
        # La page Paramètres bloque l'enregistrement d'une nouvelle adresse pendant un appel
        self.page_appel.etat_change.connect(self.page_parametres.definir_etat_appel)

        # Mode démonstration : raccourcis cachés pour simuler les états d'appel
        if demo:
            self._activer_raccourcis_demo()

        # Affiche la page Appel au départ
        self.afficher_appel()

    # ---------- Navigation ----------

    def _creer_onglet(self, texte: str) -> QPushButton:
        """Crée un bouton d'onglet qui reste enfoncé quand il est actif."""
        # Crée le bouton à bascule avec son nom de style
        bouton = QPushButton(texte)
        bouton.setObjectName("onglet")
        bouton.setCheckable(True)
        bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return bouton

    def afficher_appel(self) -> None:
        """Affiche la page Appel."""
        # Montre la page et enfonce son bouton
        self.pile.setCurrentWidget(self.page_appel)
        self.bouton_appel.setChecked(True)
        # Remet le curseur dans le cadre du numéro pour la saisie au clavier
        self.page_appel.champ.setFocus()

    def afficher_annuaire(self) -> None:
        """Affiche la page Annuaire (en mode condensé : la page unique, curseur dans la recherche)."""
        if self.condense:
            self.pile.setCurrentWidget(self.page_appel)
        else:
            self.pile.setCurrentWidget(self.page_annuaire)
            self.bouton_annuaire.setChecked(True)
        self.page_annuaire.focus_recherche()

    def afficher_parametres(self) -> None:
        """Affiche la page Paramètres."""
        # Montre la page et enfonce son bouton
        self.pile.setCurrentWidget(self.page_parametres)
        self.bouton_parametres.setChecked(True)
        # Relit la liaison actuelle pour afficher une information toujours exacte
        self.page_parametres.rafraichir()

    # ---------- Divers ----------

    def afficher_et_lever(self, page: str | None = None) -> None:
        """Montre la fenêtre (même masquée ou réduite) au premier plan, sur la page demandée (« appel », « annuaire » ou « parametres »)."""
        if page == "appel":
            self.afficher_appel()
        elif page == "annuaire":
            self.afficher_annuaire()
        elif page == "parametres":
            self.afficher_parametres()
        # Annule une éventuelle réduction, puis ramène la fenêtre devant
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, evenement) -> None:
        """Avec l'icône de notification, fermer la fenêtre la masque ; sans elle, cela quitte Sarah."""
        if self.masquer_a_la_fermeture:
            # Sarah continue dans la zone de notification
            evenement.ignore()
            self.hide()
            return
        # Pas d'icône : fermer la fenêtre arrête l'application
        self.quitter_demande.emit()
        evenement.accept()

    def demarrer_suivi(self) -> None:
        """Lance la lecture régulière de l'état du téléphone (pas en mode démonstration)."""
        if not self.demo:
            self.suivi.demarrer()

    def appliquer_etat_appel(self, etat: int, numero: str) -> None:
        """Répercute l'état d'appel sur la page Appel et sur la fenêtre de sonnerie."""
        # Nom de l'appelant s'il est dans l'annuaire (un contact sans nom reste montré par son numéro)
        nom = ""
        if etat == ETAT_SONNE and numero:
            contact = self.annuaire.trouver_par_numero(numero)
            if contact is not None and not contact.sans_nom:
                nom = contact.nom_affiche
        self.page_appel.definir_etat_appel(etat, numero if etat == ETAT_SONNE else None)
        self.notification.mettre_a_jour(etat, numero, nom)
        self._suivre_appel_recu(etat, numero)

    def _suivre_appel_recu(self, etat: int, numero: str) -> None:
        """À la fin d'un appel reçu et décroché depuis un numéro inconnu, propose de l'enregistrer."""
        if etat == ETAT_SONNE:
            # Le numéro peut n'apparaître qu'après le début de la sonnerie
            if numero or self._numero_entrant is None:
                self._numero_entrant = numero or self._numero_entrant or ""
            return
        if etat == ETAT_EN_APPEL:
            if self._numero_entrant is not None:
                self._entrant_decroche = True
            return
        # Retour au repos : l'appel est fini
        numero_final, decroche = self._numero_entrant, self._entrant_decroche
        self._numero_entrant, self._entrant_decroche = None, False
        if decroche and numero_final and self._config.get("proposer_enregistrer") and self.annuaire.trouver_par_numero(numero_final) is None:
            self.proposition.proposer(numero_final)

    def ouvrir_creation(self, numero: str) -> None:
        """« Oui » à la proposition : ouvre la création d'un contact avec ce numéro, le curseur dans le prénom."""
        self.afficher_et_lever("annuaire")
        self.controleur.ajouter(numero)

    def _appeler_numero(self, numero: str) -> None:
        """Appel demandé depuis l'annuaire : refusé s'il y a déjà un appel ou une sonnerie."""
        if self.page_appel.etat_appel() != ETAT_REPOS:
            self._montrer_message("Un appel est déjà en cours.")
            return
        self.page_appel.lancer_appel(numero)

    def redemarrer(self) -> None:
        """Ferme Sarah proprement ; __main__ la relance ensuite sur la page Paramètres."""
        self.redemarrage_demande = True
        self.quitter_demande.emit()

    def action_externe(self, action: str, numero: str) -> None:
        """Action venue de l'extérieur : « appeler » (menu de la souris), « ajouter » (idem) ou « lien » (clic sur un lien tel:)."""
        if action == "ajouter":
            self.afficher_et_lever("annuaire")
            self.controleur.enregistrer_numero(numero)
            return
        if action == "lien":
            # Un lien d'une page web ne doit jamais lancer un appel sans accord
            self.afficher_et_lever("appel")
            if not confirmer(self, "Appeler ?", f"Appeler le {formater(numero)} ?", oui="Appeler", non="Annuler"):
                return
        self._appeler_numero(numero)

    def _montrer_message(self, texte: str) -> None:
        """Affiche un message rouge sous la page pendant 6 secondes."""
        self.message_action.setText(texte)
        self.message_action.show()
        self._minuteur_message.start(6000)

    def _action(self, action: str, numero: str = "") -> None:
        """Envoie une action au téléphone (en démonstration : simple ligne dans le terminal)."""
        if self.demo:
            print(f"[Sarah, démo] {action} {numero}".rstrip(), file=sys.stderr)
            return
        self.suivi.demander(action, numero)

    def _action_finie(self, action: str, reussi: bool, message: str) -> None:
        """Affiche brièvement un échec ; le bouton M montre toujours l'état réel du micro du téléphone."""
        if reussi:
            if action in (MUTE, CORRIGER_MICRO) and message in (MICRO_COUPE, MICRO_ACTIF):
                self.page_appel.definir_mute(message == MICRO_COUPE)
            return
        if action == CORRIGER_MICRO:
            # Micro resté coupé et impossible à remettre : M reste ambre, un clic dessus le remet en marche
            self.page_appel.definir_mute(True)
            texte = "Micro du téléphone resté coupé : clique sur M pour le remettre"
        else:
            if action == MUTE:
                self.page_appel.definir_mute(not self.page_appel.bouton_mute.isChecked())
            texte = f"{action.capitalize()} impossible : {message}"
        self._montrer_message(texte)

    def _activer_raccourcis_demo(self) -> None:
        """Ctrl+Maj+0 / 1 / 2 simulent un appel : repos, sonnerie (avec numéro), en cours."""
        # Associe chaque raccourci à un état d'appel et à un éventuel numéro d'appelant
        for touche, etat, numero in (
            ("Ctrl+Shift+0", ETAT_REPOS, None),
            ("Ctrl+Shift+1", ETAT_SONNE, "+33612345678"),
            ("Ctrl+Shift+2", ETAT_EN_APPEL, None),
        ):
            # Crée le raccourci, rattaché à la fenêtre
            raccourci = QShortcut(QKeySequence(touche), self)
            # Au déclenchement, applique l'état simulé
            raccourci.activated.connect(lambda e=etat, n=numero: self.appliquer_etat_appel(e, n or ""))
