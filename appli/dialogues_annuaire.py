"""Petites fenêtres de l'annuaire : choix entre plusieurs options, options d'export vers le téléphone, fichiers .vcf."""

from pathlib import Path

from PyQt6.QtCore import QStandardPaths, Qt
from PyQt6.QtWidgets import QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QListWidget, QMessageBox, QPushButton, QVBoxLayout, QWidget


def choisir(parent: QWidget, titre: str, question: str, options: list[str]) -> int | None:
    """Fenêtre avec un bouton par option et « Annuler » ; renvoie la position de l'option choisie, ou None."""
    fenetre = QDialog(parent)
    fenetre.setWindowTitle(titre)
    fenetre.setModal(True)
    resultat: list[int | None] = [None]
    page = QVBoxLayout(fenetre)
    page.setContentsMargins(16, 14, 16, 14)
    page.setSpacing(8)
    etiquette = QLabel(question)
    etiquette.setWordWrap(True)
    page.addWidget(etiquette)

    def choisi(position: int) -> None:
        resultat[0] = position
        fenetre.accept()

    for position, texte in enumerate(options):
        bouton = QPushButton(texte)
        bouton.setObjectName("petit")
        bouton.setMinimumHeight(30)
        bouton.clicked.connect(lambda _c=False, p=position: choisi(p))
        page.addWidget(bouton)
    annuler = QPushButton("Annuler")
    annuler.setObjectName("petit")
    annuler.clicked.connect(fenetre.reject)
    page.addSpacing(4)
    page.addWidget(annuler)
    fenetre.setMinimumWidth(320)
    fenetre.exec()
    return resultat[0]


def options_export_telephone(parent: QWidget, nb_ajouts: int, nb_modifications: int, nb_suppressions: int) -> tuple[bool, bool] | None:
    """Demande « exporter : [ ] les ajouts [ ] les suppressions » ; renvoie (ajouts, suppressions) ou None si annulé."""
    fenetre = QDialog(parent)
    fenetre.setWindowTitle("Exporter vers le téléphone")
    fenetre.setModal(True)
    page = QVBoxLayout(fenetre)
    page.setContentsMargins(16, 14, 16, 14)
    page.setSpacing(8)
    page.addWidget(QLabel("Exporter :"))
    ajouts = QCheckBox(f"les ajouts et modifications ({nb_ajouts} ajout(s), {nb_modifications} modification(s))")
    suppressions = QCheckBox(f"les suppressions ({nb_suppressions})")
    # Rien n'est coché d'avance : le choix est refait à chaque fois
    page.addWidget(ajouts)
    page.addWidget(suppressions)
    ok = QPushButton("Exporter")
    ok.setObjectName("petit")
    ok.setEnabled(False)
    annuler = QPushButton("Annuler")
    annuler.setObjectName("petit")
    ok.clicked.connect(fenetre.accept)
    annuler.clicked.connect(fenetre.reject)
    # « Exporter » n'est utilisable que si au moins une case est cochée
    for case in (ajouts, suppressions):
        case.toggled.connect(lambda _c: ok.setEnabled(ajouts.isChecked() or suppressions.isChecked()))
    boutons = QHBoxLayout()
    boutons.addStretch()
    boutons.addWidget(ok)
    boutons.addWidget(annuler)
    page.addLayout(boutons)
    fenetre.setMinimumWidth(380)
    if fenetre.exec() != QDialog.DialogCode.Accepted:
        return None
    return ajouts.isChecked(), suppressions.isChecked()


def dossier_documents() -> str:
    """Dossier « Documents » de l'utilisateur (sinon son dossier personnel)."""
    return QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation) or str(Path.home())


def choisir_fichier_a_lire(parent: QWidget) -> Path | None:
    """Explorateur de fichiers (dans Documents) pour choisir un .vcf à importer."""
    chemin, _filtre = QFileDialog.getOpenFileName(parent, "Importer un fichier VCF", dossier_documents(), "Contacts vCard (*.vcf);;Tous les fichiers (*)")
    return Path(chemin) if chemin else None


def choisir_fichier_a_ecrire(parent: QWidget) -> Path | None:
    """Explorateur de fichiers (dans Documents) qui demande le nom du .vcf à créer ; confirme avant d'écraser."""
    chemin, _filtre = QFileDialog.getSaveFileName(parent, "Exporter vers un fichier VCF", str(Path(dossier_documents()) / "contacts.vcf"), "Contacts vCard (*.vcf)", options=QFileDialog.Option.DontConfirmOverwrite)
    if not chemin:
        return None
    fichier = Path(chemin)
    if fichier.suffix.lower() != ".vcf":
        fichier = fichier.with_name(fichier.name + ".vcf")
    if fichier.exists() and not confirmer(parent, "Remplacer le fichier ?", f"« {fichier.name} » existe déjà. Le remplacer ?"):
        return None
    return fichier


def confirmer(parent: QWidget, titre: str, question: str, oui: str = "Oui", non: str = "Non") -> bool:
    """Question à deux boutons ; renvoie True pour « oui »."""
    boite = QMessageBox(parent)
    boite.setWindowTitle(titre)
    boite.setTextFormat(Qt.TextFormat.PlainText)
    boite.setText(question)
    bouton_oui = boite.addButton(oui, QMessageBox.ButtonRole.AcceptRole)
    boite.addButton(non, QMessageBox.ButtonRole.RejectRole)
    boite.setDefaultButton(boite.buttons()[-1])
    boite.exec()
    return boite.clickedButton() is bouton_oui


def informer(parent: QWidget, titre: str, texte: str) -> None:
    """Message d'information avec un bouton OK."""
    boite = QMessageBox(parent)
    boite.setWindowTitle(titre)
    boite.setText(texte)
    boite.setTextFormat(Qt.TextFormat.PlainText)
    boite.exec()


def confirmer_doublons(parent: QWidget, lignes: list[str]) -> bool:
    """Montre la liste des doublons à supprimer (une ligne par contact) ; renvoie True si l'utilisateur confirme."""
    fenetre = QDialog(parent)
    fenetre.setWindowTitle("Supprimer les doublons")
    fenetre.setModal(True)
    page = QVBoxLayout(fenetre)
    page.setContentsMargins(16, 14, 16, 14)
    page.setSpacing(8)
    question = QLabel(f"{len(lignes)} doublon(s) exact(s) seront supprimés de l'annuaire de Sarah (le téléphone n'est pas modifié) :")
    question.setWordWrap(True)
    page.addWidget(question)
    liste = QListWidget()
    # Texte brut : les noms viennent d'un téléphone ou d'un fichier
    liste.addItems(lignes)
    liste.setMinimumHeight(180)
    page.addWidget(liste)
    ok = QPushButton(f"Supprimer {len(lignes)} doublon(s)")
    ok.setObjectName("petit")
    annuler = QPushButton("Annuler")
    annuler.setObjectName("petit")
    annuler.setDefault(True)
    ok.clicked.connect(fenetre.accept)
    annuler.clicked.connect(fenetre.reject)
    boutons = QHBoxLayout()
    boutons.addStretch()
    boutons.addWidget(ok)
    boutons.addWidget(annuler)
    page.addLayout(boutons)
    fenetre.setMinimumWidth(520)
    return fenetre.exec() == QDialog.DialogCode.Accepted
