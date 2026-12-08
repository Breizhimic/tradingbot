"""
Rattachement d'une actualite a une valeur du SBF 120.

C'est la piece la plus critique du bot : si une depeche n'est pas
correctement rattachee, elle est perdue ; si elle est mal rattachee,
le bot trade la mauvaise valeur.

Les difficultes reelles observees sur les flux francais :

  "Hermes: RBC abaisse son objectif de cours"
      -> accent absent, nom court alors que la fiche dit
         "Hermes International"

  "ADP integre Nagpur et annonce un trafic groupe..."
      -> sigle, alors que la fiche dit "Aeroports de Paris"

  "Scor declasse a vendre par UBS"
      -> casse differente de "SCOR"

  "L'Europe recule, la situation au Moyen-Orient toujours tendue"
      -> aucune valeur concernee, doit etre ecarte

  "Air Liquide" ne doit pas etre confondu avec "Air France",
  et le ticker "AI" ne doit pas se declencher sur le mot "ai"
  dans "il ai" ou sur "IA" dans "intelligence artificielle".

D'ou : normalisation des accents, alias explicites, correspondance
sur frontieres de mots, et filtrage des depeches macro.
"""

import re
import unicodedata

from sbf120 import SBF120


# ==========================================================================
# Normalisation
# ==========================================================================

def normaliser(texte: str) -> str:
    """Minuscules, sans accents, ponctuation reduite a des espaces."""
    if not texte:
        return ""
    t = unicodedata.normalize("NFD", texte)
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = t.lower()
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


# ==========================================================================
# Alias par valeur
#
# Formes reellement rencontrees dans la presse francaise, en plus du
# nom officiel. Les alias trop courts ou trop ambigus sont evites :
# mieux vaut manquer une depeche que d'en attribuer une a tort.
# ==========================================================================

ALIAS = {
    "AC":    ["accor"],
    "AI":    ["air liquide"],
    "AIR":   ["airbus"],
    "ALO":   ["alstom"],
    "MT":    ["arcelormittal", "arcelor mittal"],
    "CS":    ["axa"],
    "BNP":   ["bnp paribas", "bnp"],
    "EN":    ["bouygues"],
    "CAP":   ["capgemini", "cap gemini"],
    "CA":    ["carrefour"],
    "ACA":   ["credit agricole", "credit agricole sa", "casa"],
    "BN":    ["danone"],
    "DSY":   ["dassault systemes", "dassault systeme"],
    "EDEN":  ["edenred"],
    "ENGI":  ["engie"],
    "EL":    ["essilorluxottica", "essilor luxottica", "essilor"],
    "ERF":   ["eurofins", "eurofins scientific"],
    "RMS":   ["hermes", "hermes international"],
    "KER":   ["kering"],
    "LR":    ["legrand"],
    "OR":    ["l oreal", "loreal"],
    "MC":    ["lvmh", "louis vuitton", "moet hennessy"],
    "ML":    ["michelin"],
    "ORA":   ["orange"],
    "RI":    ["pernod ricard", "pernod"],
    "PUB":   ["publicis", "publicis groupe"],
    "RNO":   ["renault"],
    "SAF":   ["safran"],
    "SGO":   ["saint gobain", "saint-gobain"],
    "SAN":   ["sanofi"],
    "SU":    ["schneider electric", "schneider"],
    "GLE":   ["societe generale", "socgen"],
    "STLAP": ["stellantis"],
    "STMPA": ["stmicroelectronics", "stmicro", "st micro"],
    "TEP":   ["teleperformance"],
    "HO":    ["thales"],
    # "total" retire : voir EXPRESSIONS_INTERDITES
    "TTE":   ["totalenergies", "total energies"],
    "URW":   ["unibail", "unibail rodamco", "unibail-rodamco-westfield"],
    "VIE":   ["veolia"],
    "DG":    ["vinci"],

    "ADP":   ["aeroports de paris", "groupe adp", "adp"],
    "AKE":   ["arkema"],
    "AMUN":  ["amundi"],
    "ATO":   ["atos"],
    "BB":    ["societe bic"],
    "BVI":   ["bureau veritas"],
    "CGG":   ["viridien", "cgg"],
    "CO":    ["casino guichard", "groupe casino"],
    "COFA":  ["coface"],
    "COV":   ["covivio"],
    "CRI":   ["chargeurs"],
    "DBV":   ["dbv technologies"],
    "ELIOR": ["elior"],
    "ELIS":  ["elis"],
    "EQS":   ["equasens"],
    "ETL":   ["eutelsat"],
    "FDJ":   ["fdj", "francaise des jeux", "fdj united"],
    "FGR":   ["eiffage"],
    "FDR":   ["fnac darty", "fnac"],
    "GET":   ["getlink", "eurotunnel"],
    "GTT":   ["gaztransport", "gtt"],
    "IPN":   ["ipsen"],
    "IPS":   ["ipsos"],
    "JCQ":   ["jacquet metals"],
    "KOF":   ["kaufman broad", "kaufman et broad"],
    "LI":    ["klepierre"],
    "MMT":   ["metropole television", "groupe m6", "m6"],
    "NEX":   ["nexans"],
    "NK":    ["imerys"],
    "NXI":   ["nexity"],
    "ORP":   ["emeis", "orpea"],
    "RCO":   ["remy cointreau"],
    "RXL":   ["rexel"],
    # "ses" seul est le determinant possessif francais : voir
    # EXPRESSIONS_INTERDITES. On garde des formes qualifiees.
    "SESG":  ["ses sa", "ses satellites", "ses global", "ses astra"],
    "SK":    ["groupe seb"],
    "SOI":   ["soitec"],
    "SOP":   ["sopra steria", "sopra"],
    "SPIE":  ["spie"],
    "SW":    ["sodexo"],
    "TE":    ["technip energies", "technipfmc"],
    "TFI":   ["groupe tf1", "tf1"],
    "TRI":   ["trigano"],
    "UBI":   ["ubisoft"],
    "VCT":   ["vicat"],
    "VIRP":  ["virbac"],
    "VIV":   ["vivendi"],
    "VLA":   ["valneva"],
    "VRLA":  ["verallia"],
    "WLN":   ["worldline"],
    "ALD":   ["ayvens", "ald automotive"],
    "ALTA":  ["altarea"],
    "ATE":   ["alten"],
    "BEN":   ["beneteau"],
    "BIM":   ["biomerieux"],
    "BOL":   ["bollore"],
    "CDA":   ["compagnie des alpes"],
    "CLARI": ["clariane", "korian"],
    "DEC":   ["jcdecaux", "jc decaux"],
    "EDF":   ["edf", "electricite de france"],
    "ERA":   ["eramet"],
    "EXE":   ["exel industries"],
    "GFC":   ["gecina"],
    "ID":    ["ingenico"],
    "INF":   ["infotel"],
    "LOCAL": ["solocal"],
    "MEDCL": ["medincell"],
    "MERY":  ["mersen"],
    "NANO":  ["nanobiotix"],
    "OVH":   ["ovhcloud", "ovh groupe", "ovh"],
    "PLX":   ["plastic omnium", "opmobility"],
    "RUI":   ["rubis"],
    "SAVE":  ["savencia"],
    "SCR":   ["scor"],
    "SFPI":  ["sfpi"],
    "SOLB":  ["solvay"],
    "TKO":   ["tikehau"],
    "VK":    ["vallourec"],
    "XFAB":  ["x fab", "xfab"],
    "MAU":   ["maurel prom", "maurel et prom"],
    "LTA":   ["altamir"],
}


