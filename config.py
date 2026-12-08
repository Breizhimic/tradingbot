"""
Configuration centrale du robot de trading SBF 120.

Tous les parametres ajustables du bot sont ici.
Les secrets (cles API) sont lus depuis le fichier .env — ne jamais les ecrire ici.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).parent

# Les secrets peuvent venir de deux endroits, par ordre de priorite :
#
#   1. Les variables d'environnement du systeme (methode recommandee).
#      Elles vivent hors du dossier du projet : rien a proteger dans les
#      fichiers, rien qui puisse fuir dans une sauvegarde ou un depot git.
#
#   2. Un fichier .env dans ce dossier (methode de secours, plus simple).
#
# load_dotenv ne remplace jamais une variable systeme deja definie :
# si la variable existe au niveau de Windows, le .env est ignore pour
# cette cle. Aucun risque de conflit entre les deux methodes.
def _encodage_env(chemin: Path) -> str:
    """
    Devine l'encodage du fichier .env a partir de sa marque d'ordre.

    Sur Windows, la faute est facile a commettre et couteuse a
    diagnostiquer : PowerShell ecrit en UTF-16 avec ">>", et Out-File
    comme Set-Content ajoutent une marque d'ordre en UTF-8. Dans les deux
    cas, python-dotenv lit le fichier en UTF-8 strict et echoue :

        UnicodeDecodeError: 'utf-8' codec can't decode byte 0xff

    L'exception remonte a l'import de ce module, donc le bot ne demarre
    pas du tout — pour une simple ligne de configuration. Plutot que de
    l'exiger dans un encodage precis, on lit celui qui est la.
    """
    if not chemin.exists():
        return "utf-8"
    try:
        debut = chemin.open("rb").read(4)
    except OSError:
        return "utf-8"
    if debut.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    if debut.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"      # sinon la premiere cle porte un ﻿ invisible
    return "utf-8"


_ENV = BASE_DIR / ".env"
load_dotenv(_ENV, override=False, encoding=_encodage_env(_ENV))


# ==========================================================================
# 1. MODE DE FONCTIONNEMENT
# ==========================================================================

# True  = paper trading (argent fictif, aucun risque)  <-- COMMENCER ICI
# False = compte reel (argent reel)
PAPER_TRADING = True

# Si True, le bot analyse et affiche tout mais ne passe AUCUN ordre.
# Utile pour observer le comportement sans rien declencher.
DRY_RUN = False


# ==========================================================================
# 2. CONNEXION INTERACTIVE BROKERS
# ==========================================================================

IBKR_HOST = "127.0.0.1"

# Port du Client Portal Gateway / TWS :
#   7497 = TWS paper trading
#   7496 = TWS compte reel
#   4002 = IB Gateway paper trading
#   4001 = IB Gateway compte reel
IBKR_PORT = 7497 if PAPER_TRADING else 7496

# Identifiant unique de la connexion API (laisser tel quel sauf conflit)
IBKR_CLIENT_ID = 1

# Devise et place de cotation par defaut.
# Chaque valeur porte sa propre place (voir univers_global.py) ; ces
# valeurs ne servent que de repli.
CURRENCY = "EUR"
EXCHANGE = "SBF"          # Code IBKR pour Euronext Paris
PRIMARY_EXCHANGE = "SBF"

# Type de donnees de marche demande a IBKR.
#
# Point decisif et facile a manquer : sans abonnement aux places
# europeennes — dix places differentes pour cet univers — le temps reel
# ne renvoie rien du tout. Les champs restent a NaN, prix() rend None,
# et CHAQUE ordre est refuse sur "Pas de cours". L'echec est muet.
#
#   1 = temps reel          (abonnement payant par place)
#   2 = frozen              (dernier cours connu, marche ferme)
#   3 = differe 15 min      (gratuit)          <-- defaut en paper
#   4 = differe frozen      (repli du differe)
#
# 15 minutes de retard sont sans importance ici : la chaine complete
# — publication, collecte RSS, analyse — met deja 5 a 20 minutes.
# Passer a 1 le jour ou les abonnements sont souscrits.
TYPE_DONNEES_MARCHE = 3 if PAPER_TRADING else 1

LIBELLE_DONNEES_MARCHE = {
    1: "temps reel",
    2: "frozen (dernier cours connu)",
    3: "differe 15 min",
    4: "differe frozen",
}

# Delai maximum d'attente d'une premiere cotation apres souscription,
# en secondes. En differe, la premiere valeur met plusieurs secondes.
DELAI_PREMIERE_COTATION = 6.0

# Pas de la boucle qui fait tourner la connexion IBKR, en secondes.
#
# ib_insync repose sur une boucle asyncio qui doit tourner pour que la
# socket soit lue : sans elle, aucun cours n'arrive et aucun statut
# d'ordre ne revient. C'est le thread principal qui s'en charge
# (voir main.py) ; les autres threads deposent leurs appels dans une
# file que cette meme boucle vide.
PAS_BOUCLE_IBKR = 0.2

# ==========================================================================
# UNIVERS DE TRADING
# ==========================================================================

# False : SBF 120 uniquement (120 valeurs francaises, alias verifies).
# True  : toute la zone euro (~340 valeurs : France, Allemagne, Pays-Bas,
#         Italie, Espagne, Belgique, Finlande, Portugal, Autriche, Irlande).
#
# Le perimetre s'arrete a la zone euro : le STOXX Europe 600 inclut le
# Royaume-Uni, la Suisse et la Scandinavie, donc d'autres devises. Sur des
# positions de 25 EUR, les frais de conversion pesent plus que le gain.
UNIVERS_ELARGI = True


# ==========================================================================
# 3. SOURCES D'ACTUALITES
# ==========================================================================
#
# Le bot lit des flux RSS francais.
#
# Finnhub a ete abandonne : son plan gratuit ne couvre que les valeurs
# americaines et renvoie une erreur 403 sur toutes les valeurs Euronext
# (verifie avec diag_news.py).
#
# Les flux ci-dessous sont publics et gratuits. Avoir plusieurs sources
# est necessaire au mecanisme de confirmation croisee : un ordre n'est
# passe que si CONFIRMATION_REQUISE sources distinctes concordent.

# ==========================================================================
# PORTES DE MATERIALITE
#
# Le modele de sentiment note une polarite lexicale, pas la presence d'un
# evenement. "Enagas stock holds steady" ressort "tres positif" a 93% de
# confiance : le titre dit pourtant que la valeur n'a pas bouge.
#
# Aucun reglage de seuil ne corrige cela — "holds steady" restera
# lexicalement positif. Le filtre doit donc porter sur la forme du titre,
# en amont du modele. Voir matching.py.
# ==========================================================================

# Ecarter les depeches qui constatent une absence de mouvement.
#
# Mesure sur les 114 titres distincts du 19/08 :
#   sans le filtre : 74 titres retenus
#   avec le filtre : 54 titres retenus  (-20)
#   vraies actualites perdues : 0 sur 17 cas de controle
#
# Le filtre cede devant un fait avere : "ABN AMRO stock holds firm after
# Q2 profit rises" adopte la forme du non-evenement mais annonce des
# resultats — il est conserve.
FILTRER_NON_EVENEMENTS = True

# Exiger qu'un evenement identifiable soit annonce : contrat, resultats,
# objectifs revises, approbation, operation, changement de recommandation.
#
# Nettement plus selectif, et pas encore justifie par des donnees :
#   avec la porte : 34 titres retenus sur 114 (-20 de plus)
#   vraies actualites perdues : 2 sur 17
#
# Laisse a False jusqu'a ce que le journal des signaux (journal.py) ait
# mesure le rendement a terme des deux populations. Durcir avant de
# mesurer reviendrait a remplacer un raisonnement par un autre.
EXIGER_EVENEMENT = False


# Activer les requetes ciblees par societe.
#
# Sans elles, le bot depend de la chance : il faut qu'un fil generaliste
# mentionne une valeur du SBF 120. Sur un echantillon reel, 18 depeches
# sur 33 etaient de la macro sans societe nommee.
#
# Avec elles, on interroge explicitement les 120 valeurs. Le rendement
# nominatif est de 100% par construction.
SOURCES_CIBLEES = True

# Construction de la liste complete (voir sources.py)
from sources import toutes_les_sources          # noqa: E402
FLUX_RSS = toutes_les_sources(inclure_ciblees=SOURCES_CIBLEES)

# Delai entre deux tours de collecte, en secondes.
RSS_INTERVALLE = 60

# Pause entre deux flux d'un meme cycle, en secondes.
# Evite de saturer un serveur et de se faire blacklister.
DELAI_ENTRE_FLUX = 1.0

# Nombre de lots cibles interroges par cycle.
#
# Avec l'univers elargi, il y a une quarantaine de lots. A 6 par cycle,
# l'univers complet est couvert en 7 minutes environ : chaque valeur est
# donc consultee toutes les 7 minutes.
#
# C'est coherent avec le reste de la chaine : une depeche met deja 5 a
# 10 minutes a apparaitre dans un flux RSS apres sa publication.
# Augmenter davantage accelererait peu le signal utile tout en
# multipliant les requetes.
LOTS_CIBLES_PAR_CYCLE = 6

# Age maximum d'une depeche pour etre traitee, en secondes.
#
# 2 heures plutot qu'une seule, pour deux raisons constatees en pratique :
#   - les flux francais declarent leur fuseau de facon inegale, ce qui
#     introduit jusqu'a 2h d'incertitude sur l'age reel ;
#   - le rythme de publication est irregulier : une depeche importante
#     peut n'etre reprise qu'une heure apres l'evenement.
#
# Au-dela de ce seuil, l'information est consideree comme deja integree
# dans les cours : y reagir n'aurait plus de sens.
AGE_MAX_NEWS = 7200      # 2 heures

# Au demarrage, le bot memorise les depeches deja publiees sans les traiter :
# sans cela, il ouvrirait des positions sur des informations vieilles de
# plusieurs heures, deja integrees dans les cours.
#
# Ce parametre fait une exception pour les depeches vraiment fraiches.
# Une information publiee il y a moins de 10 minutes n'a pas encore ete
# digeree par le marche : la traiter au demarrage est legitime, et cela
# evite d'attendre la prochaine publication pour voir le bot fonctionner.
#
# Mettre a 0 pour ignorer strictement tout ce qui precede le demarrage.
AMORCAGE_AGE_TRAITE = 600      # 10 minutes

# Nombre de workers qui analysent le sentiment en parallele
SENTIMENT_WORKERS = 4

# Cle Finnhub — conservee pour les scripts de diagnostic uniquement.
# Le bot ne s'en sert plus.
FINNHUB_API_KEY = os.getenv("FINNHUB_API_KEY", "")

# Au demarrage, comparer la liste locale du SBF 120 (sbf120.py) a la
# composition publiee par Euronext, et signaler les ecarts.
#
# La verification est non bloquante et ne modifie jamais sbf120.py :
# l'univers de trading ne doit pas changer tout seul. Voir univers.py.
VERIFIER_UNIVERS_AU_DEMARRAGE = True


# ==========================================================================
# 4. REDIS (file de messages + deduplication)
# ==========================================================================

REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
REDIS_DB = 0

# Duree de vie d'une empreinte de news dans le cache de deduplication.
#
# DOIT depasser AGE_MAX_NEWS, sinon la deduplication ne deduplique rien :
# l'empreinte expire alors que la depeche est encore consideree comme
# fraiche, et celle-ci reintegre le pipeline au passage suivant.
#
# Constate sur le journal du 19/08 avec 1800 s contre 7200 s de fraicheur :
# chaque depeche revenait toutes les 30 minutes, quatre fois de suite.
# 348 depeches "retenues" pour 114 titres reellement distincts.
#
# Consequence concrete : une position soldee pouvait etre rouverte une
# demi-heure plus tard sur la meme depeche — un generateur de frais pur.
DEDUP_TTL = AGE_MAX_NEWS + 3600      # une heure de marge apres la peremption


# ==========================================================================
# 5. MODELE DE SENTIMENT
# ==========================================================================

# Deux modeles de sentiment, un par langue.
#
# Un modele applique a une langue pour laquelle il n'a pas ete entraine
# produit des scores sans rapport avec le contenu — et le bot passerait
# des ordres dessus. La langue de chaque depeche est donc detectee, et
# le modele correspondant est utilise.
#
#   francais : CamemBERT entraine sur le Financial PhraseBank francais.
#              Sert aux valeurs du SBF 120, couvertes par la presse
#              francaise.
#
#   anglais  : FinBERT, le modele de reference du domaine. Sert au reste
#              de la zone euro : la presse financiere internationale
#              couvre les grandes valeurs allemandes, neerlandaises,
#              italiennes et espagnoles en anglais.
SENTIMENT_MODEL_FR = "bardsai/finance-sentiment-fr-base"
SENTIMENT_MODEL_EN = "ProsusAI/finbert"

# Modele utilise quand la langue n'est pas identifiee avec certitude
SENTIMENT_MODEL = SENTIMENT_MODEL_FR
FINBERT_MODEL = SENTIMENT_MODEL_EN     # compatibilite anciens scripts

# Charger le modele anglais. Le desactiver economise ~440 Mo de RAM,
# mais les depeches anglaises ne seront alors plus analysees.
CHARGER_MODELE_EN = True

# Utiliser le GPU si disponible ("cuda"), sinon CPU
DEVICE = os.getenv("TORCH_DEVICE", "cpu")

# Seuils de conversion du score brut FinBERT (-1.0 a +1.0) vers les 5 niveaux
SENTIMENT_THRESHOLDS = {
    "tres_positif": 0.60,
    "positif": 0.25,
    "neutre_haut": 0.25,
    "neutre_bas": -0.25,
    "negatif": -0.25,
    "tres_negatif": -0.60,
}

# Confiance minimale du modele pour qu'un signal soit considere valide
MIN_CONFIDENCE = 0.65


# ==========================================================================
# 6. REGLES DE TRADING
# ==========================================================================

# --- Capital et sizing ---
CAPITAL_INITIAL = 40000.0        # EUR
# Part du capital par position.
#
# Calculee pour que MAX_POSITIONS lignes tiennent exactement dans la
# part engageable de l'enveloppe (hors reserve de liquidites). Sans ce
# calcul, une reserve de 10% avec 20 lignes de 5% donnerait 18 lignes
# possibles seulement : le plafond affiche et le plafond reel
# divergeraient silencieusement.
#
# Valeurs actuelles : 40 000 EUR, 10% de reserve, 20 lignes
#                     -> 36 000 / 20 = 1 800 EUR par position
def _taille_position():
    return (1 - RESERVE_LIQUIDITES) / MAX_POSITIONS

# Base de calcul de la taille de position.
#
#   "disponible" : pourcentage des liquidites non encore engagees.
#                  Les positions retrecissent au fur et a mesure
#                  (500 -> 165 -> 110 -> 74...). Convient quand on veut
#                  beaucoup de petites lignes et garder de la reserve.
#
#   "total"      : pourcentage de l'enveloppe complete.
#                  Toutes les positions font la meme taille
#                  (500 / 3 = 167 EUR chacune). Necessaire des lors que
#                  l'on vise un nombre precis de lignes egales : sinon
#                  la derniere passe sous le seuil de rentabilite et
#                  se voit refusee.
BASE_TAILLE_POSITION = "total"
MAX_POSITIONS = 20               # Plafond de positions simultanees

# ==========================================================================
# GARDE-FOUS DE RISQUE
#
# Ces limites n'avaient pas d'objet avec 500 EUR : le capital lui-meme
# bornait l'exposition. A 40 000 EUR, elles deviennent le principal
# rempart contre une serie de decisions correlees.
# ==========================================================================

# --- Concentration sectorielle ---
#
# Les nouvelles arrivent par secteur : le jour ou la BCE parle, toutes
# les banques bougent ensemble. Sans limite, le bot pourrait ouvrir
# vingt lignes bancaires et croire diversifier alors qu'il concentre.
#
# Avec 20 positions et 4 par secteur, il faut au moins 5 secteurs
# differents pour deployer l'enveloppe complete.
MAX_POSITIONS_PAR_SECTEUR = 4

# --- Reserve de liquidites ---
#
# Part de l'enveloppe jamais engagee. Sert a saisir un signal
# exceptionnel quand les autres lignes sont prises, et evite d'etre
# a 100% investi en permanence.
RESERVE_LIQUIDITES = 0.10        # 10% conserves en cash

# --- Coupe-circuit journalier ---
#
# Si les pertes realisees de la journee depassent ce seuil, le bot
# cesse d'ouvrir de nouvelles positions jusqu'a la seance suivante.
# Les positions en cours restent surveillees et soldees normalement.
#
# Sans ce garde-fou, rien n'empeche d'enchainer plusieurs series
# perdantes dans la meme journee — typiquement quand le marche entier
# part dans une direction et que les signaux se trompent tous ensemble.
PERTE_MAX_JOURNALIERE = 0.02     # 2% de l'enveloppe, soit 800 EUR

# Nombre maximum d'ordres ouverts par jour.
# Borne les frais et limite les degats d'une boucle imprevue.
MAX_ORDRES_PAR_JOUR = 30

# Taille de position, deduite des parametres ci-dessus (voir _taille_position)
POSITION_SIZE_PCT = _taille_position()

# ==========================================================================
# FRAIS DE COURTAGE
#
# Point decisif, souvent sous-estime : sur de petites positions, les frais
# depassent le gain vise.
#
# Tarifs IBKR sur Euronext et Xetra :
#   plan Tiered : 0,05% du montant, minimum 1,25 EUR par ordre
#   plan Fixed  : 0,05% du montant, minimum 3,00 EUR par ordre
#
# ATTENTION : le plan Fixed est actif PAR DEFAUT a l'ouverture du compte.
# Passer au plan Tiered depuis le Client Portal divise les frais par 2,4
# sur les petits ordres. Verifie ce reglage avant de trader en reel.
# ==========================================================================

COMMISSION_MIN = 1.25            # EUR par ordre (1.25 Tiered, 3.00 Fixed)
COMMISSION_PCT = 0.0005          # 0,05% du montant


def frais_ordre(montant: float) -> float:
    """Commission d'un ordre."""
    return max(COMMISSION_MIN, COMMISSION_PCT * montant)


