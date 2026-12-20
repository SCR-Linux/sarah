# Prérequis

Sarah pilote **un téléphone Android depuis un PC Linux** : le PC affiche les appels, décroche, raccroche et compose ;
le casque branché au PC sert de micro et d'écoute grâce au Bluetooth entre le téléphone et le PC.
Il faut donc préparer **le PC**, **le téléphone** et **le réseau**. Tout est gratuit et sans compte.

> Testé uniquement avec : Parrot OS Home (Debian 13 « trixie »), KDE sous X11, Python 3.13, PyQt6 6.9,
> un téléphone sous Android 15 et un casque USB SteelSeries Arctis Nova Elite. Ailleurs, des ajustements peuvent être nécessaires.

## 1. Sur le PC

| Élément | Pourquoi | Installation (Debian / Parrot OS / Ubuntu) |
|---|---|---|
| Linux avec session **X11** | La fenêtre de sonnerie passe devant un jeu en plein écran grâce à un réglage X11 (Wayland : non testé, ce détail ne marchera probablement pas) | — |
| **Python 3.10 ou plus** (testé 3.13) | Langage de Sarah | `sudo apt install python3` |
| **PyQt6** (testé 6.9) | Interface graphique | `sudo apt install python3-pyqt6` |
| **adb** | Dialogue avec le téléphone (décrocher, raccrocher, composer, lire l'état et les contacts) | `sudo apt install adb` |
| **BlueZ** (`bluetoothctl`) et **busctl** (paquet `systemd`) | Appairage et reconnexion Bluetooth automatique | `sudo apt install bluez` |
| **Avahi** (`avahi-daemon` actif + `avahi-browse`) | Retrouve automatiquement le port du débogage sans fil | `sudo apt install avahi-daemon avahi-utils` puis `sudo systemctl enable --now avahi-daemon` |
| **xdg-utils** (`xdg-mime`) | Facultatif : faire de Sarah l'application des liens d'appel `tel:` | `sudo apt install xdg-utils` |
| **libX11** | Fenêtre de sonnerie « à l'écran » | `sudo apt install libx11-6` |
| Un **adaptateur Bluetooth** | Audio des appels entre téléphone et PC | Intégré à la carte mère ou clé USB |
| Un **serveur audio** avec Bluetooth « mains libres » (HFP) : PipeWire + WirePlumber (ou PulseAudio) | Le son de l'appel doit arriver dans le casque et le micro repartir vers le téléphone | `sudo apt install pipewire-audio` (voir « Configuration audio testée » ci-dessous) |
| Un **casque / micro** | Écouter et parler | N'importe lequel ; le micro du casque doit être sélectionné par le système |

Vérification rapide :
```bash
# Chaque commande doit afficher un chemin (sinon le paquet correspondant manque)
which python3 adb bluetoothctl busctl avahi-browse
# PyQt6 doit s'importer sans erreur
python3 -c "import PyQt6.QtWidgets; print('PyQt6 OK')"
# Le service Avahi doit être actif
systemctl is-active avahi-daemon
```

### Configuration audio testée

Sarah a été développée sur cette configuration, **sans aucun réglage audio ou Bluetooth personnalisé** :

| Élément | Version testée |
|---|---|
| Système | Debian 13 « trixie » (Parrot OS Home), KDE sur X11 |
| PipeWire / WirePlumber | 1.4.2 / 0.5.8 (paquets `pipewire`, `pipewire-pulse`, `pipewire-alsa`, `wireplumber`) |
| Bluetooth audio | `libspa-0.2-bluetooth` (module Bluetooth de PipeWire) |
| BlueZ | 5.82 |
| Casque | SteelSeries Arctis Nova Elite en **USB** (écouteurs et micro) |

- Aucun fichier dans `~/.config/wireplumber`, `~/.config/pipewire`, `/etc/wireplumber` ni `/etc/pipewire` : les réglages par défaut suffisent.
- `/etc/bluetooth/main.conf` est celui d'origine (toutes les lignes commentées).
- Pas de `ofono` : le profil mains libres est géré directement par BlueZ et PipeWire.
- Le son de l'appel passe par le **casque USB** et son micro : Sarah ne dépend pas d'un casque Bluetooth.

Si vous utilisez une autre combinaison (PulseAudio seul, ancienne version de PipeWire), le principe est le même, mais Sarah n'y a pas été testée.

## 2. Sur le téléphone (Android 11 ou plus ; testé Android 15)

1. **Activer les options pour les développeurs** : *Paramètres → À propos du téléphone → Numéro de build* : appuyer **7 fois**
   (le chemin varie selon la marque : parfois *Informations sur le logiciel*). Saisir le code de verrouillage si demandé.
2. **Activer le débogage sans fil** : *Paramètres → Options pour les développeurs → Débogage sans fil*.
   Le téléphone et le PC doivent être **sur le même réseau local** (même box).
3. **Appairer le PC une seule fois** : dans *Débogage sans fil → Associer l'appareil avec un code d'association*,
   le téléphone affiche une adresse `IP:PORT` et un code à 6 chiffres. Sur le PC :
   ```bash
   # Remplace IP:PORT_ASSOCIATION et CODE par ce qu'affiche le téléphone (le port d'association change à chaque fois)
   adb pair IP:PORT_ASSOCIATION CODE
   ```
   Cocher **« Toujours autoriser sur ce réseau »** quand le téléphone demande l'autorisation.
4. **Ajouter la tuile « Débogage sans fil » aux réglages rapides** : *Options pour les développeurs → Tuiles de développement des réglages rapides*.
   Android coupe le débogage sans fil quand le téléphone redémarre ou change de Wi-Fi : la tuile permet de le rallumer en deux touches.
5. **Appairer le téléphone au PC en Bluetooth** (*Paramètres → Bluetooth*, ou `bluetoothctl` sur le PC), puis, dans les réglages
   de cet appareil appairé, vérifier que le profil **« Appels téléphoniques »** (mains libres) est autorisé.
6. **Marques particulières** : certaines surcouches (par exemple Xiaomi / MIUI) exigent une option supplémentaire
   (« Débogage USB (paramètres de sécurité) ») pour accepter les commandes de touches envoyées par adb (décrocher, raccrocher, micro).
7. **Android 15 – confidentialité du micro** : si l'interrupteur « Accès au micro » est coupé, le micro reste coupé.
   Sarah remet automatiquement le micro en marche à la fin d'un appel, mais pas un interrupteur coupé à la main.
8. **Contacts** : la lecture passe par `adb shell content query` (fonctionne sur le téléphone de développement).
   L'**écriture** de contacts par adb n'est **pas garantie** : certains téléphones la refusent. Essaie d'abord avec un contact fictif.

## 3. Sur le réseau

- **Adresse IP fixe pour le téléphone** (fortement conseillé) : dans la box, créer un *bail DHCP statique* pour le téléphone.
  Attention : Android utilise une **adresse MAC aléatoire par réseau Wi-Fi** ; réserve l'adresse correspondant à cette MAC
  (ou désactive l'adresse MAC aléatoire pour ton Wi-Fi dans les réglages du réseau).
- PC et téléphone sur le **même sous-réseau** ; pas d'« isolation des clients Wi-Fi » activée sur la box ou le point d'accès.
- mDNS (Avahi) doit pouvoir circuler sur le réseau local (c'est le cas sur la plupart des box domestiques).
- Aucun accès Internet n'est nécessaire à Sarah, qui ne se connecte à rien en dehors du réseau local.

## 4. Premier lancement

1. Lancer Sarah : `python3 -m appli --afficher`.
2. Page **Paramètres** : saisir l'**adresse IP du téléphone**, cliquer **Vérifier** puis **Enregistrer**.
3. Dans **Équipements Bluetooth**, choisir le téléphone, **Utiliser**, éventuellement **Définir par défaut**.
4. Quand l'icône de la zone de notification est **verte**, tout est prêt (jaune : liaison partielle ; rouge : rien de connecté).
   Survoler l'icône indique ce qui manque.

## 5. Dépannage rapide

| Symptôme | Piste |
|---|---|
| Icône rouge, « Pas de réponse » | Débogage sans fil éteint sur le téléphone (rallume la tuile), mauvaise IP, ou autre réseau Wi-Fi |
| « IP introuvable » | Avahi arrêté (`systemctl status avahi-daemon`) ou mDNS bloqué par la box |
| « Périphérique audio BT non connecté » | Bluetooth du téléphone coupé ; Sarah tente de reconnecter, sinon `bluetoothctl connect <adresse>` |
| Le casque n'entend rien | Dans les réglages audio du PC, choisir le profil **mains libres (HFP)** du téléphone et le micro du casque |
| Le téléphone demande une autorisation à chaque fois | Cocher « Toujours autoriser » lors de l'association |

## 6. Sécurité

- Le débogage sans fil donne **tout pouvoir sur le téléphone** à un PC autorisé. Ne l'active que sur un **réseau de confiance**,
  et retire les autorisations (*Options pour les développeurs → Révoquer les autorisations de débogage USB*, et *Débogage sans fil → Appareils associés*) si tu changes de PC.
- Les contacts copiés dans Sarah sont enregistrés **en clair** dans `~/.config/sarah/annuaire.json` (droits 0600),
  et les sauvegardes VCF dans le même dossier. Ne publie jamais ce dossier.
