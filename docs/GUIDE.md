# Robot de trading SBF 120

Bot d'analyse de sentiment et de trading automatique sur les 120 valeurs du SBF 120.
Il écoute les actualités en temps réel, les note sur cinq niveaux de sentiment,
et passe des ordres chez Interactive Brokers quand un signal est confirmé par
plusieurs sources.

**Emplacement du projet :** le dossier du dépôt cloné (`tradingbot`)

---

# TES ACTIONS — checklist

Coche au fur et à mesure. Compte environ **1 heure** de manipulation,
plus 2 à 5 jours d'attente pour la validation du compte IBKR.

> À tout moment, `python check_setup.py` te dit où tu en es et ce qu'il
> reste à faire.

## 1. Ouvrir le compte Interactive Brokers

**Commence par ça** : la vérification d'identité prend plusieurs jours,
autant lancer la procédure tout de suite et installer le reste pendant l'attente.

1. Aller sur **https://www.interactivebrokers.co.uk/fr/home.php**
2. Cliquer sur *Ouvrir un compte* → type **Individual** (compte-titres ordinaire)
3. Préparer : pièce d'identité, justificatif de domicile, IBAN
4. Répondre au questionnaire d'expérience — il faut déclarer une expérience
   suffisante pour obtenir l'autorisation de **vente à découvert** (le bot en a besoin)
5. Attendre la validation (2 à 5 jours ouvrés), tu reçois un email

**Une fois le compte validé :**

6. Se connecter au Client Portal
7. Aller dans *Settings → Account Settings → Paper Trading Account*
8. Cliquer sur **Create Paper Trading Account**
9. Noter le **nom d'utilisateur paper** (différent du compte réel) et définir son mot de passe

> Le compte paper est crédité de 1 000 000 $ fictifs. C'est avec celui-là qu'on commence.

---

## 2. Sources d'actualités — rien à faire

Le bot lit **61 sources publiques**, sans aucun compte ni clé :

- **12 fils français** — ABC Bourse, TradingSat, Le Monde, Le Figaro,
  France Info, Libération, L'Opinion, France 24, communiqués AMF
- **6 fils anglophones** — Investing.com, Yahoo Finance, MarketWatch, CNBC,
  Euronews Business
- **43 requêtes ciblées** couvrant nominativement les 339 valeurs de l'univers

Les fils généralistes parlent surtout d'indices et de macro-économie : sur un
échantillon réel, 18 dépêches sur 33 ne nommaient aucune société. Les requêtes
ciblées interrogent explicitement chaque valeur, ce qui change l'ordre de
grandeur du nombre de signaux exploitables.

> **Pourquoi pas Finnhub ?** Son offre gratuite ne couvre que les valeurs
> américaines : toutes les valeurs Euronext renvoient une erreur 403. Vérifié
> en conditions réelles avec `diag_news.py`. Les flux RSS français couvrent
> bien mieux le SBF 120, et gratuitement.

Tu peux vérifier les flux à tout moment :

```
python diag_rss.py
```

---

## 3. Installer Python

1. Aller sur **https://www.python.org/downloads/**
2. Télécharger la dernière version **3.11 ou 3.12**
   (éviter la toute dernière 3.13+, certaines librairies ne suivent pas encore)
3. Lancer l'installateur
4. **IMPORTANT** : cocher la case **"Add Python to PATH"** en bas du premier écran
5. Cliquer sur *Install Now*

**Vérifier** — ouvrir un terminal (touche Windows, taper `cmd`, Entrée) :

```
python --version
```

Doit afficher `Python 3.11.x` ou `3.12.x`.

---

## 4. Installer Redis

Redis sert de file d'attente pour absorber les pics de news, et de mémoire
pour la déduplication.

**Option recommandée — Memurai** (portage Redis natif pour Windows) :

1. Aller sur **https://www.memurai.com/get-memurai**
2. Télécharger la **Developer Edition** (gratuite, sans limite de durée)
3. Installer avec les options par défaut
4. Memurai démarre automatiquement comme service Windows — rien d'autre à faire

**Option alternative si tu as déjà Docker :**

```
docker run -d --name redis -p 6379:6379 --restart unless-stopped redis:7-alpine
```

**Vérifier** dans un terminal :

```
memurai-cli ping
```

Doit répondre `PONG`. (Avec Docker : `docker exec redis redis-cli ping`)