def frais_aller_retour(montant: float) -> float:
    """Commission d'un cycle complet : ouverture puis cloture."""
    return frais_ordre(montant) * 2


def position_rentable_min(objectif_pct: float) -> float:
    """
    Position minimale pour que l'objectif de gain couvre les frais.

    En dessous, un trade gagnant se solde par une perte nette.
    """
    return (2 * COMMISSION_MIN) / objectif_pct


# Marge appliquee au point mort pour definir MIN_ORDER_VALUE.
#
# 1.15 laisse passer des positions de 100 EUR (point mort a 83 EUR).
# C'est une marge mince : sur une telle position, les frais absorbent
# 83% du gain brut, et le moindre ecart de prix d'execution suffit a
# effacer le reste.
#
# Monter cette valeur rend le bot plus exigeant :
#   1.15 -> seuil  96 EUR   frais = 83% du gain
#   1.50 -> seuil 125 EUR   frais = 67% du gain
#   3.00 -> seuil 250 EUR   frais = 33% du gain
MARGE_RENTABILITE = 1.15

# Seuil d'alerte : part maximale du gain brut absorbee par les frais.
# Au-dela, le bot signale au demarrage que la configuration est fragile,
# sans pour autant refuser de trader.
ALERTE_PART_FRAIS = 0.50

