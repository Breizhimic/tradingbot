# Robot de trading — synthèse du projet

Document de référence : décisions prises, raisonnements, calculs, et état actuel.
Complète le `README.md`, qui reste le guide pratique d'installation et d'usage.

---

# 1. Objectif

Un robot qui lit les actualités financières en continu, note le sentiment de
chaque dépêche sur cinq niveaux, et passe des ordres automatiquement chez
Interactive Brokers selon des règles définies.

**Périmètre initial** : SBF 120, 500 €, réaction quasi instantanée.
**Périmètre actuel** : 339 valeurs de la zone euro, 40 000 €, latence de 5 à 20 minutes.

L'écart entre les deux n'est pas un glissement : chaque changement découle d'une
contrainte mesurée en conditions réelles. Ils sont documentés en section 3.

---

# 2. Architecture

```
61 sources RSS (17 fils + 43 requêtes ciblées)
       ↓ relecture toutes les 60 s, rotation complète en 7 min
Rattachement à une valeur (matching.py)
   → dépêche macro                    → ignorée
   → société citée hors sujet boursier → ignorée
   → aucune valeur reconnue            → ignorée
       ↓
Contrôle de fraîcheur (> 2 h → ignorée)
       ↓
Déduplication (empreinte titre + ticker, Redis, TTL 30 min)
       ↓
File d'attente Redis
       ↓
Détection de langue → modèle de sentiment correspondant
   français → CamemBERT financier
   anglais  → FinBERT
       ↓ ~50 ms, 5 niveaux
Confiance < 65 % → ignorée
Sentiment neutre → ignorée
       ↓
Moteur de décision
   • confirmation : 2 dépêches concordantes en 5 min → position pleine
   • signal unique : 1 dépêche, niveau extrême, confiance ≥ 90 % → demi-position
   • dépêche descriptive → réduction supplémentaire
       ↓
Garde-fous : horaires, plafond de positions, limite sectorielle,
             coupe-circuit journalier, quota d'ordres, seuil de rentabilité
       ↓
Ordre au marché IBKR
       ↓
Surveillance toutes les 5 s : +3 % / −3 % / inversion du sentiment
       ↓
17h25 → clôture de toutes les positions
```

**Fichiers structurants**

| Fichier | Rôle |
|---|---|
| `config.py` | Tous les réglages, avec le raisonnement en commentaire |
| `univers_global.py` | Univers effectif, place de cotation par valeur |
| `sbf120.py` / `europe.py` | Les deux moitiés de l'univers |
| `alias_auto.py` | Génération des alias avec garde-fous |
| `matching.py` | Rattachement dépêche → valeur, filtres financiers |
| `secteurs.py` | Classification sectorielle (limite de concentration) |
| `sources.py` | Les 61 sources et requêtes ciblées |
| `news_rss.py` | Collecte, déduplication, file d'attente |
| `sentiment.py` | Détection de langue, deux modèles, notation |
| `decision.py` | Règles de trading et garde-fous |
| `broker.py` | IBKR, ordres, positions, persistance d'état |
| `dashboard.py` | Interface web temps réel |

---

# 3. Décisions et retournements

Six changements majeurs, tous déclenchés par une mesure et non par une intuition.

## 3.1 Finnhub abandonné au profit de flux RSS

**Constat.** Le plan gratuit Finnhub renvoie une erreur 403 sur **toutes** les
valeurs Euronext. Vérifié sur 8 grandes capitalisations françaises :
0 cotation, 0 actualité.

**Cause.** Sa couverture gratuite se limite aux actions américaines. Je l'avais
recommandé sans vérifier ce point — l'erreur était de ma part.

**Conséquence.** Bascule sur des flux RSS publics. Perte de la réactivité en
secondes promise par le WebSocket : voir section 5.

## 3.2 FinBERT n'était pas le bon modèle

**Constat.** FinBERT est entraîné exclusivement sur de l'anglais. Appliqué à des
dépêches françaises, il produit des scores sans rapport avec le contenu.

**Gravité.** Ce défaut était invisible : le bot aurait passé des ordres sur des
scores aléatoires sans qu'aucun log ne le signale.

**Correction.** Deux modèles, sélectionnés par détection de langue.
Coût : ~880 Mo de RAM au lieu de 440.

## 3.3 Extension à la zone euro

**Demande.** Plus d'entreprises = plus de nouvelles = plus d'opportunités.

**Périmètre retenu.** Zone euro uniquement (339 valeurs, 10 places, tout en EUR).
Le STOXX Europe 600 inclut le Royaume-Uni, la Suisse et la Scandinavie : les
frais de conversion et le risque de change ne se justifient pas.

**Risque traité.** 219 valeurs ne pouvaient pas avoir d'alias vérifiés à la main.
Génération automatique avec quatre garde-fous (section 4.2).

## 3.4 Le filtre du bruit non financier

**Constat.** Les requêtes ciblées par société ont dégradé la précision de façon
spectaculaire. Le bot allait acheter TF1 sur :

