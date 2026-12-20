"""Point d'entrée : python3 -m appli

Options :
    --demo          raccourcis cachés pour simuler des appels (Ctrl+Maj+0 / 1 / 2)
    --sonnerie=N    (essai) simule une sonnerie N secondes après le lancement, pendant 20 s : permet de vérifier
                    que la fenêtre de sonnerie passe devant un jeu ; n'envoie rien au téléphone
    --arriere-plan  démarre sans fenêtre (icône seule dans la zone de notification)
    --afficher      force l'affichage de la fenêtre, même si Sarah est réglée pour s'ouvrir en arrière-plan
    --page=parametres  ouvre la page Paramètres (utilisé pour le redémarrage)
    --appeler N     appelle le numéro N (Sarah est lancée si besoin)
    --ajouter N     ouvre l'enregistrement d'un contact avec le numéro N
    tel:N           lien d'appel (Sarah demande confirmation avant d'appeler)
"""

import os
import signal
import sys

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from . import autostart, integration_bureau, protocole, selection, zone_notification
from .config import Config
from .fenetre import FenetrePrincipale
from . import icone
from .icone import icone_fenetre
from .instance_unique import InstanceUnique
from .surveillant import Surveillant
from .theme import appliquer_theme_sombre


def main() -> int:
    """Lance l'application et renvoie son code de sortie."""
    arguments = sys.argv[1:]
    # Crée l'application Qt
    app = QApplication(sys.argv)
    app.setApplicationName("Sarah")
    # Lit les réglages enregistrés (le jeu d'icônes en fait partie) avant de créer la moindre icône
    config = Config()
    icone.definir_theme(config.get("theme_icones"))
    app.setWindowIcon(icone_fenetre())
    # Une seule Sarah à la fois : si une autre tourne déjà, on la réveille (sauf lancement en arrière-plan) et on s'arrête
    instance = InstanceUnique(protocole.nom_serveur(os.getuid()))
    # Action demandée par la ligne de commande (--appeler, --ajouter, ou un lien tel:) : transmise à la Sarah ouverte
    action = selection.action_depuis_arguments(arguments)
    if action:
        reveil = protocole.message_action(*action)
    else:
        reveil = None if "--arriere-plan" in arguments else protocole.MESSAGE_AFFICHER
    if instance.joindre_instance_existante(reveil):
        return 0
    if not instance.demarrer():
        # Sans cette protection, deux Sarah pourraient tourner : on préfère prévenir
        print("[Sarah] Impossible de vérifier si Sarah est déjà ouverte.", file=sys.stderr)
    # Force le thème sombre
    appliquer_theme_sombre(app)
    try:
        # Met le démarrage automatique en accord avec les réglages (cochés par défaut)
        autostart.synchroniser(config)
    except OSError as erreur:
        # Un échec ne doit pas empêcher Sarah de démarrer
        print(f"[Sarah] Démarrage automatique non mis à jour : {erreur}", file=sys.stderr)
    # Crée la fenêtre (le mode démo ajoute des raccourcis de simulation)
    # Option d'essai --sonnerie=N : mode démonstration + une sonnerie simulée au bout de N secondes
    delai_sonnerie = next((int(a.split("=", 1)[1]) for a in arguments if a.startswith("--sonnerie=") and a.split("=", 1)[1].isdigit()), None)
    fenetre = FenetrePrincipale(config, demo=("--demo" in arguments) or delai_sonnerie is not None)
    if fenetre.demo:
        # Rappel : en démonstration, le téléphone n'est ni interrogé ni commandé (aucune vraie sonnerie n'est détectée)
        print("[Sarah] Mode démonstration : le téléphone n'est pas interrogé. Pour un vrai appel, lancer sans --demo ni --sonnerie.", file=sys.stderr)
    fenetre.quitter_demande.connect(app.quit)
    # Quand le réglage « Thème » change, les icônes de la fenêtre sont redessinées avec le bon jeu
    # (le jeu d'icônes est changé en premier, puis les icônes sont redessinées)
    fenetre.page_parametres.theme_change.connect(icone.definir_theme)
    fenetre.page_parametres.theme_change.connect(lambda _nom: (app.setWindowIcon(icone_fenetre()), fenetre.setWindowIcon(icone_fenetre())))
    # Un second lancement ramène la fenêtre devant, ou demande une action (appeler, ajouter, lien tel:)
    instance.affichage_demande.connect(fenetre.afficher_et_lever)
    instance.action_demandee.connect(fenetre.action_externe)
    try:
        # Garde à jour le fichier qui fait de Sarah l'application des liens d'appel, si l'utilisateur l'a choisi
        integration_bureau.synchroniser()
    except OSError as erreur:
        print(f"[Sarah] Liens d'appel non mis à jour : {erreur}", file=sys.stderr)

    # Surveillance de la liaison (adb + Bluetooth), reconnexion automatique, icône d'appel
    surveillant = Surveillant(config)
    fenetre.page_appel.etat_change.connect(surveillant.definir_etat_appel)
    groupe = fenetre.page_parametres.groupe_bluetooth
    groupe.deconnexion_voulue.connect(surveillant.deconnexion_voulue)
    groupe.connexion_voulue.connect(surveillant.connexion_voulue)
    # À la fermeture (Quitter, fin de session, Ctrl+C) : déconnecte le Bluetooth et coupe adb
    app.aboutToQuit.connect(surveillant.fermer_proprement)
    app.aboutToQuit.connect(fenetre.suivi.arreter)
    app.aboutToQuit.connect(fenetre.notification.hide)
    app.aboutToQuit.connect(fenetre.proposition.hide)
    for numero in (signal.SIGINT, signal.SIGTERM):
        signal.signal(numero, lambda *_: app.quit())
    # Laisse Python traiter ces signaux de temps en temps (Qt ne rend pas la main à Python tout seul)
    minuteur_signaux = QTimer()
    minuteur_signaux.start(1000)
    minuteur_signaux.timeout.connect(lambda: None)

    # Icône de la zone de notification, si le bureau en offre une
    icone_ok = zone_notification.disponible()
    if icone_ok:
        zone = zone_notification.ZoneNotification()
        zone.ouvrir_demande.connect(fenetre.afficher_et_lever)
        zone.appeler_demande.connect(lambda: fenetre.afficher_et_lever("appel"))
        zone.annuaire_demande.connect(lambda: fenetre.afficher_et_lever("annuaire"))
        zone.parametres_demande.connect(lambda: fenetre.afficher_et_lever("parametres"))
        zone.quitter_demande.connect(app.quit)
        # La surveillance de la liaison change l'icône et son texte de survol
        surveillant.etat_change.connect(zone.definir_liaison)
        zone.show()
        # Quand le réglage « Thème » change, les icônes sont redessinées avec le bon jeu
        fenetre.page_parametres.theme_change.connect(lambda _nom: zone.redessiner())
        # Fermer la fenêtre la masque ; Sarah ne s'arrête qu'avec Quitter
        fenetre.masquer_a_la_fermeture = True
        app.setQuitOnLastWindowClosed(False)
    else:
        print("[Sarah] Pas de zone de notification : la fenêtre reste toujours affichée.", file=sys.stderr)

    # Lancement en arrière-plan : option --arriere-plan ou réglage « toujours » ; --afficher l'emporte
    en_arriere_plan = ("--arriere-plan" in arguments or config.get("toujours_arriere_plan")) and "--afficher" not in arguments
    # Sans icône, une fenêtre masquée serait introuvable : on l'affiche
    if not (en_arriere_plan and icone_ok):
        fenetre.show()
    # Première mesure de la liaison, puis une toutes les 5 secondes
    surveillant.demarrer()
    # Suivi des appels du téléphone (inactif en mode démonstration)
    fenetre.demarrer_suivi()
    if action:
        # Sarah vient d'être lancée par un lien d'appel ou une commande : exécute l'action une fois tout en place
        QTimer.singleShot(1500, lambda: fenetre.action_externe(*action))
    if delai_sonnerie is not None:
        # Sonnerie simulée, puis fin de sonnerie 20 s plus tard
        QTimer.singleShot(delai_sonnerie * 1000, lambda: fenetre.appliquer_etat_appel(1, "+33612345678"))
        QTimer.singleShot((delai_sonnerie + 20) * 1000, lambda: fenetre.appliquer_etat_appel(0, ""))
    if "--page=parametres" in arguments:
        # Lancement après un redémarrage demandé depuis les Paramètres : revient sur cette page
        QTimer.singleShot(0, lambda: fenetre.afficher_et_lever("parametres"))
    # Boucle principale
    code = app.exec()
    if fenetre.redemarrage_demande:
        # Redémarrage voulu : la fermeture propre a eu lieu (aboutToQuit) ; on libère le nom d'instance puis on relance Sarah
        instance.arreter()
        os.chdir(autostart.DOSSIER_PROJET)
        os.execv(sys.executable, [sys.executable, "-m", autostart.NOM_PAQUET, "--afficher", "--page=parametres"])
    return code


# Lance main() quand le module est exécuté directement
if __name__ == "__main__":
    sys.exit(main())