# Comportement quand une reduction fait passer sous le seuil.
#
# Avec peu de positions et une petite enveloppe, les reductions
# (signal unique, depeche descriptive) tombent vite sous le minimum
# rentable : 167 EUR reduits de moitie font 83 EUR, en dessous des
# 125 EUR requis.
#
#   "plancher" : la position est ramenee au minimum rentable plutot
#                que refusee. L'exposition reste reduite — 125 au lieu
#                de 167 EUR — tout en restant economiquement viable.
#
#   "refuser"  : aucune position. Seuls les signaux pleinement confirmes
#                et non descriptifs donnent lieu a un ordre. Plus
#                selectif, mais tres peu de trades avec une petite
#                enveloppe.
REDUCTION_SOUS_SEUIL = "plancher"

# Refuser les ordres sous le seuil de rentabilite.
#
# True  : le bot n'ouvre que des positions economiquement viables.
#         Avec une petite enveloppe, il tradera donc peu, voire pas.
# False : le bot trade quand meme, en connaissance de cause.
#         A n'utiliser qu'en paper trading, ou les frais sont fictifs.
REFUSER_ORDRES_NON_RENTABLES = True

# Plafond d'enveloppe que le bot s'autorise a engager, quel que soit le
# solde reel du compte.
#
# Indispensable en paper trading : IBKR credite le compte fictif de
# 1 000 000 USD. Sans plafond, le bot calculerait des positions de 50 000 USD
# et les resultats n'auraient aucun rapport avec ce qu'il fera en reel.
#
# Avec 40 000 EUR reparties sur 20 lignes, chaque position vaut 2 000 EUR.
# A cette taille, les frais de courtage ne pesent plus que 4% du gain vise,
# contre 50% sur des positions de 167 EUR.
#
# Attention : cette enveloppe doit rester coherente avec ce que tu es
# reellement pret a engager. En paper trading elle est fictive, mais c'est
# elle qui determine la validite des resultats observes : tester sur
# 40 000 EUR puis passer en reel avec 500 EUR donnerait une economie
# completement differente.
#
# Mettre a None pour utiliser reellement tout le solde du compte.
CAPITAL_PLAFOND = 40000.0

