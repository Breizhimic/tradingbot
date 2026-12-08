"""
Construction de la liste des sources d'actualites.

Le probleme constate : les fils generalistes parlent surtout d'indices
et de macro-economie. Sur 33 depeches d'un flux, 18 etaient des depeches
marche sans societe nommee. Or le bot ne peut trader que sur une valeur
identifiee.

D'ou deux familles de sources :

  1. Fils generalistes — bonne fraicheur, faible rendement nominatif.

  2. Requetes ciblees par societe — on demande explicitement les
     actualites de chaque valeur du SBF 120. Le rendement nominatif
     est de 100% par construction.

La seconde famille change l'ordre de grandeur : au lieu d'esperer qu'un
fil generaliste mentionne une valeur, on interroge les 120 valeurs.

Pour rester courtois envers les serveurs, ces requetes sont regroupees
par lots et interrogees en rotation : quelques lots par cycle, l'univers
complet couvert en quelques minutes.
"""

import urllib.parse

from sbf120 import SBF120
from matching import ALIAS


# ==========================================================================
# 1. Fils generalistes
# ==========================================================================

# Le champ "periode" fixe le delai minimum entre deux lectures d'une source,
# en secondes. Relire toutes les minutes un journal qui publie trois fois
# par jour est inutile et discourtois : autant concentrer la frequence
# sur les fils qui bougent reellement.

FLUX_GENERALISTES = [
    # --- Fils d'actualite boursiere : plusieurs publications par heure ---
    {"nom": "ABC Bourse", "periode": 60,
     "url": "https://www.abcbourse.com/rss/displaynewsrss"},

    {"nom": "TradingSat", "periode": 60,
     "url": "https://www.tradingsat.com/rssbourse.xml"},

    # --- Presse generaliste : quelques publications par jour ---
    {"nom": "Le Monde Bourse", "periode": 900,
     "url": "https://www.lemonde.fr/bourse/rss_full.xml"},

    {"nom": "France Info Bourse", "periode": 600,
     "url": "https://www.franceinfo.fr/economie/bourse/marches.rss"},

    {"nom": "Le Figaro Bourse", "periode": 900,
     "url": "https://www.lefigaro.fr/rss/figaro_bourse.xml"},

    {"nom": "Liberation Marches", "periode": 900,
     "url": "https://www.liberation.fr/arc/outboundfeeds/rss/tags_slug/"
            "marches-financiers/?outputType=xml"},

    {"nom": "L'Opinion Bourse", "periode": 900,
     "url": "https://www.lopinion.fr/theme/bourse.rss"},

    {"nom": "France 24 Bourses", "periode": 900,
     "url": "https://www.france24.com/fr/tag/bourses/rss"},

    # --- Analyses de fond : quelques publications par semaine, mais
    #     presque toujours centrees sur une societe nommee ---
    {"nom": "ABC Analyses", "periode": 1800,
     "url": "https://www.abcbourse.com/rss/lastanalysisrss"},

    # ABC Chroniques retire : le flux renvoie du XML invalide
    # ("not well-formed", ligne 21). A reactiver si la source est corrigee.

    # --- AMF ---
    #
    # ATTENTION : contrairement a ce que le nom suggere, ces flux ne
    # portent PAS l'information reglementee des societes cotees. Verifie
    # le 24/08/2026 sur 400 depeches : zero rattachee a une valeur de
    # l'univers. Le contenu est la communication du regulateur —
    # pedagogie pour les epargnants, mises a jour de doctrine, mises en
    # garde contre des acteurs non autorises, sanctions de conseillers
    # en investissement et de societes de gestion.
    #
    #   "L'AMF appelle l'attention des epargnants sur les arnaques..."
    #   "La Commission des sanctions sanctionne un conseiller..."
    #
    # Conserves a basse frequence : une sanction visant un emetteur cote
    # serait un signal reel, mais c'est rare. Ne pas les inscrire dans
    # SIGNAL_UNIQUE_SOURCES — ce serait bloquer tous les signaux uniques.
    #
    # L'information reglementee des emetteurs passe par d'autres canaux
    # (Actusnews, Business Wire, les fils "communiques" des societes).
    {"nom": "AMF Communiques", "periode": 3600,
     "url": "https://www.amf-france.org/fr/flux-rss/display/21"},

    {"nom": "AMF Decisions", "periode": 3600,
     "url": "https://www.amf-france.org/fr/flux-rss/display/23"},

    # --- Presse financiere anglophone ---
    # Indispensable des lors que l'univers depasse la France : la presse
    # francaise ne couvre pas SAP, ASML, Iberdrola ou Enel au quotidien,
    # alors que la presse anglophone suit toutes les grandes europeennes.
    {"nom": "Investing Europe", "periode": 300,
     "url": "https://www.investing.com/rss/news_25.rss"},

    {"nom": "Investing Stocks", "periode": 300,
     "url": "https://www.investing.com/rss/stock_Indices.rss"},

    {"nom": "Yahoo Finance", "periode": 300,
     "url": "https://finance.yahoo.com/news/rssindex"},

    {"nom": "MarketWatch", "periode": 600,
     "url": "https://feeds.content.dowjones.io/public/rss/mw_topstories"},

    {"nom": "CNBC World", "periode": 600,
     "url": "https://search.cnbc.com/rs/search/combinedcms/view.xml"
            "?partnerId=wrss01&id=100727362"},

    {"nom": "Euronews Business", "periode": 900,
     "url": "https://www.euronews.com/rss?level=theme&name=business"},
]


