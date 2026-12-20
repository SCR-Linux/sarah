"""Chef d'orchestre de l'annuaire : ouvre les fenêtres, enchaîne les échanges avec le téléphone et les fichiers.

Il est partagé par la page « Annuaire » et la page condensée : les deux n'ont qu'à appeler ses méthodes et à écouter ses signaux.
Aucune écriture dans le téléphone n'a lieu sans confirmation, sans sauvegarde VCF préalable et sans contrôle ensuite.
"""

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QMenu, QWidget

from . import vcf
from .annuaire import Annuaire, ErreurAnnuaire
from .config import Config
from .contact import TRI_ANCIEN, TRI_AZ, TRI_RECENT, TRI_ZA, Contact
from .contacts_telephone import ErreurTelephone, Telephone
from .dialogues_annuaire import (
    choisir,
    choisir_fichier_a_ecrire,
    choisir_fichier_a_lire,
    confirmer,
    confirmer_doublons,
    options_export_telephone,
)
from .fenetre_contact import FenetreContact
from .fenetre_doublons_numeros import FenetreDoublonsNumeros
from .fenetre_profils import FenetreProfils
from .taches import Executeur

# Libellés des tris, dans l'ordre du menu
LIBELLES_TRI = ((TRI_AZ, "Trier de A à Z"), (TRI_ZA, "Trier de Z à A"), (TRI_RECENT, "Plus récents d'abord"), (TRI_ANCIEN, "Plus anciens d'abord"))


class _Navigation:
    """Passage au contact précédent / suivant dans la fenêtre « Modifier le contact » (ordre de la liste affichée)."""

    def __init__(self, controleur: "ControleurAnnuaire") -> None:
        self._controleur = controleur

    def voisin(self, identifiant: str, decalage: int):
        ordre = [c.id for _titre, contacts in self._controleur.annuaire.sections() for c in contacts]
        if identifiant not in ordre:
            return None
        cible = ordre.index(identifiant) + decalage
        if not 0 <= cible < len(ordre):
            return None
        return self._controleur.annuaire.trouver(ordre[cible])

    def enregistrer(self, contact) -> None:
        self._controleur._essayer(lambda: self._controleur.annuaire.modifier(contact), "Contact modifié.")