# ==========================================================================
# Expressions bannies de l'index
#
# Certains noms de societes sont aussi des mots courants. Ils ne peuvent
# pas etre simplement retires du dictionnaire ALIAS : l'index ajoute
# systematiquement le nom officiel de la valeur, qui les reintroduirait.
# Ce filtre s'applique donc a la construction de l'index, quelle que soit
# l'origine de l'expression.
#
# Constate sur des titres reels :
#
#   "Le groupe affiche un chiffre d'affaires total de 3,2 milliards"  -> TTE
#   "Un total de 12 analystes recommandent l'achat du titre"          -> TTE
#   "La societe a publie ses resultats trimestriels"                  -> SESG
#
# Arbitrage assume, le meme que pour les 13 valeurs sans alias : un
# signal manque ne coute rien, une valeur confondue coute de l'argent.
# TotalEnergies reste joignable par "totalenergies" et "total energies",
# SES par ses formes qualifiees.
# ==========================================================================

EXPRESSIONS_INTERDITES = {
    "total",      # TTE  — "un total de", "chiffre d'affaires total"
    "ses",        # SESG — determinant possessif francais
}


# ==========================================================================
# Index de recherche
# ==========================================================================

def _construire_index():
    """
    Construit la liste (expression normalisee -> ticker), triee par
    longueur decroissante.

    L'ordre compte : "credit agricole" doit etre teste avant "agricole",
    et "air liquide" avant "air", sinon une expression courte capture
    une depeche qui appartient a une autre valeur.

    Deux sources d'alias se combinent :
      - SBF 120 : alias verifies un par un (dictionnaire ALIAS ci-dessus)
      - reste de la zone euro : alias generes avec garde-fous
        (voir alias_auto.py — les noms ambigus y sont ecartes)
    """
    index = []
    vus = set()

    # 1. Valeurs francaises, alias curates
    for v in SBF120:
        ticker = v["ticker"]
        vus.add(ticker)
        formes = set(ALIAS.get(ticker, []))
        formes.add(normaliser(v["nom"]))
        for f in formes:
            f = normaliser(f)
            if len(f) >= 3 and f not in EXPRESSIONS_INTERDITES:
                index.append((f, ticker))

    # 2. Reste de la zone euro, alias generes avec garde-fous
    if _univers_elargi():
        try:
            from univers_global import UNIVERS
            from alias_auto import generer_alias

            autres = [v for v in UNIVERS if v["ticker"] not in vus]
            alias_generes, _ = generer_alias(autres)
            for ticker, formes in alias_generes.items():
                for f in formes:
                    if len(f) >= 3 and f not in EXPRESSIONS_INTERDITES:
                        index.append((f, ticker))
        except ImportError:
            pass

    index.sort(key=lambda x: -len(x[0]))
    return index


def _univers_elargi() -> bool:
    return _reglage("UNIVERS_ELARGI", False)


def _reglage(nom: str, defaut):
    """
    Lit un reglage de config sans creer de dependance a l'import.

    matching est importe par config (via sources) : un import global de
    config ici formerait un cycle. La lecture est donc differee.
    """
    try:
        import config
        return getattr(config, nom, defaut)
    except ImportError:
        return defaut


def _filtrer_non_evenements() -> bool:
    return _reglage("FILTRER_NON_EVENEMENTS", True)


def _exiger_evenement() -> bool:
    return _reglage("EXIGER_EVENEMENT", False)


INDEX = _construire_index()

# Motif pre-compile par expression, avec frontieres de mots.
# Evite que "total" se declenche dans "totalement", ou "ses" dans "ses actions".
MOTIFS = [(re.compile(rf"\b{re.escape(expr)}\b"), ticker) for expr, ticker in INDEX]