# ==========================================================================
# 2. Requetes ciblees par societe
# ==========================================================================

GOOGLE_NEWS = "https://news.google.com/rss/search"

# Etendre l'univers au-dela du SBF 120 (voir europe.py)
UNIVERS_ELARGI = True

# Nombre de societes par requete.
# Trop peu : beaucoup de requetes. Trop : URL trop longue et resultats dilues.
TAILLE_LOT = 8

# Fenetre temporelle demandee a Google. "1d" limite au dernier jour,
# ce qui evite de recevoir des archives a chaque interrogation.
FENETRE = "1d"

# Contexte impose a chaque requete ciblee.
#
# Sans lui, une recherche sur le nom d'une societe ramene toute son
# actualite : programmes televises pour TF1, equipe cycliste pour FDJ,
# faits divers, communication institutionnelle. Aucun de ces sujets
# ne justifie un ordre de bourse.
CONTEXTE_FINANCIER = (
    "(bourse OR action OR analyste OR resultats OR "
    '"objectif de cours" OR dividende OR benefice)'
)


def _nom_recherche(valeur: dict) -> str:
    """
    Choisit la forme du nom la plus discriminante pour une recherche.

    On prefere le premier alias, generalement le nom usuel de presse
    ("totalenergies" plutot que "TotalEnergies SE"). Les noms trop
    courts ou trop communs sont ecartes : une recherche sur "Orange"
    ou "Total" ramenerait surtout du bruit.
    """
    ticker = valeur["ticker"]
    alias = ALIAS.get(ticker, [])
    nom = alias[0] if alias else valeur["nom"].lower()

    # Formes ambigues : on ajoute un qualificatif pour lever le doute
    AMBIGUS = {
        "orange": "Orange telecom",
        "total": "TotalEnergies",
        "accor": "Accor hotels",
        "casino guichard": "Casino Guichard",
        "ses": "SES satellites",
        "elis": "Elis groupe",
        "seb": "Groupe SEB",
        "bic": "Societe BIC",
        "alten": "Alten groupe",
        "rubis": "Rubis groupe",
        "solvay": "Solvay chimie",
        "atos": "Atos SE",
        # valeurs europeennes au nom trop commun
        "hera": "Hera SpA",
        "terna": "Terna SpA",
        "puma": "Puma SE",
        "rational": "Rational AG",
        "continental": "Continental AG",
        "orion": "Orion Oyj",
        "elisa": "Elisa Oyj",
        "kone": "Kone Oyj",
        "sampo": "Sampo Oyj",
        "barco": "Barco NV",
        "leonardo": "Leonardo SpA",
        "generali": "Assicurazioni Generali",
        "signify": "Signify NV",
        "nos": "NOS SGPS",
        "verbund": "Verbund AG",
        "sonae": "Sonae SGPS",
        "indra": "Indra Sistemas",
        "merlin": "Merlin Properties",
        "colonial": "Inmobiliaria Colonial",
        "aena": "Aena SME",
        "exor": "Exor NV",
        "nexi": "Nexi SpA",
        "snam": "Snam SpA",
        "erg": "ERG SpA",
        "kpn": "Koninklijke KPN",
        "imcd": "IMCD NV",
    }
    return AMBIGUS.get(nom, valeur["nom"])