class ControleurAnnuaire(QObject):
    """Actions de l'annuaire (ajouter, modifier, importer, exporter, actualiser, profils, appeler)."""

    # Les contacts, les profils ou le tri ont changé : les listes doivent se redessiner
    change = pyqtSignal()
    # Message à montrer à l'utilisateur : (texte, est une erreur ?)
    message = pyqtSignal(str, bool)
    # Vrai pendant un échange avec le téléphone (les boutons d'échange sont alors grisés)
    occupe = pyqtSignal(bool)
    # L'utilisateur veut appeler ce numéro
    appeler_demande = pyqtSignal(str)
    # L'utilisateur a choisi « Paramètres » dans le menu (mode condensé)
    parametres_demande = pyqtSignal()

    def __init__(self, annuaire: Annuaire, config: Config) -> None:
        super().__init__()
        self.annuaire = annuaire
        self._config = config
        # Fenêtre parente des boîtes de dialogue (donnée par la fenêtre principale)
        self._fenetre: QWidget | None = None
        self._executeur = Executeur(self)
        self._occupe = False

    def definir_fenetre(self, fenetre: QWidget) -> None:
        self._fenetre = fenetre

    # ---------- Contacts ----------

    def ajouter(self, numero: str = "") -> None:
        """Ouvre la fenêtre de création d'un contact (avec ce numéro déjà rempli, s'il y en a un)."""
        contact = Contact(numeros=[{"type": "mobile", "numero": numero}] if numero else [])
        fenetre = FenetreContact(self._fenetre, contact, "Nouveau contact", nouveau=True)
        if fenetre.exec() != FenetreContact.DialogCode.Accepted:
            return
        self._essayer(lambda: self.annuaire.ajouter(fenetre.contact()), "Contact enregistré.")

    def enregistrer_numero(self, numero: str) -> None:
        """Bouton « Enregistrer » : modifie le contact qui a ce numéro, sinon en crée un avec ce numéro."""
        connu = self.annuaire.trouver_par_numero(numero)
        if connu is not None:
            self.modifier(connu.id)
        else:
            self.ajouter(numero)

    def modifier(self, identifiant: str) -> None:
        """Ouvre la fenêtre de modification d'un contact."""
        contact = self.annuaire.trouver(identifiant)
        if contact is None:
            return
        fenetre = FenetreContact(self._fenetre, contact.copie(), "Modifier le contact", navigation=_Navigation(self))
        if fenetre.exec() != FenetreContact.DialogCode.Accepted:
            return
        self._essayer(lambda: self.annuaire.modifier(fenetre.contact()), "Contact modifié.")

    def supprimer(self, identifiant: str) -> None:
        """Supprime un contact après confirmation."""
        contact = self.annuaire.trouver(identifiant)
        if contact is None:
            return
        question = f"Supprimer « {contact.nom_affiche or 'ce contact'} » de l'annuaire de Sarah ?"
        if contact.tel_id:
            question += "\nIl ne sera supprimé du téléphone que si tu exportes les suppressions."
        if confirmer(self._fenetre, "Supprimer le contact ?", question, oui="Supprimer", non="Annuler"):
            self._essayer(lambda: self.annuaire.supprimer(identifiant), "Contact supprimé.")

    def appeler(self, identifiant: str) -> None:
        """Appelle un contact : numéro par défaut, numéro unique, ou menu des numéros à l'endroit de la souris."""
        contact = self.annuaire.trouver(identifiant)
        if contact is None:
            return
        if not contact.numeros:
            self.message.emit("Ce contact n'a pas de numéro.", True)
            return
        if 0 <= contact.defaut < len(contact.numeros):
            self.appeler_demande.emit(contact.numeros[contact.defaut]["numero"])
        elif len(contact.numeros) == 1:
            self.appeler_demande.emit(contact.numeros[0]["numero"])
        else:
            menu = QMenu(self._fenetre)
            for (type_numero, affiche), brut in zip(contact.numeros_affiches(), (n["numero"] for n in contact.numeros)):
                menu.addAction(f"{type_numero} : {affiche}").triggered.connect(lambda _c=False, n=brut: self.appeler_demande.emit(n))
            # Comme un menu contextuel : s'ouvre là où est la souris
            menu.exec(QCursor.pos())

    def _essayer(self, action, succes: str) -> None:
        """Exécute un changement de l'annuaire et en montre le résultat."""
        try:
            action()
        except (ErreurAnnuaire, OSError) as erreur:
            self.message.emit(f"Échec : {getattr(erreur, 'strerror', None) or erreur}", True)
        else:
            self.message.emit(succes, False)
        self.change.emit()

    def gerer_doublons_numeros(self) -> None:
        """Ouvre le gestionnaire de doublons par numéros (deux contacts qui ont un numéro en commun)."""
        fenetre = FenetreDoublonsNumeros(self._fenetre, self.annuaire, self.change.emit)
        if not fenetre.trouve:
            self.message.emit("Aucun doublon trouvé.", False)
            return
        fenetre.exec()
        self.change.emit()

    def supprimer_doublons(self) -> None:
        """Supprime de l'annuaire de Sarah les contacts en double exact, après confirmation (le téléphone n'est pas touché)."""
        plan = self.annuaire.doublons()
        if not plan:
            self.message.emit("Aucun doublon trouvé.", False)
            return
        lignes = []
        for garde, supprime in plan:
            def resume(contact: Contact) -> str:
                numeros = ", ".join(f"{type_numero} {numero}" for type_numero, numero in contact.numeros_affiches()) or "aucun numéro"
                return f"{numeros}"
            lignes.append(f"{garde.nom_affiche} — supprimé : {resume(supprime)}   |   gardé : {resume(garde)}")
        if not confirmer_doublons(self._fenetre, lignes):
            return
        try:
            nombre = self.annuaire.supprimer_doublons(plan)
        except OSError as erreur:
            self.message.emit(f"Échec : {erreur.strerror or erreur}", True)
            return
        self.message.emit(f"{nombre} doublon(s) supprimé(s). Les suppressions iront dans le téléphone quand tu exporteras les suppressions.", False)
        self.change.emit()

    # ---------- Profils et tri ----------

    def charger_profil(self, indice: int) -> None:
        self._essayer(lambda: self.annuaire.charger_profil(indice), f"Profil « {self.annuaire.noms_profils[indice]} » chargé.")

    def gerer_profils(self) -> None:
        FenetreProfils(self._fenetre, self.annuaire, self.change.emit).exec()
        self.change.emit()

    def definir_tri(self, tri: str) -> None:
        try:
            self.annuaire.definir_tri(tri)
        except (ErreurAnnuaire, OSError) as erreur:
            self.message.emit(f"Échec : {getattr(erreur, 'strerror', None) or erreur}", True)
        self.change.emit()

    def construire_menu(self, condense: bool, parent: QWidget) -> QMenu:
        """Menu « burger » : échanges (mode condensé seulement), profils, tris, puis « Paramètres » (mode condensé) tout en bas."""
        menu = QMenu(parent)
        if condense:
            for texte, action in (("Importer", self.importer), ("Exporter", self.exporter), ("Actualiser", self.actualiser)):
                entree = menu.addAction(texte)
                entree.setEnabled(not self._occupe)
                entree.triggered.connect(lambda _c=False, a=action: a())
            menu.addSeparator()
        for position in range(len(self.annuaire.noms_profils)):
            # Coche et texte alignés comme les options de tri ; le nombre de contacts suit le nom
            entree = menu.addAction(self.annuaire.libelle_profil(position))
            entree.setCheckable(True)
            entree.setChecked(position == self.annuaire.indice_actif)
            entree.triggered.connect(lambda _c=False, p=position: self.charger_profil(p))
        menu.addAction("Gérer les profils…").triggered.connect(lambda _c=False: self.gerer_profils())
        menu.addSeparator()
        for tri, texte in LIBELLES_TRI:
            entree = menu.addAction(texte)
            entree.setCheckable(True)
            entree.setChecked(tri == self.annuaire.tri)
            entree.triggered.connect(lambda _c=False, t=tri: self.definir_tri(t))
        menu.addSeparator()
        menu.addAction("Gérer les doublons par numéros").triggered.connect(lambda _c=False: self.gerer_doublons_numeros())
        menu.addAction("Supprimer automatiquement tous les doublons").triggered.connect(lambda _c=False: self.supprimer_doublons())
        if condense:
            menu.addSeparator()
            menu.addAction("Paramètres").triggered.connect(lambda _c=False: self.parametres_demande.emit())
        return menu

    # ---------- Import ----------

    def importer(self) -> None:
        """Importer : choix entre le téléphone actif et un fichier VCF."""
        choix = choisir(self._fenetre, "Importer", "Importer les contacts depuis :", ["Le téléphone actif", "Un fichier VCF"])
        if choix == 0:
            self._importer_telephone()
        elif choix == 1:
            self._importer_fichier()

    def _importer_fichier(self) -> None:
        chemin = choisir_fichier_a_lire(self._fenetre)
        if chemin is None:
            return
        try:
            lus = vcf.lire_fichier(chemin)
            ajoutes, ignores = self.annuaire.importer_fichier(lus)
        except (vcf.ErreurVcf, OSError) as erreur:
            self.message.emit(f"Import impossible : {getattr(erreur, 'strerror', None) or erreur}", True)
            return
        self.message.emit(f"{ajoutes} contact(s) importé(s), {ignores} doublon(s) ignoré(s).", False)
        self.change.emit()

    def _importer_telephone(self) -> None:
        if not self._pret_pour_telephone():
            return
        ip = self._config.get("ip_telephone")
        self._demarrer("Lecture des contacts du téléphone…", lambda: Telephone(ip).lire(), self._apres_lecture_import)

    def _apres_lecture_import(self, lus, erreur) -> None:
        self._terminer()
        if erreur is not None:
            self.message.emit(f"Import impossible : {erreur}", True)
            return
        if not lus:
            self.message.emit("Le téléphone ne contient aucun contact.", False)
            return
        ids_lus = {c.tel_id for c in lus}
        remplaces = sum(1 for c in self.annuaire.contacts if c.tel_id in ids_lus)
        if remplaces and not confirmer(self._fenetre, "Importer depuis le téléphone ?", f"{remplaces} contact(s) déjà présents dans Sarah seront remplacés par la version du téléphone.", oui="Importer", non="Annuler"):
            return
        try:
            ajoutes, remplaces = self.annuaire.importer_du_telephone(lus)
            self._lier_telephone()
        except (ErreurAnnuaire, OSError) as erreur:
            self.message.emit(f"Échec : {getattr(erreur, 'strerror', None) or erreur}", True)
            return
        self.message.emit(f"Import terminé : {ajoutes} ajouté(s), {remplaces} mis à jour.", False)
        self.change.emit()

    # ---------- Export ----------

    def exporter(self) -> None:
        """Exporter : choix entre le téléphone actif et un fichier VCF."""
        choix = choisir(self._fenetre, "Exporter", "Exporter les contacts vers :", ["Le téléphone actif", "Un fichier VCF"])
        if choix == 0:
            self._exporter_telephone()
        elif choix == 1:
            self._exporter_fichier()

    def _exporter_fichier(self) -> None:
        if not self.annuaire.contacts:
            self.message.emit("Rien à exporter : l'annuaire de ce profil est vide.", True)
            return
        chemin = choisir_fichier_a_ecrire(self._fenetre)
        if chemin is None:
            return
        try:
            vcf.ecrire_fichier(chemin, self.annuaire.contacts)
        except OSError as erreur:
            self.message.emit(f"Export impossible : {erreur.strerror or erreur}", True)
            return
        self.message.emit(f"{len(self.annuaire.contacts)} contact(s) exporté(s) dans « {chemin.name} ».", False)

    def _exporter_telephone(self) -> None:
        if not self._pret_pour_telephone():
            return
        ajouts, modifies, supprimes = self.annuaire.a_envoyer()
        choix = options_export_telephone(self._fenetre, len(ajouts), len(modifies), len(supprimes))
        if choix is None:
            return
        veut_ajouts, veut_suppressions = choix
        ip = self._config.get("ip_telephone")
        self._demarrer("Lecture des contacts du téléphone…", lambda: Telephone(ip).lire(), lambda lus, erreur: self._apres_lecture_export(lus, erreur, veut_ajouts, veut_suppressions))

    def _apres_lecture_export(self, lus, erreur, veut_ajouts: bool, veut_suppressions: bool) -> None:
        self._terminer()
        if erreur is not None:
            self.message.emit(f"Export impossible : {erreur}", True)
            return
        presents = {c.tel_id for c in lus}
        liens, _pour_sarah, pour_telephone = self.annuaire.plan_rapprochement(lus)
        ajouts = pour_telephone if veut_ajouts else []
        modifies = [c for c in self.annuaire.contacts if c.tel_id in presents and c.tel_modifie] if veut_ajouts else []
        supprimes = [s for s in self.annuaire.supprimes if s in presents] if veut_suppressions else []
        # Les suppressions dont le contact n'existe plus dans le téléphone sont simplement oubliées
        oubliees = [s for s in self.annuaire.supprimes if s not in presents] if veut_suppressions else []
        if not (ajouts or modifies or supprimes):
            if oubliees or (liens and veut_ajouts):
                self._terminer_sans_ecriture(liens if veut_ajouts else [], oubliees)
            self.message.emit("Rien à envoyer : le téléphone a déjà tout.", False)
            return
        resume = f"{len(ajouts)} ajout(s), {len(modifies)} modification(s), {len(supprimes)} suppression(s)"
        if not confirmer(self._fenetre, "Exporter vers le téléphone ?", f"Envoyer au téléphone : {resume}.\nUne sauvegarde VCF des contacts du téléphone est faite avant.", oui="Exporter", non="Annuler"):
            return
        self._terminer_sans_ecriture(liens if veut_ajouts else [], oubliees)
        self._ecrire_telephone(ajouts, modifies, supprimes, oubliees)

    def _terminer_sans_ecriture(self, liens, oubliees) -> None:
        """Relie les contacts identiques et oublie les suppressions devenues inutiles (rien n'est écrit dans le téléphone)."""
        try:
            self.annuaire.appliquer_rapprochement(liens, [])
            if oubliees:
                self.annuaire.marquer_envoyes({}, [], oubliees)
        except OSError as erreur:
            self.message.emit(f"Enregistrement impossible : {erreur.strerror or erreur}", True)
        self.change.emit()

    # ---------- Actualiser ----------

    def actualiser(self) -> None:
        """Actualiser : ajoute à Sarah ce qui manque de son côté et au téléphone ce qui manque du sien, sans rien supprimer ni remplacer."""
        if not self._pret_pour_telephone():
            return
        ip = self._config.get("ip_telephone")
        self._demarrer("Lecture des contacts du téléphone…", lambda: Telephone(ip).lire(), self._apres_lecture_actualiser)

    def _apres_lecture_actualiser(self, lus, erreur) -> None:
        self._terminer()
        if erreur is not None:
            self.message.emit(f"Actualisation impossible : {erreur}", True)
            return
        liens, pour_sarah, pour_telephone = self.annuaire.plan_rapprochement(lus)
        if not (liens or pour_sarah or pour_telephone):
            self.message.emit("Tout est déjà à jour.", False)
            return
        resume = f"{len(pour_sarah)} contact(s) seront ajoutés à Sarah et {len(pour_telephone)} au téléphone."
        if not confirmer(self._fenetre, "Actualiser ?", f"{resume}\nRien ne sera supprimé ni remplacé.", oui="Confirmer", non="Annuler"):
            return
        try:
            self.annuaire.appliquer_rapprochement(liens, pour_sarah)
            self._lier_telephone()
        except OSError as erreur:
            self.message.emit(f"Enregistrement impossible : {erreur.strerror or erreur}", True)
            return
        self.change.emit()
        if pour_telephone:
            self._ecrire_telephone(pour_telephone, [], [], [], debut=f"{len(pour_sarah)} ajouté(s) à Sarah. ")
        else:
            self.message.emit(f"Actualisation terminée : {len(pour_sarah)} contact(s) ajouté(s) à Sarah.", False)

    # ---------- Écriture dans le téléphone ----------

    def _ecrire_telephone(self, ajouts: list[Contact], modifies: list[Contact], supprimes: list[str], oubliees: list[str], debut: str = "") -> None:
        """Envoie les changements au téléphone dans un fil séparé (sauvegarde, écriture, contrôle)."""
        ip = self._config.get("ip_telephone")
        # Copies : le fil de travail ne touche jamais aux objets de l'annuaire
        copies_ajouts = [c.copie() for c in ajouts]
        copies_modifies = [c.copie() for c in modifies]
        ids_ajouts = [c.id for c in ajouts]
        ids_modifies = [c.id for c in modifies]
        self._demarrer(
            "Écriture dans le téléphone…",
            lambda: Telephone(ip).ecrire(copies_ajouts, copies_modifies, supprimes),
            lambda resultat, erreur: self._apres_ecriture(resultat, erreur, ids_ajouts, ids_modifies, supprimes + oubliees, debut),
        )

    def _apres_ecriture(self, resultat, erreur, ids_ajouts: list[str], ids_modifies: list[str], supprimes: list[str], debut: str) -> None:
        self._terminer()
        if erreur is not None:
            detail = str(erreur) if isinstance(erreur, ErreurTelephone) else f"{type(erreur).__name__}"
            self.message.emit(f"{debut}Écriture dans le téléphone échouée : {detail}. Le téléphone a pu être modifié en partie : une sauvegarde VCF de ses contacts est dans ~/.config/sarah.", True)
            return
        nouveaux, sauvegarde = resultat
        try:
            self.annuaire.marquer_envoyes(nouveaux, ids_modifies, supprimes)
        except OSError as erreur_disque:
            self.message.emit(f"Téléphone mis à jour, mais enregistrement impossible : {erreur_disque.strerror or erreur_disque}", True)
            return
        self.message.emit(f"{debut}Téléphone mis à jour ({len(nouveaux)} ajout(s), {len(ids_modifies)} modification(s), {len(supprimes)} suppression(s)). Sauvegarde : {sauvegarde.name}", False)
        self.change.emit()

    # ---------- Outils ----------

    def _pret_pour_telephone(self) -> bool:
        """Vérifie qu'aucun échange n'est en cours et que le profil est bien celui de ce téléphone."""
        if self._occupe:
            self.message.emit("Un échange avec le téléphone est déjà en cours.", True)
            return False
        try:
            self.annuaire.verifier_telephone(self._config.get("bt_telephone"))
        except ErreurAnnuaire as erreur:
            self.message.emit(str(erreur), True)
            return False
        return True

    def _lier_telephone(self) -> None:
        """Lie le profil au téléphone actif s'il n'est lié à aucun."""
        adresse = self._config.get("bt_telephone")
        if adresse and not self.annuaire.telephone:
            self.annuaire.lier_telephone(adresse)

    def _demarrer(self, texte: str, fonction, rappel) -> None:
        self._occupe = True
        self.occupe.emit(True)
        self.message.emit(texte, False)
        self._executeur.lancer(fonction, rappel)

    def _terminer(self) -> None:
        self._occupe = False
        self.occupe.emit(False)