```
"Dr House - S08 E15 - Pour l'honneur"
"Koh-Lanta va avoir le droit à sa quotidienne"
"Groupama-FDJ dévoile sa liste de coureurs"   ← l'équipe cycliste, pas la FDJ
```

13 dépêches sur TF1, toutes des grilles de programmes.

**Correction.** Trois barrières : contexte financier exigé dans la requête,
liste noire des noms ambigus, filtre de vocabulaire bilingue.
Résultat mesuré : 37/37 sur les cas de test, zéro faux positif.

## 3.5 Dépêches causales et descriptives

**Constat.** Sur les trois dépêches qui déclenchaient un ordre dans un échantillon
réel, les trois décrivaient un mouvement **déjà survenu** :

```
"Nokia shares slide 3.6% in premarket"
"UniCredit stock edges lower as..."
"Adyen stock lifts on a higher outlook"
```

**Implication.** Avec un stop loss à −3 %, une dépêche annonçant déjà −3,6 %
signifie que le seuil serait franchi dès l'entrée en position. Ce n'est pas
du trading sur information, c'est de la poursuite de mouvement.

**Correction.** Distinction causale / descriptive, exposition réduite sur les
secondes. Option `"ignorer"` disponible si les données le justifient.

## 3.6 Les frais de courtage rendaient la stratégie inopérante à 500 €

**Constat.** IBKR facture 1,25 € minimum par ordre sur Euronext, soit 2,50 €
l'aller-retour quelle que soit la taille.

```
Position 25 €  →  gain à +3 % = 0,75 €  →  frais 2,50 €  →  NET −1,75 €
```

Chaque trade **gagnant** faisait perdre 1,75 €. Le take profit s'affichait en
vert et le compte baissait.

**Correction.** Seuil minimum calculé à partir des frais réels, avertissement
au démarrage, diagnostic dédié. Puis passage à 40 000 €, où les frais retombent
à 4,6 % du gain visé.

---

# 4. Calculs et mesures

## 4.1 Rentabilité après frais

Aller-retour = 2 × max(1,25 € ; 0,05 % × montant). Objectif +3 %.

| Position | Gain brut | Frais A/R | Net | Frais / gain |
|---|---|---|---|---|
| 25 € | 0,75 € | 2,50 € | **−1,75 €** | 333 % |
| 83 € | 2,49 € | 2,50 € | −0,01 € | 100 % ← point mort |
| 167 € | 5,00 € | 2,50 € | +2,50 € | 50 % |
| 1 800 € | 54,00 € | 2,50 € | **+51,50 €** | 4,6 % ← config actuelle |

**Point mort : 83 €.** En dessous, un trade gagnant est perdant.

## 4.2 Génération des alias — taux de rejet

222 valeurs européennes sans alias vérifié à la main.

| Étape | Résultat |
|---|---|
| Alias explicites (curatés) | 97 |
| Dérivés du nom officiel | 106 |
| Écartés — trop courts | 16 |
| Écartés — ambigus | 9 |
| Collisions retirées | 0 |
| **Exploitables** | **203** |

**13 valeurs n'ont aucun alias et ne seront jamais tradées** : Puma, Hera,
Leonardo, Continental, Rational, Orion, Elisa, Barco… Ce sont exactement les
noms qui désignent aussi des mots courants. Arbitrage assumé : un signal
manqué ne coûte rien, une valeur confondue coûte de l'argent.

## 4.3 Rendement du pipeline d'actualités

Mesure réelle sur un passage complet des 61 sources :

| Étape | Dépêches |
|---|---|
| Collectées | 4 236 |
| Écartées — plus de 2 h | 2 936 (69 %) |
| Écartées — aucune valeur reconnue | 855 |
| Écartées — société citée hors sujet | 356 |
| Écartées — macro / marché | 78 |
| **Exploitables** | **11** |

**Enseignement.** Le volume brut ne se convertit pas en signal. Passer de 27 à
61 sources a multiplié les dépêches sans multiplier les opportunités : le
facteur limitant est le rythme réel de l'information fraîche.

## 4.4 Distribution du sentiment

Sur les 11 dépêches exploitables :

| Niveau | Part |
|---|---|
| Très positif | 36 % |
| Positif | 0 % |
| Neutre | 18 % |
| Négatif | 0 % |
| Très négatif | 45 % |

Distribution très polarisée — cohérente avec des titres de presse financière,
qui sont rarement tièdes. Échantillon trop petit pour être concluant.

**Confiance du modèle** : 45 % des dépêches dépassent 90 %. Le seuil du signal
unique est donc sélectif, ce qui était la condition de sa validité.

## 4.5 Coût de la clôture quotidienne

| Lignes déployées / jour | Frais / an | Part du capital |
|---|---|---|
| 3 | 1 875 € | 4,7 % |
| 10 | 6 250 € | 15,6 % |
| 20 | 12 500 € | **31,2 %** |

Poste de coût dominant à 40 000 €. Maintenu malgré tout : le gap d'ouverture
est un risque non borné, les frais sont prévisibles. À réévaluer sur données.

