"""États d'un appel, identiques à ceux que renvoie le téléphone (mCallState)."""

# Aucun appel en cours
ETAT_REPOS = 0

# Le téléphone sonne (appel entrant, pas encore décroché)
ETAT_SONNE = 1

# Un appel est en cours (décroché, ou composé depuis l'ordinateur)
ETAT_EN_APPEL = 2


# États de la liaison avec le téléphone, montrés par l'icône de la zone de notification
# Problème majeur : liaison importante absente (adb coupé, etc.)
LIAISON_PB = 0

# Problème mineur : téléphone joignable, mais pas de périphérique audio Bluetooth connecté
LIAISON_NOK = 1

# Tout est connecté, aucun appel
LIAISON_PASSIF = 2

# Appel en cours (sonnerie comprise)
LIAISON_APPEL = 3