> Si `memurai-cli` n'est pas reconnu, ce n'est pas grave : le script
> `check_setup.py` (étape 7) teste Redis de façon plus complète, sans
> dépendre de cet outil en ligne de commande.

---

## 5. Installer les dépendances Python

Ouvrir un terminal **dans le dossier du projet**. Le plus simple : ouvrir
le dossier `tradingbot` dans l'explorateur, taper `cmd` dans la barre d'adresse, Entrée.

Puis coller ces trois lignes une par une :

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

L'installation prend 5 à 10 minutes (PyTorch pèse lourd).

> Une fois l'environnement activé, ton terminal affiche `(venv)` au début de la ligne.
> Il faudra refaire `venv\Scripts\activate` à chaque nouvelle ouverture de terminal.

---

## 6. Installer et configurer IB Gateway

IB Gateway est le pont entre le bot et ton compte IBKR. Il doit tourner
en arrière-plan pendant que le bot fonctionne.

1. Télécharger **IB Gateway** (pas TWS — Gateway est plus léger) :
   **https://www.interactivebrokers.com/en/trading/ibgateway-stable.php**
2. Installer, puis lancer
3. Choisir le mode **Paper Trading**
4. Se connecter avec les identifiants **paper** créés à l'étape 1

**Configurer l'API** — une fois connecté :

