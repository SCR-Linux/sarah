# Sarah

**Téléphoner depuis son PC Linux avec le téléphone Android et un casque**, avec une application libre, locale et sans télémétrie.

Sarah affiche les appels entrants dans une fenêtre toujours visible (même par-dessus un jeu en plein écran), permet de décrocher,
raccrocher, composer un numéro, couper le micro du téléphone, et garde une copie de l'annuaire du téléphone pour afficher
le **nom de l'appelant**. Le son passe par le Bluetooth entre le téléphone et le PC ; les commandes passent par `adb` en débogage sans fil.

> État du projet : **version 1.0**, développée et testée sur un seul poste (voir [Limites](#limites-connues)).
> Les retours et les rapports de bogues sont les bienvenus. Historique des versions : [CHANGELOG.md](CHANGELOG.md).

## Fonctions

- Icône dans la zone de notification à 3 états (rouge / jaune / vert) qui dit ce qui manque à la liaison.
- Fenêtre de sonnerie en bas à droite : nom (si connu) et numéro, boutons **Décrocher** / **Raccrocher**.
- Page **Appel** : pavé numérique, copier / coller, **M** pour couper le micro du téléphone (remis tout seul à la fin de l'appel).
- Page **Annuaire** : recherche, ajout / modification, **profils** (3 par défaut), import et export (téléphone ou fichier `.vcf`),
  « Actualiser » (ajoute ce qui manque des deux côtés sans rien supprimer), « Supprimer tous les doublons ».
- Mode **interface condensée** (une seule page appel + annuaire).
- Gestion des profils par copie de travail (Enregistrer / Annuler, annuler / refaire, renommage direct, glisser-déposer, raccourcis clavier), lettres de navigation (à gauche ou près de l'ascenseur) et gestionnaire de doublons par numéros dans l'annuaire.
- Fenêtre « Modifier le contact » : flèches ← → pour passer d'un contact à l'autre.
- Import : le numéro par défaut est le premier mobile, sinon le premier numéro.
- **Liens d'appel** (`tel:`) : Sarah peut devenir l'application d'appel par défaut (bouton dans les Paramètres).
- Commandes : `python3 -m appli --appeler NUMERO`, `--ajouter NUMERO`. Disposition du pavé (ordinateur / téléphone) réglable.
- Reconnexion Bluetooth et adb automatiques, démarrage avec la session (optionnel), instance unique.
- Aucune connexion Internet : tout reste sur le réseau local.

## Prérequis

Il faut préparer le PC (Python, PyQt6, adb, BlueZ, Avahi), le téléphone (options pour les développeurs, **débogage sans fil**,
appairage Bluetooth) et le réseau (IP fixe pour le téléphone). Le guide pas à pas est dans **[docs/prerequis.md](docs/prerequis.md)**.

## Installation

```bash
# Paquets système (Debian / Parrot OS / Ubuntu)
sudo apt install python3 python3-pyqt6 adb bluez avahi-daemon avahi-utils libx11-6 xdg-utils pipewire-audio
# Active Avahi au démarrage
sudo systemctl enable --now avahi-daemon
# Récupère le projet
git clone https://github.com/SCR-Linux/sarah.git
cd sarah
# Lance Sarah en affichant la fenêtre
python3 -m appli --afficher
```

Ensuite : page **Paramètres** → saisir l'IP du téléphone → **Vérifier** → **Enregistrer** (détails dans [docs/prerequis.md](docs/prerequis.md#4-premier-lancement)).

## Options de la ligne de commande

| Option | Effet |
|---|---|
| `--afficher` | Ouvre la fenêtre au lancement |
| `--arriere-plan` | Démarre seulement avec l'icône |
| `--demo` | Mode démonstration : aucun échange avec le téléphone, raccourcis `Ctrl+Maj+0/1/2` pour simuler aucun appel / sonnerie / appel |
| `--sonnerie=N` | Simule une sonnerie (implique le mode démonstration) |

## Fichiers créés

| Fichier | Contenu |
|---|---|
| `~/.config/sarah/config.json` | Réglages (cases, IP, téléphone Bluetooth) |
| `~/.config/sarah/annuaire.json` | Annuaire de Sarah (profils et contacts), droits 0600 |
| `~/.config/sarah/annuaire.json.illisible` | Seulement si l'annuaire était abîmé : il est mis de côté (jamais écrasé) et Sarah repart d'un annuaire vide |
| `~/.config/sarah/sauvegarde-telephone-*.vcf` | Sauvegardes automatiques des contacts du téléphone avant toute écriture (les 3 dernières) |
| `~/.config/autostart/sarah.desktop` | Démarrage automatique de la session |

## Sécurité et vie privée

- Aucune télémétrie, aucune connexion hors du réseau local.
- Les commandes sont lancées **sans shell**, leurs arguments sont validés, et tout ce qui passe par `adb shell` est protégé (`shlex.quote`).
- Le numéro et le nom de l'appelant sont traités comme des **données non fiables** (affichés en texte brut).
- Le débogage sans fil donne un contrôle complet du téléphone au PC autorisé : à utiliser sur un réseau de confiance.
- Les contacts sont stockés **en clair** dans `~/.config/sarah/` : ne publie pas ce dossier.

## Limites connues

- Testé seulement sur Parrot OS (Debian 13), KDE / X11, Android 15, casque Arctis Nova Elite. Wayland non testé.
- **L'écriture de contacts dans le téléphone (export, actualiser) n'a pas été validée sur un vrai téléphone** : elle repose sur
  `adb shell content insert/delete`, que certains Android refusent. Une sauvegarde VCF est faite avant chaque écriture ; essaie d'abord avec un contact fictif.
- Pas de son produit par Sarah (ni tonalités, ni DTMF) ; pas d'historique d'appels.

## Raccourcis clavier (Gérer les profils)

| Touches | Action |
|---|---|
| `Ctrl+S` / `Ctrl+W` | Enregistrer / fermer |
| `Ctrl+N` / `Ctrl+R` / `F2` | Créer / renommer |
| `Ctrl+C` / `Ctrl+D` | Copier / dupliquer le profil |
| `Suppr` / `Maj+Suppr` | Supprimer / vider le profil |
| `Maj+↑` / `Maj+↓` | Monter / descendre le profil |
| `Ctrl+Z` / `Ctrl+Y` | Annuler / refaire |

## Tests

```bash
# Tests de la logique (aucun téléphone ni réseau nécessaires)
python3 -m unittest discover -s tests
```

## Structure

```
appli/      code de l'application (Python + PyQt6)
icons/      icônes de la zone de notification (jeux dark / light)
outils/     générateur des icônes (python3 outils/generer_icones.py)
tests/      tests automatiques de la logique
docs/       documentation (prérequis)
```
L'historique détaillé des étapes de développement est dans [LISEZMOI.txt](LISEZMOI.txt).

## Licence

Sarah est publiée sous licence **GNU GPL v3 ou ultérieure** (voir [LICENSE](LICENSE)), compatible avec la licence de PyQt6.
Éléments tiers : voir [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