# ==========================================================================
# Bruit de flux : ce qui n'est pas une actualite
#
# Les requetes ciblees ramenent trois familles de contenu qui portent le
# nom d'une societe sans rien dire d'elle. Mesure sur le journal du
# 19/08/2026, sur 115 titres distincts rattaches a une valeur :
#
#   contenu genere ad-hoc-news.de ........ 22 (19%)
#   declarations de participation 13F .... 16 (14%)
#   pages de cotation Boursorama .........  3
#
#   1. CONTENU GENERE. "Aalberts stock holds steady as buyback underpins
#      valuation", "Randstad stock holds steady as Amsterdam shares trade
#      near EUR 38.50". Produit en continu, sans evenement. FinBERT les
#      classe "tres positif" a plus de 90% de confiance : le bot engagerait
#      une ligne entiere sur l'absence de nouvelle.
#
#   2. DECLARATIONS DE PARTICIPATION. "Commerzbank Aktiengesellschaft FI
#      Purchases Shares of 4,593 Intuit Inc. $INTU". Le declarant est cite
#      en tete, donc c'est LUI que le rattachement retient : dix titres de
#      ce type ont ete rattaches a Commerzbank sur la seule journee du 19,
#      alors qu'ils parlent d'Intuit, d'Amgen ou de Mondelez.
#
#   3. PAGES DE COTATION. "AIRBUS Cours Action AIR, Cotation Bourse
#      Euronext Paris". Ce n'est meme pas un article.
#
# Ces trois familles sont ecartees avant tout rattachement : c'est le
# filtre au meilleur rapport effet/risque du projet, puisqu'il ne retire
# aucune information — seulement ce qui n'en porte pas.
# ==========================================================================

MOTIFS_BRUIT = [
    # --- contenu genere automatiquement ---
    r"ad[\s\-]?hoc[\s\-]?news",

    # --- pages de cotation, pas des articles ---
    r"\bcours action\b",
    r"\bcotation bourse\b",

    # --- declarations de participation (13F, MarketBeat et clones) ---
    r"\bmarketbeat\b",
    r"\bpurchases? shares\b",
    r"\bbuys (?:new )?shares\b",
    # Le nom de la valeur declaree s'intercale souvent entre le nombre et
    # "shares" : "Sells 44,982 DCC Energy Shares".
    r"\b(?:acquires|sells|buys|purchases) [\d,]+ [\w\s.&'\-]{0,40}shares\b",
    r"\bshares (?:of|in) [\d,]+\b",
    r"\bshares (?:bought|sold|purchased|acquired) by\b",
    r"^[\d,]+ shares (?:in|of)\b",
    r"\b(?:raises|lowers|boosts|trims|reduces|increases|takes|has|sells)"
    r"(?: its| a| new)? (?:stock )?(?:position|stake|holdings) in\b",
    r"\bstock position in\b",
    r"\bholdings? in .{0,40}\bby\b",
    r"\b13f\b",
    # Le "cashtag" est la signature de ces agregateurs. On exige des
    # lettres, sinon "$70s" dans "trades in the high-$70s" declencherait.
    r"\$[A-Za-z]{2,5}\b",

    # Identifiant aleatoire en fin de titre, signature des fermes de
    # contenu : "Something Is Going Deeply Wrong In Housing Market Nokia
    # Stock (QpeugP39O7)". On exige une minuscule ET un chiffre, ce qui
    # epargne les codes legitimes en majuscules (ISIN, tickers).
    r"\((?=[A-Za-z0-9]{8,}\))(?=[A-Za-z0-9]*[a-z])(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9]+\)",
]

MOTIF_BRUIT = re.compile("|".join(MOTIFS_BRUIT), re.IGNORECASE)


def est_bruit(titre: str) -> bool:
    """
    Vrai si le titre releve d'un flux automatise plutot que d'une actualite.

    S'applique au titre BRUT, avant normalisation : la casse et le symbole
    dollar des cashtags ($NOK, $INTU) sont eux-memes des indices.
    """
    return bool(MOTIF_BRUIT.search(titre or ""))


# ==========================================================================
# Depeches sans valeur identifiable
# ==========================================================================

# Depeches macro / marche : aucune societe precise n'est concernee.
# Les ecarter evite d'analyser du bruit et de saturer la file.
PREFIXES_MACRO = (
    "cac 40", "sbf 120", "l europe", "les bourses", "wall street",
    "usa ", "chine", "japon", "inde", "hong kong", "royaume uni",
    "allemagne", "le bitcoin", "s p 500", "nasdaq", "dow jones",
    "les actions a suivre", "petrole", "l or ", "eurodollar",
    "marches", "bourse de paris", "la bourse de paris",
)

MOTS_MACRO = (
    "indicateur zew", "banque centrale", "bce ", "fed ", "reserve federale",
    "inflation", "taux directeur", "pib ", "chomage", "balance commerciale",
)


def est_macro(titre_normalise: str) -> bool:
    """Vrai si la depeche porte sur le marche en general, pas sur une societe."""
    for p in PREFIXES_MACRO:
        if titre_normalise.startswith(p):
            return True
    for m in MOTS_MACRO:
        if m in titre_normalise:
            return True
    return False


# ==========================================================================
# Pertinence financiere
#
# Une societe cotee genere beaucoup d'actualites sans rapport avec son
# cours. Constate en conditions reelles sur les requetes ciblees :
#
#   TF1  -> "Dr House - S08 E15", "Koh-Lanta va avoir sa quotidienne",
#           "Avant-premiere - Demain nous appartient"
#   FDJ  -> "Groupama-FDJ devoile sa liste de coureurs"  (equipe cycliste)
#
# Sans filtre, le bot achetait TF1 parce qu'une serie revient a l'antenne.
# Une depeche doit donc contenir du vocabulaire financier pour etre retenue.
# ==========================================================================