# --- Signaux d'entree ---
# Niveaux de sentiment declenchant un achat (position longue)
SIGNAUX_ACHAT = ["tres_positif", "positif"]
# Niveaux de sentiment declenchant une vente a decouvert (position courte)
SIGNAUX_SHORT = ["tres_negatif", "negatif"]

# Autorise la vente a decouvert.
#
# IBKR exige un compte sur marge avec au moins 2 000 USD pour vendre a
# decouvert (regle Reg T). En dessous, le compte est en mode "cash" et
# tout ordre de vente a decouvert sera refuse par le broker.
#
# Laisse a False, le bot n'ouvre que des positions longues : une actualite
# negative ne declenche pas de short, mais sert toujours a sortir d'une
# position longue existante (voir SORTIE_SUR_INVERSION).
#
# Active en paper, JAMAIS en reel — et c'est PAPER_TRADING qui le decide,
# pas une valeur ecrite a la main : le jour ou tu basculeras, le short se
# desactivera tout seul. Un oubli ici couterait cher, la perte sur une
# vente a decouvert n'etant pas bornee.
#
# Pourquoi l'activer en paper alors qu'il ne servira pas en reel : la
# seance du 24/08 a montre que 47% des signaux sont negatifs. Short
# desactive, le bot jetait la moitie de son signal et n'a passe aucun
# ordre de la journee. On ne mesure rien avec zero trade.
#
# ATTENTION A LA LECTURE DES RESULTATS. Les trades courts ne se
# transposeront pas au compte reel. Quand tu depouilleras la campagne,
# regarde la colonne "sens" : seule la sous-population LONG prefigure ce
# que fera le bot avec de l'argent reel. diag_signaux.py separe les deux.
AUTORISER_SHORT = PAPER_TRADING

