"""Base commune des pages qui montrent un numéro et les boutons d'appel : page « Appel » et page condensée.

Elle porte le cadre du numéro, les boutons vert / rouge / micro / Enregistrer, et toute la logique d'état de l'appel.
Les pages qui en héritent créent leurs boutons avec les méthodes « creer_… » puis les placent à leur façon.
"""

from PyQt6.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication, QLineEdit, QPushButton, QSizePolicy, QWidget

from . import icones_dessin
from .etats import ETAT_EN_APPEL, ETAT_REPOS, ETAT_SONNE
from .numero import filtrer, formater, limiter

# Temps pendant lequel le bouton rouge reste utilisable après un clic sur le vert (le suivi d'appel interroge le téléphone toutes les 2 s)
DELAI_ATTENTE_APPEL_MS = 10000


class BaseAppel(QWidget):
    """Numéro affiché + boutons d'appel, avec leurs règles (qui est actif, que fait chaque clic)."""

    # Demande d'appel vers le numéro affiché (bouton vert)
    appel_demande = pyqtSignal(str)
    # Demande de décrocher (bouton vert pendant la sonnerie)
    decrocher_demande = pyqtSignal()
    # Demande de raccrocher (bouton rouge, seulement s'il y a un appel ou une sonnerie)
    raccrocher_demande = pyqtSignal()
    # Demande de basculer le micro du téléphone
    mute_demande = pyqtSignal()
    # Émis à chaque changement d'état de l'appel (0 repos, 1 sonne, 2 en appel)
    etat_change = pyqtSignal(int)
    # Demande d'enregistrer le numéro affiché dans l'annuaire (le numéro est vide si le cadre est vide)
    enregistrer_demande = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        # État de l'appel (0 repos, 1 sonne, 2 en appel)
        self._etat = ETAT_REPOS
        # Copier le numéro avec ses espaces d'affichage ? (réglage de la page Paramètres)
        self._copie_avec_espaces = True
        # Garder le numéro affiché après l'appel ? (réglage de la page Paramètres)
        self._garder_dernier_numero = False
        # Vrai juste après un clic sur le vert, le temps que le suivi d'appel voie l'appel (le rouge reste alors utile)
        self._attente_appel = False
        # Touches du pavé (page Appel seulement), verrouillées pendant un appel
        self._touches: list[QPushButton] = []
        # Vrai pendant qu'on remet le texte en forme (évite de se rappeler soi-même)
        self._mise_en_forme = False
        # Widgets créés par les pages filles (certains peuvent rester à None)
        self.champ: QLineEdit | None = None
        self.bouton_retour: QPushButton | None = None
        self.bouton_vert: QPushButton | None = None
        self.bouton_rouge: QPushButton | None = None
        self.bouton_mute: QPushButton | None = None
        self.bouton_enregistrer: QPushButton | None = None
        self.bouton_copier: QPushButton | None = None
        self.bouton_coller: QPushButton | None = None
        self.bouton_effacer: QPushButton | None = None

    # ---------- Création des widgets ----------

    def creer_champ(self, nom_style: str = "") -> QLineEdit:
        """Crée le cadre du numéro : n'accepte que les caractères prévus par le téléphone, espacés à l'affichage."""
        champ = QLineEdit()
        if nom_style:
            champ.setObjectName(nom_style)
        # Place pour les espaces d'affichage (le numéro réel est limité par numero.filtrer)
        champ.setMaxLength(64)
        champ.textChanged.connect(self._mettre_en_forme)
        champ.textChanged.connect(self._mettre_a_jour_boutons)
        # La touche Entrée lance l'appel, comme le bouton vert
        champ.returnPressed.connect(self._appel_par_entree)
        self.champ = champ
        return champ

    def creer_bouton_retour(self, taille_icone: int = 40) -> QPushButton:
        """Crée le bouton ⌫ : supprime le dernier caractère (répétition si on reste appuyé)."""
        bouton = QPushButton()
        bouton.setObjectName("retour")
        bouton.setFlat(True)
        bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        bouton.setIconSize(QSize(taille_icone, taille_icone))
        bouton.setAutoRepeat(True)
        bouton.setAutoRepeatDelay(400)
        bouton.setAutoRepeatInterval(80)
        bouton.setIcon(icones_dessin.icone_efface())
        bouton.clicked.connect(self._retour_arriere)
        self.bouton_retour = bouton
        return bouton

    def creer_boutons_appel(self, taille_icone: int = 44, nom_style_mute: str = "mute") -> None:
        """Crée les boutons vert, rouge et micro (et les range dans self.bouton_vert / rouge / mute)."""
        self.bouton_vert = self._creer_grand_bouton("vert", icones_dessin.icone_decrocher(), taille_icone)
        self.bouton_vert.clicked.connect(self._demander_appel)
        self.bouton_rouge = self._creer_grand_bouton("rouge", icones_dessin.icone_raccrocher(), taille_icone)
        self.bouton_rouge.clicked.connect(self._demander_raccrocher)
        self.bouton_mute = self._creer_grand_bouton(nom_style_mute, icones_dessin.icone_micro(), taille_icone)
        self.bouton_mute.setCheckable(True)
        self.bouton_mute.setToolTip("Couper / remettre le micro du téléphone")
        self.bouton_mute.clicked.connect(self.mute_demande)

    def _creer_grand_bouton(self, nom: str, icone, taille_icone: int) -> QPushButton:
        """Crée un grand bouton à icône qui occupe toute sa case."""
        bouton = QPushButton()
        bouton.setObjectName(nom)
        bouton.setIcon(icone)
        bouton.setIconSize(QSize(taille_icone, taille_icone))
        bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        bouton.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        return bouton

    def creer_action(self, texte: str) -> QPushButton:
        """Crée un petit bouton d'action (Enregistrer, Copier, Coller, Effacer)."""
        bouton = QPushButton(texte)
        bouton.setObjectName("action")
        bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        bouton.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        return bouton

    def relier_enregistrer(self, bouton: QPushButton) -> None:
        """Déclare le bouton « Enregistrer » : un clic demande d'enregistrer le numéro affiché."""
        self.bouton_enregistrer = bouton
        bouton.clicked.connect(lambda _coche=False: self.enregistrer_demande.emit(filtrer(self.champ.text())))

    # ---------- Saisie ----------

    def _mettre_en_forme(self, texte: str) -> None:
        """Retire les caractères interdits et espace le numéro (« 01 23 45 67 89 »), en gardant le curseur."""
        if self._mise_en_forme:
            return
        brut = limiter(filtrer(texte))
        voulu = formater(brut)
        if voulu == texte:
            return
        # Nombre de caractères utiles (hors espaces) avant le curseur : c'est lui qu'on retrouve après la mise en forme
        avant_curseur = min(len(filtrer(texte[:self.champ.cursorPosition()])), len(brut))
        self._mise_en_forme = True
        self.champ.setText(voulu)
        position, vus = 0, 0
        while position < len(voulu) and vus < avant_curseur:
            if voulu[position] != " ":
                vus += 1
            position += 1
        self.champ.setCursorPosition(position)
        self._mise_en_forme = False

    def definir_copie_avec_espaces(self, actif: bool) -> None:
        """Règle si « Copier » garde les espaces d'affichage du numéro."""
        self._copie_avec_espaces = actif

    def definir_garder_dernier_numero(self, actif: bool) -> None:
        """Règle si le numéro reste affiché après l'appel."""
        self._garder_dernier_numero = actif

    def numero(self) -> str:
        """Le numéro affiché, sans espace."""
        return filtrer(self.champ.text())

    def _retour_arriere(self) -> None:
        """Supprime le dernier caractère du numéro."""
        self.champ.setText(self.champ.text()[:-1])

    def _copier(self) -> None:
        """Copie le numéro dans le presse-papiers, avec ou sans les espaces d'affichage."""
        texte = self.champ.text()
        QApplication.clipboard().setText(texte if self._copie_avec_espaces else filtrer(texte))

    def _coller(self) -> None:
        """Colle le presse-papiers dans le cadre, réduit aux caractères autorisés."""
        texte = filtrer(QApplication.clipboard().text())
        if texte:
            self.champ.insert(texte)

    def _effacer(self) -> None:
        """Vide complètement le cadre."""
        self.champ.clear()

    # ---------- Boutons vert et rouge ----------

    def _appel_par_entree(self) -> None:
        """Entrée dans le cadre : comme un clic sur le vert."""
        self._demander_appel()

    def _demander_appel(self) -> None:
        """Vert : décroche pendant la sonnerie ; hors appel, appelle le numéro affiché ; sinon ne fait rien."""
        if self._etat == ETAT_SONNE:
            self.decrocher_demande.emit()
            return
        numero = self.numero()
        if self._etat == ETAT_REPOS and numero:
            self.appel_demande.emit(numero)
            # Le rouge doit marcher tout de suite, avant que le suivi d'appel ait vu l'appel
            self._attente_appel = True
            QTimer.singleShot(DELAI_ATTENTE_APPEL_MS, self._fin_attente_appel)

    def lancer_appel(self, numero: str) -> None:
        """Compose ce numéro (par exemple depuis l'annuaire) : l'affiche dans le cadre puis appuie sur le vert."""
        if self._etat != ETAT_REPOS:
            return
        self.champ.setText(filtrer(numero))
        self._demander_appel()

    def etat_appel(self) -> int:
        """État actuel de l'appel (0 repos, 1 sonne, 2 en appel)."""
        return self._etat

    def _fin_attente_appel(self) -> None:
        self._attente_appel = False

    def _demander_raccrocher(self) -> None:
        """Rouge : raccroche s'il y a un appel, une sonnerie ou un appel qui vient d'être demandé ; sinon ne fait rien."""
        if self._etat != ETAT_REPOS or self._attente_appel:
            self.raccrocher_demande.emit()

    # ---------- État de l'appel ----------

    def definir_etat_appel(self, etat: int, numero: str | None = None) -> None:
        """Applique l'état de l'appel (0 repos, 1 sonne, 2 en appel) et l'éventuel numéro de l'appelant."""
        ancien = self._etat
        self._etat = etat
        if etat != ancien:
            self._attente_appel = False
        if etat == ETAT_REPOS:
            # Fin d'appel : le micro n'est plus coupé ; le numéro disparaît, sauf si l'utilisateur veut le garder
            self.bouton_mute.setChecked(False)
            if not self._garder_dernier_numero:
                self.champ.clear()
        elif numero is not None:
            # Appel reçu : affiche le numéro de l'appelant
            self.champ.setText(filtrer(numero))
        self._mettre_a_jour_boutons()
        # Prévient le reste de l'application (la page Paramètres bloque l'enregistrement pendant un appel)
        self.etat_change.emit(etat)

    def definir_mute(self, actif: bool) -> None:
        """Reflète l'état réel du micro du téléphone sur le bouton du micro."""
        self.bouton_mute.setChecked(actif)
        self._mettre_a_jour_boutons()

    def _mettre_a_jour_boutons(self, *_arguments) -> None:
        """Active ou désactive chaque bouton selon l'état de l'appel et le contenu du cadre."""
        repos = self._etat == ETAT_REPOS
        en_appel = self._etat == ETAT_EN_APPEL
        a_un_numero = bool(self.champ.text())
        # Pendant un appel, le cadre n'est plus modifiable (mais on peut toujours le copier et l'enregistrer)
        self.champ.setReadOnly(not repos)
        for touche in self._touches:
            touche.setEnabled(repos)
        # Retour arrière et Effacer : seulement hors appel et s'il y a quelque chose à effacer
        self.bouton_retour.setEnabled(repos and a_un_numero)
        if self.bouton_effacer is not None:
            self.bouton_effacer.setEnabled(repos and a_un_numero)
        if self.bouton_coller is not None:
            self.bouton_coller.setEnabled(repos)
        # Copier : possible tant qu'un numéro est affiché
        if self.bouton_copier is not None:
            self.bouton_copier.setEnabled(a_un_numero)
        # Vert et rouge restent toujours cliquables (et gardent leur couleur) : sans effet s'il n'y a rien à faire
        self.bouton_vert.setEnabled(True)
        self.bouton_rouge.setEnabled(True)
        # Micro : pendant un appel, ou tant que le micro du téléphone est resté coupé (pour pouvoir le remettre)
        self.bouton_mute.setEnabled(en_appel or self.bouton_mute.isChecked())