VOCABULAIRE_FINANCIER = (
    # marche et valorisation
    "bourse", "boursier", "boursiere", "action", "actions", "titre", "titres",
    "cours", "cotation", "cote", "cotee", "capitalisation", "valorisation",
    "indice", "cac", "sbf", "euronext", "seance",
    # analystes
    "analyste", "analystes", "objectif de cours", "recommandation",
    "surpondere", "sous pondere", "acheter", "vendre", "conserver",
    "surperformance", "sousperformance", "notation", "note", "degrade",
    "releve", "abaisse", "relevement", "abaissement", "consensus",
    # resultats
    "resultat", "resultats", "chiffre d affaires", "benefice", "benefices",
    "perte", "pertes", "marge", "marges", "ebitda", "ebit", "rentabilite",
    "trimestre", "trimestriel", "semestre", "semestriel", "annuel",
    "previsions", "perspectives", "objectifs", "guidance", "avertissement",
    # operations financieres
    "dividende", "rachat", "acquisition", "fusion", "opa", "ope", "cession",
    "augmentation de capital", "introduction en bourse", "scission",
    "participation", "actionnaire", "actionnariat", "investisseur",
    "emprunt", "obligation", "dette", "refinancement", "notation financiere",
    # mouvements de cours
    "hausse", "baisse", "recule", "progresse", "grimpe", "chute", "bondit",
    "plonge", "rebond", "correction", "volatilite", "support", "resistance",
    # evenements d'entreprise a portee financiere
    "contrat", "commande", "carnet de commandes", "partenariat",
    "restructuration", "plan social", "suppression de postes", "usine",
    "investissement", "expansion", "rappel", "amende", "sanction",
    "enquete", "litige", "proces", "autorisation", "homologation",
    "approbation", "brevet", "essai clinique", "fda", "ema",
    "profit", "croissance", "declin", "redressement",
    # performance commerciale et industrielle : sans vocabulaire boursier
    # explicite, ces sujets deplacent pourtant les cours
    "ventes", "livraison", "livraisons", "production", "immatriculations",
    "part de marche", "parts de marche", "domine", "leader", "concurrent",
    "concurrence", "usine", "capacite", "premier vol", "mise en service",
    "certification", "homologue", "penurie", "greve", "fermeture",
    # Formes conjuguees et pluriels : la recherche se fait sur des mots
    # entiers, donc "rappelle" n'est pas couvert par "rappel".
    "rappelle", "rappellent", "rappels", "annonce", "annoncent",
    "publie", "publient", "confirme", "confirment",
    "revise", "revisent", "releve", "relevent", "abaisse", "abaissent",
    "signe", "signent", "acquiert", "cede", "cedent", "investit",
    "supprime", "supprimern", "licencie", "recrute", "embauche",
    "progression", "reculs", "chutes", "bondissent", "grimpent",
    "vend", "vendent", "achete", "achetent", "rachete", "rachetent",

    # --- Anglais : la presse financiere internationale couvre les
    #     valeurs europeennes, et c'est notre source principale hors
    #     France (voir sources.py) ---
    "stock", "stocks", "shares", "shareholder", "share price", "equity",
    "market cap", "listed", "trading", "trader", "investor", "investors",
    "analyst", "analysts", "rating", "upgrade", "downgrade", "downgrades",
    "price target", "target price", "outperform", "underperform",
    "overweight", "underweight", "buy rating", "sell rating", "hold rating",
    "earnings", "revenue", "revenues", "profit", "profits", "loss", "losses",
    "margin", "margins", "guidance", "outlook", "forecast", "quarterly",
    "quarter", "full year", "half year", "results", "beat", "miss",
    "dividend", "buyback", "acquisition", "merger", "takeover", "bid",
    "stake", "divestment", "spin off", "ipo", "capital increase",
    "debt", "bond", "refinancing", "credit rating",
    "surge", "surges", "plunge", "plunges", "rally", "slump", "tumble",
    "gains", "falls", "rises", "drops", "jumps", "soars",
    "contract", "order", "orders", "deal", "partnership", "restructuring",
    "layoffs", "job cuts", "plant", "output", "deliveries", "sales",
    "market share", "recall", "fine", "probe", "lawsuit", "settlement",
    "approval", "patent", "clinical trial",
)

# Univers sans rapport avec la valeur boursiere.
# Un seul de ces termes suffit a ecarter la depeche : les grilles de
# programmes et les resultats sportifs n'ont aucun contenu financier.
VOCABULAIRE_EXCLU = (
    # television et divertissement
    "serie", "saison", "episode", "diffusion", "diffuse", "audience",
    "telespectateur", "emission", "programme tv", "avant premiere",
    "replay", "streaming", "film", "telefilm", "documentaire", "casting",
    "acteur", "actrice", "presentateur", "animateur", "candidat",
    "koh lanta", "danse avec les stars", "the voice", "star academy",
    "telefoot", "quotidienne", "prime time", "feuilleton",
    # sport
    "coureur", "cycliste", "peloton", "etape", "maillot", "tour de france",
    "championnat", "match", "equipe cycliste", "footballeur", "joueur",
    "entraineur", "victoire", "defaite", "podium", "classement general",
    # faits divers
    "condamne", "juge pour", "stupefiants", "agression", "accident de la route",

    # --- Anglais ---
    "season", "episode", "tv show", "series premiere", "broadcast",
    "streaming service", "movie", "film review", "trailer", "cast",
    "actor", "actress", "singer", "album", "concert", "festival lineup",
    "football", "soccer", "cycling", "rider", "tour de france",
    "championship", "tournament", "match preview", "kick off",
    "sponsorship deal announced", "jersey", "team lineup",
    "recipe", "restaurant review", "travel guide",
)