# --- Confirmation multi-sources ---
#
# Un ordre n'est passe que si plusieurs depeches distinctes concordent
# sur la meme valeur dans un intervalle donne.
#
# La fenetre doit etre coherente avec le rythme de collecte. Les flux RSS
# sont relus toutes les RSS_INTERVALLE secondes (60 par defaut) : une
# fenetre de 30s ne couvrirait qu'un seul passage, et deux sources
# publiant a quelques minutes d'ecart ne se confirmeraient jamais.
# On prend donc plusieurs cycles de collecte.
CONFIRMATION_REQUISE = 2         # Depeches distinctes requises

# Fenetre de confirmation.
#
# 300 s rendaient la regle inatteignable par construction : la rotation
# complete des requetes ciblees prend 7 minutes, donc deux depeches sur la
# meme valeur ne pouvaient quasiment jamais tomber dans la meme fenetre.
# Verifie sur le journal du 19/08 — zero ordre par confirmation, la
# totalite passait par la voie du signal unique.
#
# 30 minutes ne suffisaient toujours pas. Mesure sur la seance du 24/08 :
# quatre depeches Volkswagen sur la meme restructuration, a 11h01, 11h59,
# 13h00 et 16h40. Aucune paire dans une fenetre de 30 min, donc aucune
# confirmation — alors que le sujet etait manifestement confirme.
#
# Deux heures recouvrent 11h01+11h59 et 11h59+13h00. C'est le rythme reel
# auquel une meme histoire est reprise par plusieurs medias.
#
# Le cout est une entree plus tardive sur le mouvement. Assume : avec une
# chaine qui met deja 5 a 20 minutes, on ne joue pas la reaction immediate
# mais la tendance de sentiment (voir PROJET.md section 5).
CONFIRMATION_WINDOW = 7200       # 2 heures

