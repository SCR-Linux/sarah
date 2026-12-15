# Éléments tiers

## Tracés des icônes « appeler » et « raccrocher »

Les deux combinés dessinés dans `appli/chemin_svg.py` (constantes `COMBINE_DECROCHER` et `COMBINE_RACCROCHER`)
reprennent les tracés des icônes **call** et **call_end** de *Material Icons* / *Material Symbols* (Google),
distribuées sous licence **Apache 2.0** : <https://www.apache.org/licenses/LICENSE-2.0>.
Le texte de cette licence est aussi disponible sur Debian dans `/usr/share/common-licenses/Apache-2.0`.

## Qt

Sarah utilise **PyQt6** (Riverbank Computing), distribué sous licence GPL v3 (ou licence commerciale).
C'est pourquoi Sarah est elle-même publiée sous GPL v3 (voir `LICENSE`).

## Icônes de la zone de notification

Les images de `icons/` (cercle bleu, combiné, états passif / avertissement / problème / appel) sont générées par
`outils/generer_icones.py`. Le combiné reprend le tracé **call** de Material Icons (Apache 2.0, voir ci-dessus) ; le cercle,
les ondes et les signes « ?! » sont dessinés pour le projet. Elles sont publiées sous la même licence que Sarah (GPL v3 ou ultérieure).
