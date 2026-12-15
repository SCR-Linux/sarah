"""Page « Paramètres » : démarrage de Sarah et liaison avec le téléphone."""

import threading
from html import escape

from PyQt6.QtCore import QObject, QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import __version__, autostart, bluetooth, reseau
from .champ_ip import ChampIP
from .config import Config
from .etats import ETAT_REPOS
from .bascule import Bascule
from . import icones_dessin
from .fenetre_sources import FenetreSources
from .groupe_bluetooth import GroupeBluetooth
from .ligne_etat import LigneEtat
from .reseau import ERREUR, OK, Resultat
from .theme import COULEUR_ERREUR, COULEUR_NEUTRE


class _Signaux(QObject):
    """Porte le signal émis par les tâches de fond quand elles ont terminé."""

    # Émis avec le nom de la tâche et son résultat
    fini = pyqtSignal(str, object)


class PageParametres(QWidget):
    """Thème des icônes, cases de démarrage, équipement Bluetooth, puis la liaison et le changement d'adresse IP."""

    # Émis quand le thème des icônes change (« sombre » ou « clair »)
    theme_change = pyqtSignal(str)
    # Émis quand l'option « Inclure les espaces lors de la copie d'un numéro » change
    copie_espaces_change = pyqtSignal(bool)
    # Émis quand l'option « Garder affiché le dernier numéro appelé » change
    garder_numero_change = pyqtSignal(bool)
    # Mode condensé : retour à la page précédente, et sortie de Sarah
    retour_demande = pyqtSignal()
    quitter_demande = pyqtSignal()

    def __init__(self, config: Config, condense: bool = False) -> None:
        super().__init__()
        # Réglages enregistrés sur disque
        self._config = config
        # Vrai pendant un appel (sonnerie comprise) : l'enregistrement d'une nouvelle adresse est alors bloqué
        self._appel_en_cours = False
        # Vrai pendant que chaque tâche de fond travaille
        self._verification_actuelle = False
        self._test_nouvelle_ip = False
        self._enregistrement = False
        # Adresse en cours de test, et dernière adresse dont le test a réussi
        self._ip_en_test: str | None = None
        self._ip_testee_ok: str | None = None
        # Numéro de la dernière lecture de la liaison actuelle (une lecture plus ancienne est ignorée)
        self._generation = 0
        # Relie les tâches de fond à cette page
        self._signaux = _Signaux()
        self._signaux.fini.connect(self._tache_finie)

        # ---------- Groupe « Personnalisation » ----------
        titre_personnalisation = self._creer_titre("Interface")
        # Interrupteur « clair / sombre » : coché = sombre (réglage enregistré aussitôt)
        self.bascule_theme = Bascule("clair", "sombre")
        self.bascule_theme.setChecked(config.get("theme_icones") == "sombre")
        self.bascule_theme.toggled.connect(self._theme_change)
        # Case « espaces à la copie » (cochée par défaut), enregistrée aussitôt
        self.case_copie_espaces = QCheckBox("Inclure les espaces lors de la copie d'un numéro")
        self.case_copie_espaces.setChecked(config.get("copie_avec_espaces"))
        self.case_copie_espaces.toggled.connect(self._copie_espaces_change)
        # Autres cases de l'Interface, enregistrées aussitôt (les deux dernières sont prises en compte tout de suite, la première au redémarrage)
        self.case_condensee = QCheckBox("Interface condensée (redémarrage nécessaire)")
        self.case_condensee.setChecked(config.get("interface_condensee"))
        self.case_condensee.toggled.connect(lambda coche: self._enregistrer_reglage("interface_condensee", coche))
        self.case_proposer = QCheckBox("Proposer d'enregistrer un numéro non répertorié")
        self.case_proposer.setChecked(config.get("proposer_enregistrer"))
        self.case_proposer.toggled.connect(lambda coche: self._enregistrer_reglage("proposer_enregistrer", coche))
        self.case_garder = QCheckBox("Garder affiché le dernier numéro appelé après un appel")
        self.case_garder.setChecked(config.get("garder_dernier_numero"))
        self.case_garder.toggled.connect(self._garder_numero_change)
        # Boutons du haut en mode condensé : retour et quitter (icônes)
        self.bouton_retour_page = self._creer_bouton_icone(icones_dessin.icone_retour_page(), "Retour")
        self.bouton_retour_page.clicked.connect(self.retour_demande)
        self.bouton_quitter_page = self._creer_bouton_icone(icones_dessin.icone_quitter(), "Quitter Sarah")
        self.bouton_quitter_page.clicked.connect(self.quitter_demande)

        # ---------- Groupe « Démarrage » ----------
        titre_demarrage = self._creer_titre("Démarrage")
        self.case_session = QCheckBox("Lancer Sarah au démarrage de la session")
        self.case_arriere = QCheckBox("Et en arrière-plan")
        self.case_toujours = QCheckBox("Toujours ouvrir Sarah en arrière-plan")
        # État initial des cases, lu dans les réglages (avant de connecter les signaux)
        self.case_session.setChecked(config.get("demarrage_session"))
        self.case_arriere.setChecked(config.get("demarrage_arriere_plan"))
        self.case_toujours.setChecked(config.get("toujours_arriere_plan"))
        # La deuxième case est grisée si la première est décochée
        self._regler_case_arriere(self.case_session.isChecked())
        # Chaque changement est enregistré aussitôt, sans confirmation
        self.case_session.toggled.connect(self._session_changee)
        self.case_arriere.toggled.connect(lambda coche: self._enregistrer_reglage("demarrage_arriere_plan", coche))
        self.case_toujours.toggled.connect(lambda coche: self._enregistrer_reglage("toujours_arriere_plan", coche))
        # Message d'erreur si l'enregistrement échoue (vide en temps normal)
        self.message_demarrage = QLabel()
        self.message_demarrage.setTextFormat(Qt.TextFormat.RichText)
        self.message_demarrage.setWordWrap(True)
        # Caché tant qu'il est vide : il ne doit pas creuser d'espace entre les blocs
        self.message_demarrage.setVisible(False)

        # ---------- Groupe « Liaison » ----------
        titre_liaison = self._creer_titre("Liaison")
        # Ligne « Actuelle : IP:port » avec son bouton Vérifier
        self.texte_actuelle = QLabel()
        # Petit bouton « ↺ » à côté du titre « Liaison »
        self.bouton_verifier_actuelle = QPushButton("↺")
        self.bouton_verifier_actuelle.setObjectName("icone")
        self.bouton_verifier_actuelle.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.bouton_verifier_actuelle.setToolTip("Vérifier la liaison")
        self.bouton_verifier_actuelle.clicked.connect(self._verifier_actuelle)
        self.etat_actuelle = LigneEtat()
        # Ligne « Changer l'IP : [champ] Vérifier Enregistrer »
        self.champ = ChampIP()
        self.champ.modifie.connect(self._ip_modifiee)
        self.bouton_verifier_ip = self._creer_bouton("Vérifier")
        self.bouton_verifier_ip.clicked.connect(self._tester_ip)
        self.bouton_enregistrer = self._creer_bouton("Enregistrer")
        self.bouton_enregistrer.clicked.connect(self._enregistrer_ip)
        self.etat_ip = LigneEtat()
        # Les trois boutons ont la même largeur (celle du plus large)
        boutons = (self.bouton_verifier_ip, self.bouton_enregistrer)
        self._largeur_bouton = max(bouton.sizeHint().width() for bouton in boutons)
        for bouton in boutons:
            bouton.setFixedWidth(self._largeur_bouton)
        # Groupe « Équipement Bluetooth » (placé avant « Liaison » : on choisit d'abord le téléphone)
        self.groupe_bluetooth = GroupeBluetooth(config)

        # ---------- Mise en page ----------
        self.etiquette_changer = QLabel("Changer l'IP :")
        ligne_actuelle = QHBoxLayout()
        ligne_actuelle.addWidget(self.texte_actuelle)
        ligne_actuelle.addStretch()
        # Titre « Liaison » suivi du petit « ↺ »
        ligne_titre_liaison = QHBoxLayout()
        ligne_titre_liaison.setSpacing(8)
        ligne_titre_liaison.addWidget(titre_liaison)
        ligne_titre_liaison.addWidget(self.bouton_verifier_actuelle)
        ligne_titre_liaison.addStretch()
        # Les boutons restent toujours à côté du champ : la fenêtre ne peut pas être plus étroite que cette ligne
        ligne_changer = QHBoxLayout()
        ligne_changer.addWidget(self.etiquette_changer)
        ligne_changer.addWidget(self.champ)
        ligne_changer.addWidget(self.bouton_verifier_ip)
        ligne_changer.addWidget(self.bouton_enregistrer)
        ligne_changer.addStretch()
        ligne_theme = QHBoxLayout()
        ligne_theme.addWidget(QLabel("Thème icônes :"))
        ligne_theme.addWidget(self.bascule_theme)
        ligne_theme.addStretch()
        self._page = QVBoxLayout(self)
        page = self._page
        page.setContentsMargins(16, 16, 16, 16)
        page.setSpacing(6)
        ligne_titre_interface = QHBoxLayout()
        ligne_titre_interface.addWidget(titre_personnalisation)
        ligne_titre_interface.addStretch()
        if condense:
            ligne_titre_interface.addWidget(self.bouton_retour_page)
            ligne_titre_interface.addWidget(self.bouton_quitter_page)
        else:
            self.bouton_retour_page.hide()
            self.bouton_quitter_page.hide()
        page.addLayout(ligne_titre_interface)
        page.addLayout(ligne_theme)
        page.addWidget(self.case_copie_espaces)
        page.addWidget(self.case_condensee)
        page.addWidget(self.case_proposer)
        page.addWidget(self.case_garder)
        # Grand espace entre les groupes
        page.addSpacing(26)
        page.addWidget(titre_demarrage)
        page.addWidget(self.case_session)
        page.addWidget(self.case_arriere)
        page.addWidget(self.case_toujours)
        page.addWidget(self.message_demarrage)
        # Grand espace entre les groupes « Démarrage » et « Liaison »
        page.addSpacing(26)
        page.addWidget(self.groupe_bluetooth)
        page.addSpacing(26)
        page.addLayout(ligne_titre_liaison)
        page.addLayout(ligne_actuelle)
        page.addWidget(self.etat_actuelle)
        # Petit espace entre « Actuelle » et « Changer »
        page.addSpacing(12)
        page.addLayout(ligne_changer)
        page.addWidget(self.etat_ip)
        page.addStretch()
        # Descend le pied de page d'une hauteur de titre de groupe
        page.addSpacing(titre_liaison.sizeHint().height())
        # Pied de page : version en petit, au milieu, puis le bouton « Sources »
        self.etiquette_version = QLabel(f"Sarah {__version__}")
        self.etiquette_version.setStyleSheet(f"color: {COULEUR_NEUTRE}; font-size: 8pt;")
        self.bouton_sources = self._creer_bouton("Sources")
        self.bouton_sources.clicked.connect(self._montrer_sources)
        page.addWidget(self.etiquette_version, alignment=Qt.AlignmentFlag.AlignHCenter)
        page.addWidget(self.bouton_sources, alignment=Qt.AlignmentFlag.AlignHCenter)

        # État initial des boutons et de l'affichage de la liaison
        self._mettre_a_jour_boutons()
        self.rafraichir()

    def _theme_change(self, sombre: bool) -> None:
        """Enregistre le thème des icônes aussitôt, puis prévient l'application pour qu'elle change d'icône."""
        nom = "sombre" if sombre else "clair"
        try:
            self._config.set("theme_icones", nom)
            self._montrer_message_demarrage("")
        except (OSError, ValueError) as erreur:
            detail = escape(str(getattr(erreur, "strerror", None) or erreur))
            self._montrer_message_demarrage(f'<span style="color:{COULEUR_ERREUR}">Enregistrement impossible : {detail}</span>')
        # Le nouveau thème est appliqué même si l'écriture sur disque a échoué
        self.theme_change.emit(nom)

    def _montrer_sources(self) -> None:
        """Ouvre la fenêtre qui liste les fichiers du projet."""
        FenetreSources(self).exec()

    def _copie_espaces_change(self, coche: bool) -> None:
        """Enregistre l'option aussitôt, puis prévient la page Appel."""
        try:
            self._config.set("copie_avec_espaces", coche)
            self._montrer_message_demarrage("")
        except (OSError, ValueError) as erreur:
            detail = escape(str(getattr(erreur, "strerror", None) or erreur))
            self._montrer_message_demarrage(f'<span style="color:{COULEUR_ERREUR}">Enregistrement impossible : {detail}</span>')
        # L'option est appliquée même si l'écriture sur disque a échoué
        self.copie_espaces_change.emit(coche)

    def _garder_numero_change(self, coche: bool) -> None:
        """Enregistre l'option aussitôt, puis prévient la page d'appel."""
        self._enregistrer_reglage("garder_dernier_numero", coche)
        self.garder_numero_change.emit(coche)

    def _creer_bouton_icone(self, icone, aide: str) -> QPushButton:
        """Petit bouton carré à icône (retour, quitter)."""
        bouton = QPushButton()
        bouton.setIcon(icone)
        bouton.setIconSize(QSize(26, 26))
        bouton.setFixedSize(40, 36)
        bouton.setToolTip(aide)
        bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return bouton

    def _regler_case_arriere(self, active: bool) -> None:
        """Active la case « Et en arrière-plan » ou la grise entièrement (texte et case)."""
        self.case_arriere.setEnabled(active)
        if active:
            # Retire l'effet de transparence
            self.case_arriere.setGraphicsEffect(None)
        else:
            # Estompe le texte ET la case à cocher
            effet = QGraphicsOpacityEffect(self.case_arriere)
            effet.setOpacity(0.45)
            self.case_arriere.setGraphicsEffect(effet)

    # ---------- Création des éléments ----------

    def _creer_titre(self, texte: str) -> QLabel:
        """Crée le titre d'un groupe."""
        # Libellé au style « titre »
        titre = QLabel(texte)
        titre.setObjectName("titre")
        return titre

    def _creer_bouton(self, texte: str) -> QPushButton:
        """Crée un petit bouton (Vérifier ou Enregistrer)."""
        # Bouton au style « petit », sans prendre le focus du clavier
        bouton = QPushButton(texte)
        bouton.setObjectName("petit")
        bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return bouton

    # ---------- Tâches de fond ----------

    def _lancer_tache(self, nom: str, fonction, *arguments) -> None:
        """Exécute une fonction dans un fil séparé, pour ne jamais bloquer la fenêtre."""

        def travail() -> None:
            try:
                # Exécute la fonction demandée
                resultat = fonction(*arguments)
            except Exception:  # noqa: BLE001 - une erreur imprévue ne doit jamais figer l'interface
                resultat = Resultat(ERREUR, "ERREUR INCONNUE")
            # Renvoie le résultat à la fenêtre
            self._signaux.fini.emit(nom, resultat)

        # Le fil s'arrête avec l'application (pas d'attente à la fermeture)
        threading.Thread(target=travail, daemon=True).start()

    def _tache_finie(self, nom: str, resultat) -> None:
        """Reçoit le résultat d'une tâche de fond."""
        if nom == "liaison":
            # Lecture de la liaison actuelle
            self._afficher_actuelle(*resultat)
        elif nom == "verifier_actuelle":
            # Vérification de la liaison actuelle (une liste de messages, ou un seul en cas d'erreur imprévue)
            self._verification_actuelle = False
            self.etat_actuelle.afficher_plusieurs(resultat if isinstance(resultat, list) else [resultat])
            # La vérification a pu révéler un changement : relit la liaison
            self.rafraichir(effacer_etat=False)
        elif nom == "tester":
            # Test d'une nouvelle adresse
            self._test_nouvelle_ip = False
            ip_testee, self._ip_en_test = self._ip_en_test, None
            # Si le champ a changé pendant le test, le résultat ne concerne plus la saisie
            if ip_testee is not None and ip_testee == self.champ.valeur():
                self.etat_ip.afficher(resultat)
                if resultat.niveau == OK:
                    self._ip_testee_ok = ip_testee
        elif nom == "appliquer":
            # Bascule vers la nouvelle adresse terminée
            self._enregistrement = False
            self.rafraichir(effacer_etat=False)
        self._mettre_a_jour_boutons()

    # ---------- Liaison actuelle ----------

    def rafraichir(self, effacer_etat: bool = True) -> None:
        """Relit la liaison actuelle (à l'affichage de la page et après une vérification)."""
        # L'ancien état n'est plus forcément vrai : on l'efface quand la page est réaffichée
        if effacer_etat and not self._verification_actuelle:
            self.etat_actuelle.vider()
        # Adresse enregistrée
        ip = self._config.get("ip_telephone")
        # Affiche tout de suite l'adresse, avant d'avoir la réponse d'adb
        self.texte_actuelle.setText(f"Actuelle : {ip} …")
        # Relit aussi l'état de connexion Bluetooth du téléphone sélectionné
        self.groupe_bluetooth.relire_connexion()
        # Numérote cette lecture pour ignorer les plus anciennes
        self._generation += 1
        generation = self._generation

        def lire() -> tuple[int, str, tuple | None]:
            # Lit la liaison vers l'adresse enregistrée
            return generation, ip, reseau.liaison_actuelle(ip)

        self._lancer_tache("liaison", lire)

    def _afficher_actuelle(self, generation: int, ip: str, liaison: tuple | None) -> None:
        """Affiche la liaison lue (identifiant IP:port), ou « non connecté »."""
        # Ignore une lecture périmée (une plus récente est en cours ou terminée)
        if generation != self._generation:
            return
        if liaison is None:
            texte = f"{ip} (non connecté)"
        elif liaison[1] == "device":
            texte = liaison[0]
        else:
            # Liaison connue d'adb mais pas utilisable (coupée, non autorisée...)
            texte = f"{liaison[0]} ({liaison[1]})"
        self.texte_actuelle.setText(f"Actuelle : {escape(texte)}")

    def _verifier_actuelle(self) -> None:
        """Vérifie que la liaison actuelle répond vraiment."""
        # Une seule vérification à la fois
        if self._verification_actuelle:
            return
        self._verification_actuelle = True
        # Montre que l'application travaille
        self.etat_actuelle.afficher_test_en_cours()
        self._mettre_a_jour_boutons()
        # Lance la vérification en arrière-plan
        self._lancer_tache("verifier_actuelle", self._verifier_tout, self._config.get("ip_telephone"), self._config.get("bt_telephone"))

    @staticmethod
    def _verifier_tout(ip: str, adresse_bt: str) -> list[Resultat]:
        """Vérifie adb (avec reconnexion si besoin) puis le Bluetooth, et réunit les messages."""
        return bluetooth.composer(reseau.verifier_liaison_actuelle(ip), bluetooth.verifier(adresse_bt))

    # ---------- Changement d'adresse IP ----------

    def _ip_modifiee(self) -> None:
        """La saisie a changé : l'ancien état et l'ancien test ne valent plus rien."""
        # Efface l'état affiché et le test réussi
        self.etat_ip.vider()
        self._ip_testee_ok = None
        # Un test en cours ne concerne plus la saisie
        self._ip_en_test = None
        self._mettre_a_jour_boutons()

    def _tester_ip(self) -> None:
        """Teste la nouvelle adresse avec une liaison temporaire, sans l'enregistrer."""
        ip = self.champ.valeur()
        # Refuse un test déjà en cours ou une adresse incomplète
        if ip is None or self._test_nouvelle_ip or self._enregistrement:
            return
        self._test_nouvelle_ip = True
        self._ip_en_test = ip
        self._ip_testee_ok = None
        # Montre que l'application travaille
        self.etat_ip.afficher_test_en_cours()
        self._mettre_a_jour_boutons()
        # Lance le test en arrière-plan
        self._lancer_tache("tester", reseau.tester_adresse, ip, self._config.get("ip_telephone"))

    def _enregistrer_ip(self) -> None:
        """Enregistre l'adresse testée avec succès, puis bascule la liaison dessus."""
        ip = self.champ.valeur()
        # Vérifie toutes les conditions une dernière fois
        if ip is None or ip != self._ip_testee_ok or self._appel_en_cours or self._test_nouvelle_ip or self._enregistrement:
            return
        ancienne = self._config.get("ip_telephone")
        try:
            # Enregistre l'adresse sur disque
            self._config.set("ip_telephone", ip)
        except (OSError, ValueError) as erreur:
            self.etat_ip.afficher(Resultat(ERREUR, f"Enregistrement impossible ({getattr(erreur, 'strerror', None) or erreur})"))
            return
        self._enregistrement = True
        # Vide le champ et son état (le signal « modifie » met aussi à jour les boutons)
        self.champ.vider()
        # Affiche tout de suite la nouvelle adresse, puis bascule la liaison en arrière-plan
        self.rafraichir()
        self._lancer_tache("appliquer", reseau.appliquer_ip, ancienne, ip)

    # ---------- Démarrage ----------

    def _session_changee(self, coche: bool) -> None:
        """Case « démarrage de la session » : active ou grise la case « arrière-plan »."""
        # La case « arrière-plan » n'a de sens que si le démarrage de la session est coché
        self._regler_case_arriere(coche)
        self._enregistrer_reglage("demarrage_session", coche)

    def _montrer_message_demarrage(self, texte: str) -> None:
        """Affiche le message d'erreur du groupe Démarrage, ou le cache s'il est vide."""
        self.message_demarrage.setText(texte)
        self.message_demarrage.setVisible(bool(texte))

    def _enregistrer_reglage(self, cle: str, valeur: bool) -> None:
        """Enregistre un réglage à la volée et met à jour le démarrage automatique."""
        try:
            # Enregistre dans config.json
            self._config.set(cle, valeur)
            # Crée, met à jour ou supprime le fichier de démarrage automatique
            autostart.synchroniser(self._config)
            self._montrer_message_demarrage("")
        except OSError as erreur:
            # Prévient l'utilisateur sans interrompre l'application
            detail = escape(str(getattr(erreur, "strerror", None) or erreur))
            self._montrer_message_demarrage(f'<span style="color:{COULEUR_ERREUR}">Enregistrement impossible : {detail}</span>')

    # ---------- État de l'appel et des boutons ----------

    def definir_etat_appel(self, etat: int) -> None:
        """Reçoit l'état de l'appel : pendant un appel, l'enregistrement d'une adresse est bloqué."""
        # Mémorise si un appel est en cours (sonnerie comprise)
        self._appel_en_cours = etat != ETAT_REPOS
        # Les boutons Bluetooth sont aussi concernés
        self.groupe_bluetooth.definir_etat_appel(etat)
        self._mettre_a_jour_boutons()

    def _mettre_a_jour_boutons(self) -> None:
        """Grise ou dégrise les boutons selon la saisie, les tests en cours et l'état de l'appel."""
        ip = self.champ.valeur()
        occupe = self._test_nouvelle_ip or self._enregistrement
        # Vérifier (liaison actuelle) : une seule vérification à la fois
        self.bouton_verifier_actuelle.setEnabled(not self._verification_actuelle)
        # Vérifier (nouvelle IP) : adresse valide et rien d'autre en cours
        self.bouton_verifier_ip.setEnabled(ip is not None and not occupe)
        # Enregistrer : test réussi pour cette adresse, pas d'appel et rien d'autre en cours
        self.bouton_enregistrer.setEnabled(ip is not None and ip == self._ip_testee_ok and not self._appel_en_cours and not occupe)
        # Explique pourquoi Enregistrer est grisé pendant un appel
        self.bouton_enregistrer.setToolTip("Indisponible pendant un appel" if self._appel_en_cours else "")