5. Menu *Configure → Settings → API → Settings*
6. Cocher **Enable ActiveX and Socket Clients**
7. **Décocher** **Read-Only API** (sinon le bot ne pourra pas passer d'ordres)
8. Vérifier que **Socket port** vaut **7497**
9. Dans *Trusted IPs*, ajouter `127.0.0.1`
10. Cliquer *OK*, puis *Apply*

> Laisse IB Gateway ouvert. Il se déconnecte automatiquement une fois par jour
> pour maintenance — c'est normal, il suffit de se reconnecter.

---

## 7. Vérifier l'installation

Avant de lancer le bot, contrôle que chaque brique répond :

```
python check_setup.py
```

Le script teste Python, les dépendances, Redis, la clé Finnhub, IB Gateway,
l'univers SBF 120 et la configuration. Chaque échec est accompagné de la
marche à suivre pour le corriger.

Tu peux le relancer autant de fois que nécessaire — il ne modifie rien.

> Il est normal que la ligne **IB Gateway** échoue tant que ton compte paper
> n'existe pas. Tout le reste peut déjà être au vert.

---

## 8. Premier lancement

Dans le terminal, toujours dans le dossier du projet avec `(venv)` activé :

```
python main.py
```

**Au premier lancement seulement**, le bot télécharge le modèle FinBERT
(environ 440 Mo). Compte 2 à 5 minutes. Les fois suivantes, c'est instantané.

Puis ouvrir dans le navigateur : **http://localhost:8080**

Pour arrêter : **Ctrl+C** dans le terminal.

---

## 9. Observer pendant plusieurs semaines

Le bot démarre en **paper trading** — argent fictif, aucun risque.

Ce qu'il faut surveiller :

- Le bot passe-t-il des ordres, ou refuse-t-il systématiquement ?
  (le dashboard affiche la raison de chaque refus)
- Les seuils de +3% / -3% sont-ils atteints, ou les positions stagnent-elles ?
- Le taux de réussite affiché en haut du dashboard
- Le fichier `logs\trades.csv` : ouvre-le dans Excel pour analyser à froid

**Ne passe en argent réel qu'après au moins 3 à 4 semaines de résultats convaincants.**

---

# Le dashboard

Le tableau de bord se met à jour en direct, sans rafraîchissement :

| Zone | Ce qu'elle montre |
|---|---|
| **Bandeau haut** | Capital, P&L réalisé et latent, positions ouvertes, taux de réussite |
| **Flux d'actualités** | Chaque news reçue, son niveau de sentiment, la source, le temps d'analyse |
| **Décisions et ordres** | Confirmations en cours, ordres déclenchés, refus et leurs raisons |
| **Positions ouvertes** | P&L en direct, jauge de progression vers le seuil de 3% |
| **Historique des trades** | Tous les trades soldés avec leur résultat |

---

# Réglages

Tout se règle dans `config.py`, avec un éditeur de texte.

| Paramètre | Défaut | Rôle |
|---|---|---|
| `PAPER_TRADING` | `True` | **Laisser à True** tant que le bot n'a pas fait ses preuves |
| `DRY_RUN` | `False` | Passer à `True` pour analyser sans passer aucun ordre |
| `CAPITAL_PLAFOND` | `40000` | Enveloppe que le bot s'autorise à engager |
| `POSITION_SIZE_PCT` | *calculé* | Déduit de la réserve et du nombre de lignes |
| `BASE_TAILLE_POSITION` | `"total"` | Calcul sur l'enveloppe totale (lignes égales) |
| `MAX_POSITIONS` | `20` | Plafond de positions simultanées |
| `MAX_POSITIONS_PAR_SECTEUR` | `4` | Limite de concentration sectorielle |
| `RESERVE_LIQUIDITES` | `0.10` | Part jamais engagée |
| `PERTE_MAX_JOURNALIERE` | `0.02` | Coupe-circuit journalier |
| `MAX_ORDRES_PAR_JOUR` | `30` | Quota d'ordres, borne les frais |
| `REDUCTION_SOUS_SEUIL` | `"plancher"` | Une réduction ne descend pas sous le minimum |
| `TAKE_PROFIT_PCT` | `0.03` | Seuil de prise de bénéfice |
| `STOP_LOSS_PCT` | `-0.03` | Seuil de coupure des pertes |
| `CONFIRMATION_REQUISE` | `2` | Dépêches concordantes requises avant d'agir |
| `CONFIRMATION_WINDOW` | `300` | Fenêtre de confirmation, en secondes |
| `CONFIRMATION_SOURCES_DISTINCTES` | `False` | Exiger des médias différents (plus strict) |
| `SIGNAL_UNIQUE_AUTORISE` | `True` | Ordre possible sur une seule dépêche très nette |
| `SIGNAL_UNIQUE_CONFIANCE_MIN` | `0.90` | Confiance exigée pour se passer de confirmation |
| `SIGNAL_UNIQUE_TAILLE` | `0.5` | Position réduite de moitié dans ce cas |
| `TRAITEMENT_DESCRIPTIF` | `"reduire"` | Dépêches décrivant un mouvement déjà fait |
| `TAILLE_DESCRIPTIF` | `0.5` | Réduction appliquée à ces dépêches |

## Garde-fous de risque

Ces limites n'avaient pas d'objet avec 500 € — le capital lui-même bornait
l'exposition. À 40 000 €, elles constituent le principal rempart contre une
série de décisions corrélées.

| Limite | Valeur | Ce qu'elle empêche |
|---|---|---|
| **Concentration sectorielle** | 4 lignes / secteur | 20 positions bancaires le jour où la BCE parle |
| **Réserve de liquidités** | 10 % (4 000 €) | Être investi à 100 % en permanence |
| **Coupe-circuit journalier** | −2 % (800 €) | Enchaîner les séries perdantes |
| **Quota d'ordres** | 30 / jour | Une boucle imprévue qui multiplie les frais |
| **Clôture fin de séance** | 17h25 | Le gap d'ouverture, non borné par le stop loss |

Perte maximale théorique sur une séance : **−1 880 € (−4,7 %)**, en cumulant le
coupe-circuit atteint et 20 positions encore ouvertes touchant leur stop loss.

### Le coût caché de la clôture quotidienne

`CLOSE_ALL_AT_EOD = True` supprime le risque de gap nocturne — une mauvaise
nouvelle peut faire ouvrir un titre à −10 %, bien au-delà du stop loss qui ne
peut pas s'appliquer marché fermé.

Mais chaque ligne soldée le soir doit être rouverte le lendemain :

| Lignes déployées / jour | Frais / an | Part du capital |
|---|---|---|
| 3 | 1 875 € | 4,7 % |
| 10 | 6 250 € | 15,6 % |
| 20 | 12 500 € | **31,2 %** |

C'est le poste de coût dominant à cette échelle. Après quelques semaines,
`logs/trades.csv` indiquera combien de lignes sont soldées par la clôture
plutôt que par un seuil de prix — de quoi trancher en connaissance de cause.

---

## Frais de courtage — à lire avant de passer en réel

Les commissions IBKR sur Euronext et Xetra sont de **0,05 % avec un minimum de
1,25 € par ordre** (plan Tiered). Un aller-retour coûte donc au moins **2,50 €**.

Conséquence directe sur de petites positions :

| Position | Gain à +3% | Frais A/R | Net |
|---|---|---|---|
| 25 € | 0,75 € | 2,50 € | **−1,75 €** |
| 50 € | 1,50 € | 2,50 € | **−1,00 €** |
| 83 € | 2,49 € | 2,50 € | 0,00 € (point mort) |
| 125 € | 3,75 € | 2,50 € | +1,25 € |
| 250 € | 7,50 € | 2,50 € | +5,00 € |

**En dessous de 83 €, un trade gagnant fait perdre de l'argent.** Le bot refuse
donc les ordres sous 125 € (point mort + marge), et l'affiche au démarrage.

```
python diag_frais.py
```

Ce diagnostic compare les combinaisons capital / nombre de positions / objectif
de gain, et indique lesquelles sont viables.

> **Vérifie ton plan tarifaire IBKR.** Le plan **Fixed** (3 € minimum) est actif
> par défaut à l'ouverture du compte. Le plan **Tiered** (1,25 € minimum) divise
> les frais par 2,4 sur les petits ordres. Le changement se fait depuis le
> Client Portal.

## Dépêches causales et descriptives

Distinction importante, mise en évidence par les données réelles. Deux familles
de dépêches financières coexistent :

**Causales** — une information nouvelle : *« Adyen relève ses perspectives »*,
*« Sanofi obtient l'approbation de la FDA »*, *« avertissement sur résultats »*.
Le cours n'a pas encore réagi.

**Descriptives** — le compte rendu d'un mouvement déjà survenu :
*« Nokia shares slide 3.6% »*, *« l'action recule après… »*. Au moment où la
dépêche paraît, le mouvement est fait.

Sur des seuils de ±3%, une dépêche annonçant déjà −3,6% signifie que le stop
loss serait franchi dès l'entrée. Le bot réduit donc son exposition sur ces
dépêches plutôt que de les traiter comme une information nouvelle.

Avec l'enveloppe actuelle (40 000 € en 20 lignes) :

| Signal | Position | Net par trade gagnant | Part des frais |
|---|---|---|---|
| 2 dépêches, information nouvelle | 2 000 € | +57,50 € | 4 % |
| 2 dépêches, mouvement déjà fait | 1 000 € | +27,50 € | 8 % |
| 1 dépêche très nette, information nouvelle | 1 000 € | +27,50 € | 8 % |
| 1 dépêche très nette, mouvement déjà fait | 500 € | +12,50 € | 17 % |

À cette taille, le dosage fin retrouve tout son sens : les quatre cas se
distinguent réellement, et les frais ne représentent plus que 4 à 17 % du gain
visé — contre 50 à 67 % avec des positions de 167 €.
| `MIN_CONFIDENCE` | `0.65` | Confiance minimale du modèle pour retenir un signal |
| `RSS_INTERVALLE` | `60` | Durée d'un cycle de collecte, en secondes |
| `AGE_MAX_NEWS` | `7200` | Au-delà, une dépêche est considérée périmée |
| `SOURCES_CIBLEES` | `True` | Requêtes nominatives sur les 120 valeurs |
| `LOTS_CIBLES_PAR_CYCLE` | `3` | Lots interrogés par cycle (couverture en 5 min) |
| `AMORCAGE_AGE_TRAITE` | `600` | Fraîcheur tolérée au démarrage, en secondes |

## Ajouter ou retirer une source

Les sources sont dans `sources.py`. Chaque fil généraliste a une **période**
de relecture : 60 s pour les fils qui publient souvent, 900 s pour un quotidien
qui publie trois fois par jour. Cela évite de solliciter inutilement les serveurs.

Pour augmenter le nombre de signaux, le levier le plus efficace est
`LOTS_CIBLES_PAR_CYCLE` : à 5 au lieu de 3, les 120 valeurs sont couvertes
en 3 minutes au lieu de 5.

## Passer en argent réel

Trois choses à faire, dans cet ordre :

1. Dans `config.py`, changer `PAPER_TRADING = True` en `PAPER_TRADING = False`
   (le port bascule automatiquement de 7497 à 7496)
2. Dans IB Gateway, se déconnecter et se reconnecter avec les identifiants
   du **compte réel**, en vérifiant que le Socket port est bien **7496**
3. Relancer `python main.py`

> À ce stade, chaque ordre engage de l'argent réel. Vérifie deux fois
> le bandeau du dashboard : il affiche **COMPTE REEL** en rouge.

---

# Arrêt et redémarrage

## Le bot retrouve ses positions

Tu peux arrêter le bot, redémarrer VS Code ou le PC : au relancement, il
reprend la surveillance des positions en cours. Deux sources sont croisées
au démarrage :

- **IBKR** fait foi sur ce qui est réellement détenu (quantités, prix de revient)
- **`logs\etat.json`** conserve ce qu'IBKR ignore : à quelle heure *le bot* a
  ouvert chaque position, sur quel signal, et l'historique des trades

Trois cas sont traités automatiquement :

| Situation | Comportement |
|---|---|
| Position chez IBKR, connue du fichier local | Reprise avec son historique complet |
| Position chez IBKR, inconnue du fichier | **Adoptée** — le bot la surveille quand même |
| Position dans le fichier, absente chez IBKR | Abandonnée (soldée pendant l'arrêt) |

Le deuxième cas mérite attention : si tu achètes une action du SBF 120 à la
main dans TWS, **le bot l'adoptera au prochain démarrage** et lui appliquera
ses règles de sortie (+3% / -3%). C'est voulu — une position non surveillée
serait plus dangereuse qu'une position gérée. Mais garde-le en tête si tu
comptes gérer certaines lignes manuellement.

Le fichier d'état est réécrit après chaque ouverture et chaque clôture,
de façon atomique : une coupure de courant ne peut pas le corrompre.

## Memurai redémarre-t-il tout seul ?

Oui, si son service est en démarrage **Automatique** — c'est le réglage par
défaut à l'installation.

Pour vérifier : touche Windows → `services.msc` → chercher **Memurai** →
la colonne *Type de démarrage* doit indiquer **Automatique**. Sinon,
clic droit → *Propriétés* → changer, puis *Appliquer*.

> Rappel sur la Developer Edition : elle exige un redémarrage tous les
> 10 jours. Si le bot se met à échouer sans raison au bout d'une dizaine
> de jours, redémarre le service Memurai.

---

# Fonctionnement sans surveillance

Trois pièces à mettre en place : le login IB Gateway, le lancement
automatique, et les notifications.

## Ne plus se reconnecter à Gateway chaque jour

IBKR ne permet pas de supprimer complètement l'authentification, mais on
passe d'une fois par jour à une fois par semaine.

Dans IB Gateway : **Configure → Settings → Lock and Exit**, puis choisir
**Auto restart** au lieu de *Auto logoff*. Gateway redémarre alors tout
seul à l'heure indiquée en conservant la session : plus de mot de passe à
saisir. IBKR force malgré tout une ré-authentification complète une fois
par semaine, en général le dimanche.

Pour supprimer aussi ce dernier login, l'outil de référence est **IBC**
(*IBController*) : il pilote Gateway, saisit les identifiants et ferme les
boîtes de dialogue. À installer soi-même — il conserve le mot de passe
IBKR dans un fichier de configuration en clair, ce qui n'est acceptable
que sur une machine dont on maîtrise l'accès, et de préférence avec les
identifiants du compte *paper*.

Si la double authentification est active sur le compte, la
ré-authentification hebdomadaire demande une validation sur le téléphone.

## Lancer le bot automatiquement à 8h30

Le script `lancer_bot.bat` vérifie les prérequis (venv, Redis, Gateway)
avant de démarrer, et journalise tout dans `logs/lancement.log` — sans
quoi un échec au démarrage resterait invisible, le planificateur
n'affichant rien.

Créer la tâche, dans un terminal **administrateur** :

```bat
schtasks /create /tn "Robot de trading" /tr "C:\chemin\vers\tradingbot\lancer_bot.bat" /sc weekly /d LUN,MAR,MER,JEU,VEN /st 08:30 /f
```

Puis, dans le Planificateur de tâches, ouvrir la tâche et cocher :

- **Conditions** → décocher *Ne démarrer que si l'ordinateur est sur secteur*
  (sinon rien ne se lance sur batterie) ;
- **Paramètres** → *Exécuter la tâche dès que possible après un démarrage
  planifié manqué* — l'ordinateur allumé à 10h lance alors le bot à 10h
  plutôt que de sauter la journée ;
- **Paramètres** → *Si la tâche est déjà en cours* → **Ne pas démarrer une
  nouvelle instance**.

Le bot rend la main de lui-même à `ARRET_APRES_CLOTURE` (17h40 par
défaut), après la clôture des positions et l'envoi du bilan. Le cycle
quotidien est ainsi propre : démarrage, séance, synthèse, extinction.

Sans console pour répondre, la question « solder les positions ? » n'est
pas posée : le bot applique `SOLDER_POSITIONS_A_L_ARRET`.

## Notifications sur téléphone

1. Installer l'application **ntfy** (Android : Play Store ou F-Droid ;
   iOS : App Store).

2. Générer un nom de sujet et l'ajouter au `.env` :

   ```bash
   python -c "import secrets, io; io.open('.env','a',encoding='utf-8').write('NTFY_TOPIC=bot-trading-' + secrets.token_hex(8) + chr(10))"
   ```

   C'est Python qui écrit le fichier, volontairement. La redirection
   `>> .env` de PowerShell produit de l'**UTF-16**, que `python-dotenv`
   ne sait pas lire : le bot refuse alors de démarrer, avec une
   `UnicodeDecodeError` remontée à l'import de `config.py`. `Out-File`
   et `Set-Content` posent le même problème sous une autre forme, en
   ajoutant une marque d'ordre qui renomme silencieusement la clé.

   `config.py` détecte désormais ces trois encodages et s'en accommode,
   mais autant écrire le fichier proprement.

3. Dans l'application, s'abonner à ce même nom de sujet (serveur
   `ntfy.sh` par défaut).

4. Vérifier :

   ```bash
   python notifications.py
   ```

Le nom du sujet **est** le secret : quiconque le connaît peut lire les
notifications et en envoyer. Il vit dans `.env`, jamais dans le dépôt.

Ce qui est notifié : démarrage, chaque ouverture et clôture de position
avec le P&L net de frais, le bilan de fin de séance, et les incidents —
coupe-circuit journalier, ordre non exécuté, connexion IBKR perdue,
source RSS durablement bloquée.


# Univers de trading

Le bot suit **339 valeurs de la zone euro** :

| Pays | Valeurs | Place |
|---|---|---|
| France | 120 | Euronext Paris |
| Allemagne | 63 | Xetra |
| Italie | 36 | Borsa Italiana |
| Pays-Bas | 35 | Euronext Amsterdam |
| Espagne | 31 | Bolsa de Madrid |
| Belgique | 20 | Euronext Bruxelles |
| Finlande | 17 | Nasdaq Helsinki |
| Autriche | 8 | Wiener Börse |
| Portugal | 6 | Euronext Lisbonne |
| Irlande | 3 | Euronext Dublin |

**Tout est libellé en euros.** Le périmètre s'arrête volontairement à la zone
euro : le STOXX Europe 600 inclut le Royaume-Uni, la Suisse et la Scandinavie,
donc d'autres devises. Sur des positions de 25 €, les frais de conversion IBKR
pèseraient plus que le gain espéré.

## Deux langues, deux modèles

Un modèle de sentiment appliqué à une langue pour laquelle il n'a pas été
entraîné produit des scores sans rapport avec le texte. La langue de chaque
dépêche est donc détectée, et le modèle correspondant utilisé :

- **français** → CamemBERT financier, pour les valeurs du SBF 120
- **anglais** → FinBERT, pour le reste de la zone euro (la presse
  anglophone couvre SAP, ASML ou Iberdrola bien mieux que la presse française)

## Comment le risque d'erreur est contenu

Les 120 valeurs françaises ont des alias vérifiés un par un. Les 219 autres ne
pouvaient pas l'être — leurs alias sont générés automatiquement, avec quatre
garde-fous :

1. Suffixes juridiques retirés (`SAP SE` → `sap`)
2. Longueur minimale, sauf sigles vérifiés (`ENI`, `ASML`, `KBC`...)
3. Liste noire des noms ambigus — `Orange`, `Puma`, `Hera`, `Leonardo`,
   `Continental`, `Rational` désignent aussi des mots courants
4. Détection de collisions entre sociétés

**13 valeurs n'ont aucun alias exploitable et ne seront jamais tradées.** C'est
voulu : un signal manqué ne coûte rien, une valeur confondue coûte de l'argent.

Pour revenir au seul SBF 120, dans `config.py` :

```python
UNIVERS_ELARGI = False
```

---

# Composition de l'indice

Euronext révise le SBF 120 chaque trimestre. La liste dans `sbf120.py`
finit donc par dériver.

Le bot tente une vérification au démarrage et signale les écarts dans les
logs — **sans jamais modifier la liste automatiquement**. L'univers de
trading détermine sur quoi ton argent est engagé : une page mal lue ne doit
pas pouvoir le corrompre.

Vérification manuelle :

```
python univers.py
```

**Limite à connaître** : Euronext génère sa page côté navigateur, donc
l'extraction automatique échoue souvent. Le script te le dira clairement
plutôt que de prétendre avoir vérifié.

En pratique, garde le réflexe manuel une fois par trimestre :
[live.euronext.com](https://live.euronext.com/fr/product/indices/FR0003999481-XPAR)
→ onglet composition → comparer avec `sbf120.py`.

Pour désactiver la vérification au démarrage, dans `config.py` :

```python
VERIFIER_UNIVERS_AU_DEMARRAGE = False
```

---

# Sécurité des clés

## Pourquoi une variable d'environnement plutôt qu'un fichier

Un fichier `.env` posé dans le dossier du projet est lisible par tout ce qui
a accès à ce dossier : un outil de synchronisation, une sauvegarde cloud, un
dépôt git mal configuré, un assistant IA à qui tu donnes accès au dossier.

Une variable d'environnement Windows est stockée dans le registre utilisateur,
en dehors du dossier. Elle n'apparaît dans aucun fichier, ne part dans aucune
sauvegarde du projet, et reste invisible pour tout ce qui ne fait que lire le
dossier.

Le code lit d'abord les variables système, et ne retombe sur `.env` que si
elles sont absentes. Les deux méthodes coexistent sans conflit.

## Modifier ou supprimer une clé

```
setx FINNHUB_API_KEY "nouvelle_cle"     ... pour remplacer
reg delete HKCU\Environment /v FINNHUB_API_KEY /f    ... pour supprimer
```

Dans les deux cas, rouvrir le terminal ensuite.

Interface graphique équivalente : touche Windows → taper
*« variables d'environnement »* → *Modifier les variables d'environnement
pour votre compte*.

## Et pour IBKR ?

**Rien à protéger.** Le bot ne connaît aucun identifiant IBKR.

L'authentification se fait entièrement dans IB Gateway, que tu lances et
connectes à la main. Le bot se contente d'ouvrir une connexion locale vers
`127.0.0.1:7497` — une socket sur ta propre machine, sans mot de passe,
inaccessible depuis l'extérieur.

Si un jour tu vois un code qui demande tes identifiants IBKR en clair,
c'est un signal d'alarme : ce n'est pas ainsi que fonctionne l'API officielle.

## Bonnes pratiques

- Ne colle jamais ta clé dans un message, un ticket, ou une conversation
- Si tu penses l'avoir exposée : régénère-la depuis le dashboard Finnhub,
  c'est immédiat et gratuit
- Le fichier `.gitignore` du projet exclut déjà `.env`, `logs/` et `venv/`
- Restreins l'accès au dossier IB Gateway si plusieurs personnes utilisent le PC

---

# Comment le bot raisonne

```
Dépêche publiée sur un flux RSS
       ↓
Le bot relit les flux toutes les 60 s
       ↓
Rattachement à une valeur du SBF 120 (alias, accents, sigles)
   dépêche macro (« CAC 40 : la Bourse recule ») → ignorée
   aucune valeur reconnue → ignorée
       ↓
Plus d'une heure d'ancienneté ? → ignorée (déjà dans les cours)
       ↓
Déduplication : déjà vue dans les 30 dernières minutes ? → ignorée
       ↓
File d'attente Redis
       ↓
Modèle français note le sentiment (~50 ms) → 5 niveaux
       ↓
Confiance < 65% ? → ignorée
Sentiment neutre ? → ignorée
       ↓
Fenêtre de confirmation : 2ᵉ dépêche concordante dans les 5 min
       ↓
Vérifications : marché ouvert ? moins de 15 positions ?
                pas déjà investi sur cette valeur ? capital suffisant ?
       ↓
Ordre au marché chez IBKR (achat ou vente à découvert)
       ↓
Surveillance toutes les 5 s : +3% → on encaisse
                              -3% → on coupe
                              sentiment inversé → on sort
       ↓
17h25 → clôture de toutes les positions
```

---

# Fichiers du projet

| Fichier | Rôle |
|---|---|
| `main.py` | Point d'entrée — assemble et lance tout |
| `check_setup.py` | Diagnostic d'installation — à lancer en cas de doute |
| `config.py` | Tous les réglages |
| `sbf120.py` | Les 120 valeurs françaises, alias vérifiés |
| `europe.py` | Les 219 autres valeurs de la zone euro |
| `univers_global.py` | Univers effectif du bot, place de cotation par valeur |
| `alias_auto.py` | Génération des alias avec garde-fous |
| `matching.py` | Rattachement d'une dépêche à une valeur, filtre financier |
| `sources.py` | Les 61 sources et requêtes ciblées par société |
| `news_rss.py` | Collecte des flux RSS et déduplication |
| `diag_rss.py` | Diagnostic des flux — à lancer si rien n'arrive |
| `diag_dates.py` | Diagnostic des horodatages et fuseaux horaires |
| `diag_confiance.py` | Distribution des sentiments — pourquoi si peu d'ordres |
| `diag_frais.py` | Rentabilité après commissions — tailles de position viables |
| `sentiment.py` | Analyse de sentiment française et notation sur 5 niveaux |
| `decision.py` | Règles de trading et confirmation multi-sources |
| `broker.py` | Connexion IBKR, ordres, suivi des positions |
| `dashboard.py` | Interface web temps réel |
| `univers.py` | Contrôle de la composition de l'indice |
| `logs\etat.json` | Positions en cours — permet la reprise après redémarrage |
| `.gitignore` | Exclut les secrets et fichiers temporaires du versionnage |
| `.env` | Optionnel — méthode de secours si tu n'utilises pas les variables système |
| `logs\trades.csv` | Journal de tous les trades, pour analyse dans Excel |
| `logs\bot_*.log` | Journaux techniques quotidiens |

---

# En cas de problème

**Le bot ne reçoit aucune dépêche**

```
python diag_rss.py
```

Le diagnostic montre, flux par flux, combien de dépêches arrivent et où
elles sont filtrées. Trois causes fréquentes :

- **Hors séance** — normal. Les dépêches de plus d'une heure sont ignorées,
  et il y a peu de publications le soir ou le week-end.
- **Une URL de flux a changé** — le diagnostic affichera `[KO]` sur la source
  concernée. Corrige-la dans `FLUX_RSS` (`config.py`).
- **Une société n'est pas reconnue** — le diagnostic liste les titres non
  rattachés. Si tu y vois une valeur du SBF 120, ajoute son nom usuel dans
  le dictionnaire `ALIAS` de `matching.py`.

**Le bot reçoit des dépêches mais ne passe aucun ordre**

C'est le comportement normal au début. Le bot est volontairement sélectif :
il faut un sentiment non neutre, une confiance suffisante, et deux dépêches
concordantes dans la fenêtre. Le dashboard affiche la raison de chaque refus
dans la colonne *Décisions*.

**"Redis injoignable"**
Le service Redis n'est pas démarré. Ouvrir *Services* dans Windows et vérifier
que Memurai tourne. Avec Docker : `docker start redis`.

**"Connexion IBKR impossible"**
IB Gateway n'est pas lancé, ou l'API n'est pas activée, ou le port ne correspond pas.
Revérifie l'étape 6, en particulier la case *Read-Only API* qui doit être décochée.

**"Contrat introuvable pour XXX"**
IBKR ne reconnaît pas ce ticker. C'est normal pour quelques valeurs — le bot
les ignore et continue. Si cela concerne beaucoup de valeurs, vérifier que
le compte a bien accès à Euronext Paris.

**Le bot ne passe aucun ordre**
Les raisons sont affichées dans le dashboard, colonne *Décisions* :
marché fermé, sentiment neutre, confirmations insuffisantes, plafond atteint.
C'est souvent normal : le bot est conçu pour être sélectif.

**`python` n'est pas reconnu comme une commande**
Python n'a pas été ajouté au PATH. Réinstalle-le en cochant bien la case.

---

# Maintenance

- **Chaque trimestre** : vérifier la composition du SBF 120 sur
  [live.euronext.com](https://live.euronext.com/fr/product/indices/FR0003999481-XPAR)
  et mettre à jour `sbf120.py` si des valeurs sont entrées ou sorties de l'indice.
- **Chaque semaine pendant la phase de test** : ouvrir `logs\trades.csv` dans Excel
  pour évaluer si les seuils de 3% sont adaptés, ou s'il vaudrait mieux passer
  à -5% / +5%.

---

# Avertissement

Ce bot passe des ordres automatiquement. Le trading algorithmique comporte un
risque de perte en capital, et la vente à découvert peut entraîner des pertes
supérieures à la mise initiale.

Démarre en paper trading, observe le comportement sur plusieurs semaines, et ne
passe en argent réel qu'avec une somme dont la perte totale serait sans conséquence.

Ce code est un outil personnel et ne constitue pas un conseil en investissement.