# Exiger que les confirmations viennent de sources DIFFERENTES.
#
# True  : plus rigoureux, mais tres selectif — deux medias doivent traiter
#         le meme sujet dans la fenetre.
# False : deux depeches distinctes suffisent, meme d'un seul media.
#         Une societe qui genere plusieurs articles en quelques minutes
#         est deja un signal en soi.
#
# False au demarrage, le temps d'observer le volume reel de signaux.
CONFIRMATION_SOURCES_DISTINCTES = False

# --- Signal unique ---
#
# Autorise un ordre sur une SEULE depeche, sans confirmation, lorsque le
# signal est exceptionnellement net.
#
# A manier avec prudence. La confiance mesuree ci-dessous est celle du
# MODELE dans sa propre classification, pas la fiabilite de l'information.
# Un modele peut etre sur a 95% qu'une depeche est positive sans que
# cette depeche ait la moindre portee boursiere.
#
# La confirmation croisee repond a une autre question : l'information
# est-elle reelle et materielle ? Deux medias qui la reprennent, c'est
# un indice. La confiance du modele ne remplace pas cet indice.
#
# D'ou le compromis retenu : on autorise l'entree, mais avec une position
# reduite. On participe au mouvement sans engager la mise complete sur
# une information non recoupee.
SIGNAL_UNIQUE_AUTORISE = True

# Confiance minimale du modele. A calibrer sur tes donnees reelles :
# lance "python diag_confiance.py" pour voir la distribution observee.
# Si la plupart des depeches depassent deja ce seuil, la regle ne filtre
# rien et revient a supprimer la confirmation.
#
# UN SEUIL UNIQUE N'EST PAS NEUTRE. Mesure sur la seance du 24/08 :
#
#   signaux POSITIFS   n=8    mediane 0.802    au-dessus de 0.90 :  0/8  (0%)
#   signaux NEGATIFS   n=30   mediane 0.958    au-dessus de 0.90 : 24/30 (80%)
#
# Le modele est systematiquement plus sur de lui sur une actualite
# negative. A 0.90, le seuil laisse donc passer quatre shorts sur cinq et
# AUCUN long — ce n'est pas un choix de conception, c'est un effet de
# bord du calibrage du modele.
#
# Consequence directe : avec le short active, le bot deviendrait presque
# exclusivement vendeur, alors que le compte reel sera exclusivement
# acheteur. La campagne de paper trading mesurerait le contraire de ce
# qu'elle doit mesurer.
#
# D'ou deux seuils, chacun cale sur la distribution de son propre sens.
# Celui des longs est volontairement place a la mediane observee : il
# s'agit d'obtenir des trades a mesurer, pas de maximiser la qualite.
# A revoir des que le journal contiendra plusieurs semaines — huit
# signaux positifs ne calibrent rien.
SIGNAL_UNIQUE_CONFIANCE_MIN = 0.90          # sens SHORT
SIGNAL_UNIQUE_CONFIANCE_MIN_LONG = 0.80     # sens LONG

# Niveaux de sentiment eligibles. Volontairement limite aux extremes :
# un simple "positif" ne justifie pas de se passer de confirmation.
SIGNAL_UNIQUE_NIVEAUX = ["tres_positif", "tres_negatif"]

# Interdire le signal unique sur une depeche descriptive.
#
# Le signal unique se passe de recoupement au motif que le signal est
# exceptionnellement net. Une depeche descriptive rend compte d'un
# mouvement DEJA survenu : la nettete du sentiment y mesure l'ampleur du
# mouvement passe, pas la portee d'une information nouvelle. Cumuler les
# deux, c'est se passer de confirmation precisement quand elle serait le
# plus utile.
#
# Ces depeches restent traitees par la voie normale, avec confirmation.
SIGNAL_UNIQUE_EXCLUT_DESCRIPTIF = True

# Fraction de la taille de position normale.
# 0.5 = demi-position sur un signal non recoupe.
SIGNAL_UNIQUE_TAILLE = 0.5