# Les deux vocabulaires sont compiles en motifs a frontieres de mots.
#
# La comparaison par simple sous-chaine produit des faux negatifs
# silencieux : "forecasts" contient "cast", "season" contient "sea",
# "marges" contient "marge". Un titre parfaitement financier se
# retrouvait alors exclu, sans aucune trace dans les logs.
def _compiler(mots, pluriel: bool = False) -> re.Pattern:
    tries = sorted(set(mots), key=len, reverse=True)
    suffixe = r"s?\b" if pluriel else r"\b"
    return re.compile(r"\b(?:" + "|".join(re.escape(m) for m in tries) + r")" + suffixe)


MOTIF_FINANCIER = _compiler(VOCABULAIRE_FINANCIER)

# Le motif d'exclusion tolere le pluriel : "coureurs" doit etre exclu
# aussi bien que "coureur". Sur-exclure est sans danger — on perd au
# pire un signal — alors que sous-exclure fait trader du bruit.
MOTIF_EXCLU = _compiler(VOCABULAIRE_EXCLU, pluriel=True)


# ==========================================================================
# Depeches descriptives : le mouvement a deja eu lieu
#
# Distinction essentielle, mise en evidence par les donnees reelles.
# Deux familles de depeches financieres coexistent :
#
#   CAUSALES — une information nouvelle, susceptible de faire bouger
#   le cours : "Adyen releve ses perspectives 2026", "Sanofi obtient
#   l'approbation de la FDA", "avertissement sur resultats".
#
#   DESCRIPTIVES — le compte rendu d'un mouvement deja survenu :
#   "Nokia shares slide 3.6%", "UniCredit stock edges lower",
#   "l'action recule apres...". Au moment ou la depeche parait, le
#   mouvement est fait et le cours l'a integre.
#
# Acheter sur une depeche descriptive, c'est courir apres le mouvement.
# Sur des seuils de +/-3%, une depeche annoncant deja -3.6% signifie que
# le stop loss serait franchi a l'entree.
#
# Ces depeches ne sont pas inutiles — elles confirment une tendance —
# mais elles ne doivent pas etre traitees comme une information nouvelle.
# ==========================================================================

DESCRIPTIF = (
    # francais
    "action recule", "action progresse", "action chute", "action bondit",
    "action grimpe", "action plonge", "action gagne", "action perd",
    "titre recule", "titre progresse", "titre chute", "titre bondit",
    "recule de", "progresse de", "chute de", "bondit de", "grimpe de",
    "plonge de", "gagne pres de", "perd pres de", "cede pres de",
    "en hausse de", "en baisse de", "en repli de", "en recul de",
    "cloture en hausse", "cloture en baisse", "finit en hausse",
    "finit en baisse", "termine en hausse", "termine en baisse",
    # anglais
    "shares slide", "shares slip", "shares fall", "shares drop",
    "shares rise", "shares gain", "shares jump", "shares surge",
    "shares climb", "shares tumble", "shares plunge", "shares sink",
    "stock slides", "stock slips", "stock falls", "stock drops",
    "stock rises", "stock gains", "stock jumps", "stock surges",
    "stock climbs", "stock tumbles", "stock plunges", "stock sinks",
    "stock edges lower", "stock edges higher", "shares edge lower",
    "shares edge higher", "stock lifts", "shares lift",
    "closed higher", "closed lower", "ends higher", "ends lower",
    "in premarket", "premarket trading", "after hours trading",
)

MOTIF_DESCRIPTIF = re.compile(
    r"\b(?:" + "|".join(re.escape(m) for m in
                        sorted(DESCRIPTIF, key=len, reverse=True)) + r")")


def est_descriptif(titre_normalise: str) -> bool:
    """
    Vrai si la depeche decrit un mouvement de cours deja survenu,
    plutot que d'apporter une information nouvelle.
    """
    return bool(MOTIF_DESCRIPTIF.search(titre_normalise))


# ==========================================================================
# Non-evenements : la depeche dit que rien ne s'est passe
#
# Famille distincte des descriptives. Une descriptive rend compte d'un
# mouvement reel ("Nokia shares slide 3.6%") : l'information existe, elle
# est simplement deja dans les cours. Un non-evenement, lui, ne rapporte
# rien du tout — le titre constate que la valeur n'a pas bouge.
#
# Mesure sur le journal du 19/08 : sept des vingt-deux ordres d'achat qui
# seraient partis reposaient sur ces formulations.
#
#   ENG   93%  "Enagas stock holds steady as income outlook remains anchored"
#   HEN3  91%  "Henkel stock holds steady as 2026 guidance backs adhesives"
#   PIRC  94%  "Pirelli stock holds steady as sponsorship and analyst view"
#   DIA   94%  "DiaSorin stock holds above EUR 73 as valuation tracks consensus"
#   ZAL   93%  "Zalando stock holds above EUR 22 as investors digest earnings"
#
# FinBERT les classe "tres positif" a plus de 90% de confiance : il mesure
# une polarite lexicale, pas la presence d'un evenement. C'est la limite
# du modele, et elle ne se corrige pas en montant un seuil — "holds
# steady" restera lexicalement positif quel que soit le reglage.
#
# Le filtre porte donc sur la forme du titre, pas sur le score.
# ==========================================================================