# Version anglaise du contexte financier, pour les valeurs non francaises
CONTEXTE_FINANCIER_EN = (
    "(stock OR shares OR earnings OR analyst OR "
    '"price target" OR dividend OR results)'
)


def _requetes_pour(valeurs, langue: str, prefixe: str,
                   taille_lot=TAILLE_LOT) -> list[dict]:
    """Genere les requetes Google Actualites pour un groupe de valeurs."""
    if langue == "fr":
        contexte, hl, gl, ceid = CONTEXTE_FINANCIER, "fr", "FR", "FR:fr"
    else:
        contexte, hl, gl, ceid = CONTEXTE_FINANCIER_EN, "en", "US", "US:en"

    requetes = []
    for i in range(0, len(valeurs), taille_lot):
        lot = valeurs[i:i + taille_lot]
        noms = [f'"{_nom_recherche(v)}"' for v in lot]
        # Le contexte financier est exige des la requete : sans lui, une
        # recherche sur "TF1" ramene surtout des grilles de programmes,
        # et "FDJ" l'equipe cycliste. Le filtre de matching.py fait un
        # second tri, mais autant ne pas telecharger le bruit.
        requete = f"({' OR '.join(noms)}) {contexte} when:{FENETRE}"

        params = urllib.parse.urlencode({
            "q": requete, "hl": hl, "gl": gl, "ceid": ceid,
        })
        requetes.append({
            "nom": f"{prefixe} {i // taille_lot + 1:02d}",
            "url": f"{GOOGLE_NEWS}?{params}",
            "tickers": ",".join(v["ticker"] for v in lot),
            "cible": True,          # marque les sources ciblees
            "periode": 0,           # cadence geree par la rotation
            "langue": langue,
        })
    return requetes


def construire_requetes_societes(valeurs=None, taille_lot=TAILLE_LOT) -> list[dict]:
    """
    Genere les requetes Google Actualites couvrant tout l'univers.

    Les valeurs francaises sont interrogees en francais, les autres en
    anglais : c'est dans ces langues que la presse les couvre reellement,
    et ce sont les langues de nos deux modeles de sentiment.
    """
    if valeurs is not None:
        return _requetes_pour(valeurs, "fr", "Google")

    requetes = _requetes_pour(SBF120, "fr", "Google FR", taille_lot)

    if UNIVERS_ELARGI:
        try:
            # univers_global fait foi : il a deja retire les doubles
            # cotations (Stellantis a Paris et Milan, par exemple).
            # Interroger les deux tickers produirait des requetes inutiles.
            from univers_global import UNIVERS
            francais = {v["ticker"] for v in SBF120}
            autres = [v for v in UNIVERS if v["ticker"] not in francais]
            requetes.extend(_requetes_pour(autres, "en", "Google EN", taille_lot))
        except ImportError:
            pass

    return requetes


# ==========================================================================
# 3. Assemblage
# ==========================================================================

def toutes_les_sources(inclure_ciblees: bool = True) -> list[dict]:
    sources = list(FLUX_GENERALISTES)
    if inclure_ciblees:
        sources.extend(construire_requetes_societes())
    return sources


if __name__ == "__main__":
    generalistes = FLUX_GENERALISTES
    ciblees = construire_requetes_societes()

    print(f"\nFils generalistes : {len(generalistes)}")
    for s in generalistes:
        print(f"  {s['nom']:<24} {s['url'][:62]}")

    print(f"\nRequetes ciblees : {len(ciblees)} lots de {TAILLE_LOT} societes")
    print(f"Couverture : {len(SBF120)} valeurs\n")
    for s in ciblees[:3]:
        print(f"  {s['nom']}  -> {s['tickers']}")
        print(f"    {urllib.parse.unquote(s['url'].split('q=')[1].split('&')[0])[:96]}")
    print(f"  ... et {len(ciblees) - 3} autres lots")

    print(f"\nTotal : {len(generalistes) + len(ciblees)} sources")
    print(f"Longueur d'URL max : "
          f"{max(len(s['url']) for s in ciblees)} caracteres")