# Sources jugees suffisamment fiables pour un ordre sans confirmation.
# Vide = toutes les sources sont acceptees.
#
# NE PAS y mettre les flux AMF : verifie le 24/08/2026, ils ne portent pas
# l'information reglementee des emetteurs mais la communication du
# regulateur (pedagogie, doctrine, sanctions d'intermediaires). Sur 400
# depeches, aucune rattachee a une valeur de l'univers. Les inscrire ici
# reviendrait a supprimer tous les signaux uniques.
#
# Le journal des signaux (diag_signaux.py, section "Sources ayant
# declenche un ordre") dira lesquelles meritent cette confiance.
SIGNAL_UNIQUE_SOURCES = []

# --- Depeches descriptives ---
#
# Une depeche qui rend compte d'un mouvement deja survenu — "Nokia shares
# slide 3.6%", "l'action recule apres..." — n'est pas une information
# nouvelle. Au moment ou elle parait, le cours a deja bouge.
#
# C'est un point important : sur des seuils de +/-3%, une depeche
# annoncant deja -3.6% signifie que le stop loss serait franchi des
# l'entree en position.
#
# Trois traitements possibles :
#   "ignorer"  : aucune position sur ces depeches (le plus prudent)
#   "reduire"  : position reduite, comme pour un signal unique
#   "normal"   : traitees comme les autres (momentum assume)
#
# "reduire" au demarrage : on observe leur comportement sans y engager
# la mise pleine. Le journal des trades permettra de trancher.
TRAITEMENT_DESCRIPTIF = "reduire"

# Fraction de la taille normale quand TRAITEMENT_DESCRIPTIF vaut "reduire"
#
# Les deux reductions se cumulent. Avec 500 EUR d'enveloppe :
#
#   2 depeches concordantes, information nouvelle  -> 25.00 EUR
#   2 depeches concordantes, mouvement deja fait   -> 12.50 EUR
#   1 depeche tres nette, information nouvelle     -> 12.50 EUR
#   1 depeche tres nette, mouvement deja fait      ->  6.25 EUR
#
# Le dernier cas tombe sous MIN_ORDER_VALUE et est donc refuse : le
# signal le plus faible — une seule depeche, decrivant un mouvement
# passe — ne genere aucune position. C'est le comportement souhaite.
TAILLE_DESCRIPTIF = 0.5

# --- Sorties ---
TAKE_PROFIT_PCT = 0.03           # +3% -> on encaisse
STOP_LOSS_PCT = -0.03            # -3% -> on coupe

# Sortie anticipee si le sentiment s'inverse avant d'atteindre un seuil de prix
SORTIE_SUR_INVERSION = True

# --- Montant minimum d'un ordre ---
#
# Calcule a partir des frais reels, et non fixe arbitrairement : en
# dessous de ce seuil, un take profit rapporte moins que les commissions
# de l'aller-retour.
#
# Avec 1,25 EUR de commission minimum et un objectif de +3%, le point
# mort se situe a 83 EUR. Avec la marge, le seuil est a 125 EUR.
#
# Consequence directe : avec une enveloppe de 500 EUR et des positions
# de 5%, le bot ne passera aucun ordre. C'est voulu — mieux vaut ne pas
# trader que trader a perte garantie. Lance "python diag_frais.py" pour
# voir les combinaisons viables.
POINT_MORT = position_rentable_min(TAKE_PROFIT_PCT)
MIN_ORDER_VALUE = POINT_MORT * MARGE_RENTABILITE

# Frequence de verification des positions ouvertes (secondes)
POSITION_CHECK_INTERVAL = 5


# ==========================================================================
# 7. HORAIRES DE MARCHE (Euronext Paris, heure de Paris)
# ==========================================================================

TIMEZONE = "Europe/Paris"
MARKET_OPEN = "09:00"
MARKET_CLOSE = "17:30"

# Ne pas ouvrir de position avant cette heure.
#
# Avec des donnees differees de 15 minutes, il n'existe aucune cotation
# exploitable dans le premier quart d'heure : le 03/09, Bouygues et
# Legrand ont ete achetes a 09h01 sur la cloture de la veille.
#
# L'ouverture est de toute facon la periode la moins propice — ecarts
# larges, volatilite de fixing — et le bot joue une tendance de
# sentiment, pas l'ouverture.
#
# A ramener a "09:00" le jour ou les donnees temps reel seront souscrites.
NO_NEW_POSITION_BEFORE = "09:20"

# Ne plus ouvrir de nouvelle position apres cette heure
NO_NEW_POSITION_AFTER = "17:00"