NON_EVENEMENTS = (
    # --- anglais : la valeur ne bouge pas ---
    "holds steady", "holds firm", "holds strong", "holds flat",
    "holds above", "holds below", "holds near", "holds around",
    "holds gains", "holds losses", "holds ground", "holds high valuation",
    "holds in the low", "holds in the high", "holds its ground",
    "trades around", "trades near", "trades close to", "trades flat",
    "trades in a tight range", "trades in a narrow range",
    "trades in the low", "trades in the high", "trades sideways",
    "steadies", "stabilizes", "stabilises", "holds up",
    "hovers near", "hovers below", "hovers above", "hovers around",
    "little changed", "broadly flat", "range bound", "rangebound",
    "leans on consensus", "tracks consensus", "in line with consensus",
    "valuation stays", "stays rich", "remains anchored",
    # --- francais ---
    "reste stable", "demeure stable", "peu de changement",
    "sans grand changement", "evolue peu", "quasi stable",
    "se maintient", "fait du surplace", "consolide autour",
    "dans un marche calme", "sans tendance",
)

MOTIF_NON_EVENEMENT = re.compile(
    r"\b(?:" + "|".join(re.escape(m) for m in
                        sorted(NON_EVENEMENTS, key=len, reverse=True)) + r")")


def est_non_evenement(titre_normalise: str) -> bool:
    """
    Vrai si le titre constate une absence de mouvement.

    Ces depeches ne portent aucune information exploitable : au mieux
    elles font perdre les frais d'un aller-retour, au pire elles occupent
    une ligne que le signal suivant ne pourra plus prendre.
    """
    return bool(MOTIF_NON_EVENEMENT.search(titre_normalise))


# ==========================================================================
# Porte de materialite : un evenement identifiable est-il annonce ?
#
# est_financier() se contente d'exiger du vocabulaire boursier — or
# "valuation", "outlook" ou "investors" apparaissent aussi bien dans une
# annonce de resultats que dans un remplissage sans contenu.
#
# Cette porte est plus exigeante : elle demande un FAIT — un contrat
# signe, des objectifs revises, une approbation obtenue, une operation
# annoncee, une recommandation changee.
#
# Activee par config.EXIGER_EVENEMENT. Le filtre est volontairement
# separe et desactivable : c'est le plus selectif du projet, et il ne
# doit etre durci qu'au vu des rendements a terme mesures (voir
# journal.py), pas au jugé.
# ==========================================================================

VOCABULAIRE_EVENEMENT = (
    # --- resultats et previsions ---
    "resultats", "resultat annuel", "resultat semestriel", "chiffre d affaires",
    "benefice", "benefices", "perte nette", "marge operationnelle",
    "previsions", "perspectives", "objectifs annuels",
    "avertissement", "profit warning", "revise", "revision", "relevement",
    "abaissement", "publie ses resultats", "publication des resultats",
    "earnings", "revenue", "revenues", "profit", "loss",
    "outlook raised", "outlook cut", "raised outlook", "higher outlook",
    "raises guidance", "cuts guidance", "lifts guidance", "lowers guidance",
    "upgraded guidance", "guidance raised", "guidance cut",
    "beats", "beat expectations", "misses", "missed expectations",
    "quarterly results", "half year results", "full year results",
    "trading update", "profit rises", "profit falls", "sales rise",
    "sales fall", "q1", "q2", "q3", "q4", "h1", "h2",
    # --- operations financieres ---
    "acquisition", "acquiert", "rachat", "rachete", "fusion", "opa", "ope",
    "cession", "cede", "scission", "introduction en bourse",
    "augmentation de capital", "dividende", "programme de rachat",
    "merger", "takeover", "acquires", "acquired", "to buy", "buyout",
    "bid", "stake sale", "divestment", "spin off", "ipo", "buyback",
    "dividend", "capital increase", "rights issue",
    # --- activite industrielle et commerciale ---
    "contrat", "commande", "remporte", "carnet de commandes", "partenariat",
    "accord", "signe", "usine", "investissement", "investit", "rappelle",
    "rappel", "restructuration", "plan social", "suppression de postes",
    "contract", "order", "wins", "won", "awarded", "deal", "partnership",
    "agreement", "signs", "plant", "investment", "invests", "recall",
    "layoffs", "job cuts", "restructuring", "launches", "launch",
    "sale", "sells", "sold", "disposal", "million euro", "billion euro",
    "rentabilite", "redressement", "se redresse",
    # --- reglementaire, juridique, clinique ---
    "approbation", "autorisation", "homologation", "fda", "ema",
    "essai clinique", "brevet", "amende", "sanction", "enquete", "litige",
    "proces", "condamnation",
    "approval", "approved", "authorisation", "clinical trial", "phase 3",
    "phase iii", "patent", "fine", "probe", "lawsuit", "settlement",
    "investigation", "ruling",
    # --- analystes : un changement d'avis est un evenement ---
    "objectif de cours", "recommandation", "degrade", "declasse", "releve",
    "abaisse", "surpondere", "sous pondere", "initie la couverture",
    "upgrade", "upgrades", "downgrade", "downgrades", "price target",
    "target price", "raises pt", "boosts pt", "cuts pt", "initiates coverage",
    "buy rating", "sell rating", "hold rating", "rating cut", "rating raised",
    "outperform", "underperform", "overweight", "underweight",
    # --- gouvernance ---
    "directeur general", "president du directoire", "demission", "nomme",
    "nomination", "ceo", "cfo", "chairman", "resigns", "steps down",
    "appoints", "named",
)

MOTIF_EVENEMENT = _compiler(VOCABULAIRE_EVENEMENT)


def porte_un_evenement(titre_normalise: str) -> bool:
    """Vrai si le titre annonce un fait, et pas seulement un sujet boursier."""
    return bool(MOTIF_EVENEMENT.search(titre_normalise))


def est_financier(titre_normalise: str) -> bool:
    """
    Vrai si la depeche a une portee financiere plausible.

    On applique d'abord les exclusions (plus discriminantes), puis on
    exige au moins un terme financier. Une depeche qui ne parle ni de
    cours, ni de resultats, ni d'operation ne peut pas justifier un ordre.
    """
    if MOTIF_EXCLU.search(titre_normalise):
        return False
    return bool(MOTIF_FINANCIER.search(titre_normalise))