## 4.6 Perte maximale théorique sur une séance

```
Coupe-circuit atteint              −800 €
+ 20 positions au stop loss      −1 080 €
                                 ─────────
                                 −1 880 €   (−4,7 %)
```

---

# 5. Ce qui n'a pas été tenu

**La réactivité en secondes.** Promise au départ sur la base d'un WebSocket
Finnhub, elle n'existe pas avec des flux RSS.

| Étape | Délai |
|---|---|
| Publication → apparition dans le flux | 1 à 10 min (côté éditeur) |
| Relecture par le bot | 0 à 60 s (fils rapides) / 0 à 7 min (ciblées) |
| Analyse du sentiment | < 1 s |
| Confirmation croisée | jusqu'à 5 min |
| **Total** | **5 à 20 min** |

Le facteur dominant est le délai de publication, sur lequel on n'a aucune prise.

**Conséquence sur la nature de la stratégie.** Ce n'est plus du trading de
réaction immédiate mais du trading sur tendance de sentiment. Les seuils de
±3 % restent cohérents avec cet horizon.

Une réactivité réelle exigerait un fournisseur payant avec streaming sur
Euronext (EODHD, Marketaux, 20 à 50 €/mois). À reconsidérer si la stratégie
fait ses preuves.

---

# 6. Configuration actuelle

## Capital et exposition

| Paramètre | Valeur |
|---|---|
| Enveloppe | 40 000 € |
| Réserve non engagée | 10 % (4 000 €) |
| Positions simultanées | 20 |
| Taille par ligne | 1 800 € *(calculée : 36 000 ÷ 20)* |
| Ordre minimum | 96 € *(point mort 83 € × 1,15)* |

## Règles de trading

| Paramètre | Valeur |
|---|---|
| Take profit | +3 % |
| Stop loss | −3 % |
| Sortie sur inversion du sentiment | activée |
| Confirmation | 2 dépêches en 5 min |
| Confiance minimale | 65 % |
| Signal unique | ≥ 90 % de confiance, niveau extrême, demi-position |
| Dépêche descriptive | exposition réduite de moitié |
| Vente à découvert | **désactivée** (exige 2 000 $ et un compte sur marge) |

## Garde-fous

| Limite | Valeur |
|---|---|
| Concentration sectorielle | 4 lignes / secteur |
| Coupe-circuit journalier | −2 % (800 €) |
| Quota d'ordres | 30 / jour |
| Clôture fin de séance | 17h25 |
| Horaires | 9h00 – 17h30, pas d'ouverture après 17h00 |

## Univers et sources

| Élément | Valeur |
|---|---|
| Valeurs | 339 (326 joignables par les actualités) |
| Pays | FR 120, DE 63, NL 36, IT 36, ES 30, BE 20, FI 17, AT 8, PT 6, IE 3 |
| Places de cotation | 10, toutes en EUR |
| Secteurs | 11 |
| Sources | 17 fils + 43 requêtes ciblées = 60 |
| Charge réseau | ~568 requêtes/heure |
| Rotation complète | 7 minutes |

## Économie d'un trade

```
Position 1 800 €  →  +54,00 € brut  −2,50 € frais  =  +51,50 € net
Les frais représentent 4,6 % du gain visé.
```

---

# 7. Points ouverts

**Calibrage sur données réelles.** Les seuils de ±3 %, la fenêtre de
confirmation de 5 min et le seuil de confiance de 90 % ont été posés par
raisonnement, pas mesurés. `logs/trades.csv` permettra de les ajuster.

**Clôture quotidienne.** Arbitrage frais / risque de gap à trancher après
observation (section 4.5).

**Dépêches descriptives.** Actuellement en exposition réduite. Si elles
perdent systématiquement, passer `TRAITEMENT_DESCRIPTIF` à `"ignorer"`.

**Vente à découvert.** Désactivée faute de compte sur marge. Le paper trading
permet de simuler ce qu'elle apporterait.

**Composition des indices.** Vérification manuelle trimestrielle nécessaire
(`python univers.py` — l'extraction automatique est peu fiable).

**Passage en réel.** Trois conditions préalables : plusieurs semaines de paper
trading concluant, plan tarifaire IBKR sur *Tiered* et non *Fixed*, et une
enveloppe réelle égale à celle testée — sans quoi l'économie observée ne se
transpose pas.

---

# 8. Outils de diagnostic

| Commande | Usage |
|---|---|
| `python check_setup.py` | Vérifie l'installation complète |
| `python diag_rss.py` | Flux, filtrage, dépêches exploitables |
| `python diag_dates.py` | Horodatages et fuseaux horaires |
| `python diag_confiance.py` | Distribution du sentiment, ordres potentiels |
| `python diag_frais.py` | Rentabilité selon la taille de position |
| `python secteurs.py` | Répartition sectorielle de l'univers |
| `python univers_global.py` | Composition de l'univers |
| `python matching.py` | Test du rattachement sur des exemples |