# Cloturer toutes les positions a la fin de la seance.
#
# True  : aucune position n'est conservee d'un jour sur l'autre.
#         Supprime le risque de gap a l'ouverture — une mauvaise
#         nouvelle nocturne peut faire ouvrir un titre a -10%, bien
#         au-dela du stop loss qui ne peut pas s'appliquer marche ferme.
#
#         Cout : chaque ligne encore ouverte le soir est soldee puis
#         rouverte le lendemain si le signal persiste. A 2,50 EUR
#         l'aller-retour et 20 lignes, cela represente 50 EUR par jour,
#         soit environ 12 500 EUR par an si le bot deploie tout chaque
#         seance — 31% d'une enveloppe de 40 000 EUR.
#
# False : les positions courent jusqu'a leur take profit ou stop loss.
#         Beaucoup moins de frais, mais exposition aux gaps nocturnes.
#
# True reste le choix par defaut : le gap est un risque non borne, alors
# que les frais sont previsibles. A reconsiderer apres quelques semaines
# de donnees — logs/trades.csv indique combien de lignes sont soldees
# par la cloture de fin de seance plutot que par un seuil de prix.
CLOSE_ALL_AT_EOD = True
EOD_CLOSE_TIME = "17:25"

# Heure a laquelle le bot rend la main de lui-meme, ou None pour qu'il
# tourne indefiniment.
#
# Utile des lors qu'il est lance chaque matin par le planificateur de
# taches : sans arret, l'instance de la veille tournerait encore et la
# tache du lendemain serait refusee. Postérieure a EOD_CLOSE_TIME, le
# temps que les clotures s'executent et que le bilan parte.
ARRET_APRES_CLOTURE = "17:40"

# Que faire des positions encore ouvertes quand le bot s'arrete sans
# personne devant l'ecran (tache planifiee, arret systeme).
#
# True  : elles sont soldees. Aucune position ne survit au bot, donc
#         aucune ne se retrouve sans stop loss ni take profit.
# False : elles sont conservees et reprises au demarrage suivant
#         (voir synchroniser_positions). Moins de frais, mais elles
#         passent la nuit sans surveillance.
#
# True par coherence avec CLOSE_ALL_AT_EOD : si l'on refuse deja de
# garder une position d'un jour sur l'autre, on ne va pas en laisser une
# derriere soi a l'extinction.
SOLDER_POSITIONS_A_L_ARRET = True


# ==========================================================================
# 8. DASHBOARD WEB
# ==========================================================================

# Local uniquement : le tableau de bord n'a pas d'authentification et montre
# capital, positions et P&L. Le suivi a distance passe par les notifications.
DASHBOARD_HOST = "127.0.0.1"
DASHBOARD_PORT = 8080


# ==========================================================================
# 8bis. NOTIFICATIONS PUSH (ntfy)
#
# Le bot tourne sans surveillance. Sans notification, une prise de
# position ou un coupe-circuit se decouvre en consultant le dashboard,
# c'est-a-dire trop tard.
#
# ntfy ne demande ni compte ni cle : on choisit un nom de sujet, on s'y
# abonne depuis l'application mobile, et un POST suffit a publier.
#
# LE NOM DU SUJET EST LE SECRET. Quiconque le connait peut lire tes
# notifications et t'en envoyer. Prends-le long et aleatoire, et garde-le
# dans le .env — jamais dans ce fichier, qui est versionne.
#
#     NTFY_TOPIC=bot-trading-3f8a91c7d24b   dans .env
# ==========================================================================

NOTIFICATIONS = True

# Nombre d'echecs consecutifs avant qu'une source ne soit signalee.
# Trois echecs, c'est deja 14 minutes de back-off cumule : la source ne
# repond plus, ce n'est plus un incident passager.
ECHECS_AVANT_ALERTE = 3

NTFY_SERVEUR = os.getenv("NTFY_SERVEUR", "https://ntfy.sh")
NTFY_TOPIC = os.getenv("NTFY_TOPIC", "")

# Nombre d'evenements conserves dans l'historique affiche
MAX_EVENTS_DISPLAY = 100


# ==========================================================================
# 9. LOGS
# ==========================================================================

LOG_DIR = BASE_DIR / "logs"
LOG_LEVEL = "INFO"
LOG_DIR.mkdir(exist_ok=True)

# Fichier CSV ou chaque trade est archive pour analyse posterieure
TRADES_CSV = LOG_DIR / "trades.csv"

# Journal de TOUS les signaux candidats, ordres passes comme refuses.
#
# C'est le substitut au backtest, impossible ici faute d'archives RSS.
# En consignant aussi les signaux ecartes, on pourra mesurer le rendement
# a terme de chaque categorie et savoir si un filtre retire du bruit ou
# de l'information. Voir journal.py et diag_signaux.py.
#
# Aucun effet sur le comportement du bot : mettre a False ne fait que
# cesser d'ecrire.
JOURNAL_SIGNAUX = True
SIGNAUX_CSV = LOG_DIR / "signaux.csv"

# Etat du bot (positions ouvertes, historique de session).
# Relu au demarrage pour reprendre la surveillance des positions en cours
# apres un arret, un redemarrage de VS Code ou du PC.
ETAT_JSON = LOG_DIR / "etat.json"