# ==========================================================================
# Fonction principale
# ==========================================================================

def rattacher(titre: str, resume: str = "") -> tuple[str | None, str]:
    """
    Determine a quelle valeur se rapporte une depeche.

    Retourne (ticker, motif) ou (None, raison du rejet).

    Le motif "titre descriptif" signale une depeche qui rend compte d'un
    mouvement de cours deja survenu : l'appelant peut alors decider de
    l'ignorer, ou de la traiter avec une exposition reduite.

    Le titre prime sur le resume : une depeche titrant sur une societe
    la concerne vraiment, alors qu'un nom cite dans le corps peut n'etre
    qu'une comparaison ("comme Renault l'an dernier").
    """
    t_norm = normaliser(titre)

    if not t_norm:
        return None, "titre vide"

    # 0. Flux automatises : contenu genere, declarations de participation,
    #    pages de cotation. Ecartes avant tout rattachement — ils citent
    #    une societe sans rien en dire, et le declarant y precede souvent
    #    le veritable sujet (voir MOTIFS_BRUIT).
    if est_bruit(titre):
        return None, "bruit de flux"

    # 1. Le titre porte-t-il sur une societe precise ?
    ticker = _valeur_principale(t_norm)
    if ticker:
        # La societe est bien citee, mais le sujet est-il financier ?
        # Une grille de programmes TF1 cite TF1 sans rien dire du titre.
        if est_financier(t_norm):
            # Le titre constate-t-il justement qu'il ne s'est rien passe ?
            # Un titre peut adopter la forme du non-evenement tout en
            # annoncant un fait : "ABN AMRO stock holds firm after Q2
            # profit rises". La porte de materialite tranche alors.
            if (_filtrer_non_evenements()
                    and est_non_evenement(t_norm)
                    and not porte_un_evenement(t_norm)):
                return None, "sans evenement"
            # Porte de materialite : exiger un fait, pas seulement du
            # vocabulaire boursier. Desactivable (voir EXIGER_EVENEMENT).
            if _exiger_evenement() and not porte_un_evenement(t_norm):
                return None, "sans evenement"
            if est_descriptif(t_norm):
                return ticker, "titre descriptif"
            return ticker, "titre"
        # Le resume peut porter le contexte financier absent du titre
        if resume and est_financier(normaliser(resume)):
            return ticker, "titre+resume"
        return None, "hors sujet financier"

    # 2. Depeche macro connue -> rejet explicite
    if est_macro(t_norm):
        return None, "depeche macro"

    # 3. En dernier recours, chercher dans le resume
    if resume:
        r_norm = normaliser(resume)
        ticker = _valeur_principale(r_norm)
        if ticker:
            if est_financier(r_norm) or est_financier(t_norm):
                return ticker, "resume"
            return None, "hors sujet financier"

    return None, "aucune valeur reconnue"


# ==========================================================================
# Societe citee comme source plutot que comme sujet
#
# La convention journalistique place le sujet en tete — sauf dans les
# depeches d'analystes, ou c'est la banque qui ouvre la phrase. Or
# Deutsche Bank, Commerzbank, ING, BNP, Societe Generale, UniCredit et
# Barclays font partie de l'univers et commentent quotidiennement les
# autres valeurs.
#
#   "Safestore, Shurgard fall as Deutsche Bank flags tougher conditions"
#       -> rattache a DBK, sentiment tres negatif a 96%
#       -> avec le short active, le bot vendrait Deutsche Bank a decouvert
#          sur une depeche qui parle de Safestore.
#
# Deux indices distinguent la source du sujet :
#
#   1. la mention est introduite par "as", "selon", "according to",
#      "par", "d'apres" — elle apporte alors le contexte, pas le sujet ;
#   2. elle est immediatement suivie d'un verbe d'analyste sans ambiguite.
#
# "raises" et "cuts" seuls ne suffisent pas : "Sanofi raises guidance"
# designe bien Sanofi. On n'ecarte donc que sur les verbes propres a
# l'analyse externe, ou quand le verbe porte sur un objectif de cours.
# ==========================================================================

_INTRODUCTEURS = re.compile(
    r"\b(?:as|selon|according to|par|d apres|apres que|dit|says|said|chez)\s+$")

_VERBES_ANALYSTE = re.compile(
    r"^\s*(?:"
    r"upgrades?|downgrades?|initiates?|reiterates?|resumes? coverage|"
    r"starts? coverage|flags?|warns?|sees?|names?|"
    r"abaisse sa recommandation|releve sa recommandation|"
    r"degrade|declasse|reitere|initie|"
    r"(?:raises?|cuts?|lowers?|boosts?|trims?|lifts?|hikes?)\s+"
    r"(?:its\s+)?(?:price target|target price|pt|rating|recommendation|"
    r"estimates?|forecasts?)"
    r")\b")


# La normalisation supprime les accents : "declasse" et "declasse" (participe
# passe) deviennent identiques. "Scor declasse a vendre par UBS" se lit alors
# comme "Scor declasse quelqu'un", et SCOR passait pour l'analyste.
#
# La voix passive se reconnait a l'agent introduit ensuite : "par" en
# francais, "by" en anglais. Sa presence retablit le sujet.
_AGENT_PASSIF = re.compile(r"\b(?:par|by)\b")

