"""Règles de saisie d'un numéro de téléphone (sans Qt, donc testable seule)."""

# Caractères acceptés par le téléphone dans un numéro composé
CARACTERES_AUTORISES = "0123456789+*#"

# Longueur maximale d'un numéro saisi (large marge : un vrai numéro fait moins de 20 caractères)
LONGUEUR_MAX = 32


# Nombre maximal de caractères d'un numéro saisi, sans compter le « + » (et les espaces d'affichage)
NUMERO_MAX = 15


def limiter(brut: str) -> str:
    """Coupe un numéro (sans espaces) après NUMERO_MAX caractères, le « + » n'étant pas compté."""
    garde, compte = [], 0
    for caractere in brut:
        if caractere != "+":
            if compte >= NUMERO_MAX:
                continue
            compte += 1
        garde.append(caractere)
    return "".join(garde)


def filtrer(texte: str) -> str:
    """Retire tout caractère non autorisé, puis tronque à la longueur maximale."""
    # Ne garde que les caractères autorisés, dans leur ordre d'origine
    propre = "".join(c for c in texte if c in CARACTERES_AUTORISES)
    # Tronque le résultat à la longueur maximale
    return propre[:LONGUEUR_MAX]


def _par_deux(chiffres: str) -> str:
    """Groupe des chiffres deux par deux : « 1234567 » devient « 12 34 56 7 »."""
    return " ".join(chiffres[i:i + 2] for i in range(0, len(chiffres), 2))


def formater(brut: str) -> str:
    """Espace un numéro pour l'affichage (le numéro réel, lui, n'a jamais d'espace).

    - « 0123456789 » devient « 01 23 45 67 89 » (au moins 4 chiffres : « 112 » reste tel quel) ;
    - « +XX… » (indicatif à deux chiffres) : « +33123456789 » devient « +33 1 23 45 67 89 » ;
    - tout le reste (indicatif à 1 ou 3 chiffres, * ou #) est laissé tel quel.
    """
    # Ne travaille que sur les caractères autorisés, sans espace
    brut = filtrer(brut)
    # Numéro avec indicatif « +XX » : indicatif, puis un chiffre, puis des paires
    if len(brut) >= 3 and brut[0] == "+" and brut[1:].isdigit():
        indicatif, reste = brut[:3], brut[3:]
        return f"{indicatif} {reste[:1]}" + (" " + _par_deux(reste[1:]) if len(reste) > 1 else "") if reste else indicatif
    # Numéro fait uniquement de chiffres : paires, sauf les très courts (112, 15, 17...)
    if brut.isdigit() and len(brut) >= 4:
        return _par_deux(brut)
    return brut