# Commentaire de marche emis par une banque de l'univers.
#
#   "Deutsche Bank says equity positioning fell but stays overweight"
#       -> rattache a DBK, sentiment tres negatif a 96%
#
# Ce titre ne parle pas de Deutsche Bank : ses strategistes commentent le
# positionnement du marche. Rattache a DBK, il ferait vendre la banque a
# decouvert sur une note de conjoncture.
#
# On ne peut pas simplement ajouter "says" aux verbes d'analyste : dans
# "Nokia says revenue will rise", Nokia EST le sujet. Le discriminant
# n'est pas le verbe mais ce dont il est question — un agregat de marche
# et non la societe elle-meme.
_VERBE_DECLARATIF = re.compile(
    r"^\s*(?:says?|said|sees?|expects?|estime|juge|anticipe|considere)\b")

_SUJET_DE_MARCHE = re.compile(
    r"\b(?:equity positioning|positioning|asset allocation|"
    r"overweight equities|underweight equities|market outlook|"
    r"investor sentiment|risk appetite|fund flows|"
    r"les marches|le marche|equities|bond market|credit market|"
    r"allocation d actifs|positionnement)\b")


def _est_source(texte: str, debut: int, fin: int) -> bool:
    """La mention situee entre `debut` et `fin` est-elle une source citee ?"""
    avant = texte[max(0, debut - 30):debut]
    if _INTRODUCTEURS.search(avant):
        return True

    suite = texte[fin:fin + 60]

    # Verbe declaratif suivi d'un sujet de marche : la societe commente,
    # elle n'est pas le sujet (voir _SUJET_DE_MARCHE).
    if _VERBE_DECLARATIF.match(suite) and _SUJET_DE_MARCHE.search(texte):
        return True

    m = _VERBES_ANALYSTE.match(suite)
    if m is None:
        return False
    # Verbe d'analyste, mais a la voix passive : la mention est le sujet.
    return not _AGENT_PASSIF.search(suite[m.end():m.end() + 30])


def _valeur_principale(texte_normalise: str) -> str | None:
    """
    Identifie la valeur sur laquelle porte reellement la depeche.

    Un titre peut citer plusieurs societes : "Nokia wins 5G contract with
    Deutsche Telekom" concerne Nokia, pas Deutsche Telekom. La convention
    journalistique place le sujet en tete, on retient donc la mention la
    plus precoce.

    A position egale, l'expression la plus longue l'emporte : cela evite
    que "agricole" prime sur "credit agricole".

    Les societes citees comme source — l'analyste qui commente — sont
    ecartees (voir _est_source). Si elles sont les seules reconnues, la
    depeche n'est rattachee a rien : "Safestore, Shurgard fall as Deutsche
    Bank flags tougher conditions" ne parle pas de Deutsche Bank, et la
    tracer sur DBK serait pire que de la perdre.
    """
    principales, sources = [], []
    for motif, ticker in MOTIFS:
        m = motif.search(texte_normalise)
        if m is None:
            continue
        cle = (m.start(), -(m.end() - m.start()))
        if _est_source(texte_normalise, m.start(), m.end()):
            sources.append((cle, ticker))
        else:
            principales.append((cle, ticker))

    if principales:
        return min(principales)[1]
    return None


def toutes_les_valeurs(titre: str) -> list[str]:
    """
    Liste toutes les valeurs citees dans un titre.

    Utile pour les depeches du type "Les actions a suivre : Stellantis,
    Hermes, Groupe ADP", qui concernent plusieurs societes a la fois.
    """
    t_norm = normaliser(titre)
    trouves = []
    for motif, ticker in MOTIFS:
        if motif.search(t_norm) and ticker not in trouves:
            trouves.append(ticker)
    return trouves


if __name__ == "__main__":
    # Titres reellement observes sur les flux, le 18 aout 2026
    exemples = [
        "Hermès: RBC Abaisse son objectif de cours à 1700 euros",
        "Scor déclassé à \"vendre\" par UBS, l'objectif de cours réduit à 32,50 euros",
        "Stellantis rappelle près d'un million de véhicules dans le monde",
        "ADP intègre Nagpur et annonce un trafic groupe proche de 37 millions",
        "Eutelsat: cassure du support à 2,09 euros, pression vendeuse",
        "RBC abaisse sa recommandation sur Hermès, dont la croissance n'impressionne plus",
        "Les actions à suivre mardi: Stellantis, Hermès, Groupe ADP",
        "CAC 40: La Bourse de Paris en léger recul, inquiète des tensions",
        "L'Europe se replie face aux tensions persistantes au Moyen-Orient",
        "L'indicateur ZEW en Allemagne progresse pour le 4e mois de suite",
        "Le bitcoin s'apprécie malgré les tensions sur les taux",
        "TotalEnergies signe un accord majeur au Mozambique",
        "Air Liquide investit 300 millions dans l'hydrogène vert",
        "Alstom : redressement touché mais pas coulé",
        "Sanofi obtient l'approbation de la FDA pour son traitement",
        "ATOS : La rentabilité se redresse, le grand défi reste la croissance",
        "SOITEC SILICON : Les voyants repassent au vert grâce à l'IA",
    ]

    print(f"\nIndex : {len(MOTIFS)} expressions pour {len(SBF120)} valeurs\n")
    print(f"{'Ticker':<8}{'Via':<10}Titre")
    print("-" * 92)
    rattaches = 0
    for ex in exemples:
        ticker, motif = rattacher(ex)
        if ticker:
            rattaches += 1
            print(f"{ticker:<8}{motif:<10}{ex[:68]}")
        else:
            print(f"{'--':<8}{motif:<10}{ex[:68]}")

    print("-" * 92)
    print(f"\nRattachees : {rattaches}/{len(exemples)}")

    multi = "Les actions à suivre mardi: Stellantis, Hermès, Groupe ADP"
    print(f"\nDepeche multi-valeurs :")
    print(f"  {multi}")
    print(f"  -> {toutes_les_valeurs(multi)}")
    print()
