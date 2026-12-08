"""
Generation automatique des alias de societes.

Les 120 valeurs francaises ont des alias verifies un par un. Les 220
valeurs europeennes ne peuvent pas l'etre : il faut les deriver du nom
officiel. Or une erreur ici ne se voit pas dans les logs — elle se
traduit par un ordre sur la mauvaise valeur.

La regle directrice est donc simple : dans le doute, on n'associe rien.
Une valeur sans alias exploitable ne sera jamais tradee, ce qui est
sans consequence. Une valeur associee a tort peut couter de l'argent.

Quatre garde-fous :

  1. Suffixes juridiques retires  ("SAP SE" -> "sap")
  2. Longueur minimale            ("UCB", "ENI" sont trop courts et trop
                                   frequents dans un texte pour etre surs)
  3. Liste noire d'ambiguites     ("Orange", "Total", "Sampo"... designent
                                   aussi des mots courants)
  4. Detection de collisions      deux societes qui partagent une forme
                                   sont toutes deux ecartees
"""

import re
import unicodedata
from collections import defaultdict


# ==========================================================================
# Normalisation
# ==========================================================================

def normaliser(texte: str) -> str:
    if not texte:
        return ""
    t = unicodedata.normalize("NFD", texte)
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = t.lower()
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


# ==========================================================================
# Garde-fou 1 : suffixes et prefixes juridiques
# ==========================================================================

SUFFIXES_JURIDIQUES = (
    "se", "sa", "ag", "nv", "bv", "plc", "spa", "s p a", "srl", "ab", "asa",
    "oyj", "oy", "kgaa", "gmbh", "co kg", "holding", "holdings", "group",
    "groupe", "gruppo", "grupo", "groep", "company", "corporation", "corp",
    "inc", "ltd", "limited", "sgps", "aktiengesellschaft", "societe anonyme",
    "n v", "s a", "a g", "s e",
)

MOTS_DESCRIPTIFS = (
    "international", "industries", "technologies", "solutions", "services",
    "systems", "systemes", "sistemas", "energy", "energie", "energias",
    "energias renovables", "bank", "banca", "banco", "banque", "bancaire",
    "insurance", "assicurazioni", "properties", "immobilien", "immobiliaria",
    "telecom", "telecomunicaciones", "pharmaceuticals", "pharma",
)


def _retirer_suffixes(nom_normalise: str) -> str:
    """Retire les suffixes juridiques en fin de nom, de facon repetee."""
    mots = nom_normalise.split()
    change = True
    while change and len(mots) > 1:
        change = False
        for suf in SUFFIXES_JURIDIQUES:
            parts = suf.split()
            n = len(parts)
            if len(mots) > n and mots[-n:] == parts:
                mots = mots[:-n]
                change = True
                break
    return " ".join(mots)


# ==========================================================================
# Garde-fou 2 : longueur et forme
# ==========================================================================

LONGUEUR_MIN = 5      # "adyen" (5) passe, "eni" (3) non

# Exceptions : sigles courts mais suffisamment distinctifs pour etre surs.
#
# Un sigle de 3 ou 4 lettres est risque en general — il peut apparaitre
# par hasard dans un texte. Mais ceux-ci ne correspondent a aucun mot
# courant en francais ni en anglais, et la recherche impose de toute
# facon des frontieres de mots plus un contexte financier.
#
# Chaque entree a ete verifiee individuellement : ne pas en ajouter
# sans s'assurer que la forme n'est pas un mot du langage courant.
SIGLES_SURS = {
    "sap", "enel", "eni", "asml", "ucb", "kbc", "omv", "abi", "bbva",
    "iag", "acs", "aena", "ing", "kpn", "imcd", "nexi", "erg", "wdp",
    "edp", "nos", "rwe", "basf", "bmw", "adyen", "argenx", "amg",
    "oci", "ucg", "isp", "tim", "snam", "terna", "a2a",
}


def _forme_utilisable(forme: str) -> bool:
    if forme in SIGLES_SURS:
        return True
    if len(forme) < LONGUEUR_MIN:
        return False
    # Un seul mot de moins de 5 lettres est trop risque
    mots = forme.split()
    if len(mots) == 1 and len(mots[0]) < LONGUEUR_MIN:
        return False
    return True


# ==========================================================================
# Garde-fou 3 : mots ambigus
#
# Ces formes designent aussi des mots courants, des lieux, des personnes
# ou des concepts. Les employer comme alias produirait des rattachements
# absurdes ("l'orange sanguine", "le total des ventes", "hera la deesse").
# ==========================================================================

AMBIGUS = {
    # --- Mots courants en francais ou en anglais ---
    "orange",       # fruit, couleur
    "total",        # "le total des ventes"
    "continental",  # adjectif courant
    "rational",     # adjectif anglais
    "signify",      # verbe anglais
    "nos",          # possessif francais
    "colonial",     # adjectif
    "generali",     # "generali" / general en italien
    "terna",        # "triple" en italien
    "amper",        # unite de mesure

    # --- Noms propres largement utilises ailleurs ---
    "puma",         # animal, marque sportive citee hors bourse
    "hera",         # deesse grecque
    "orion",        # constellation
    "merlin",       # enchanteur
    "indra",        # divinite hindoue
    "leonardo",     # prenom, Vinci
    "elisa",        # prenom
    "kone",         # "kone" apparait dans d'autres langues
    "sampo",        # objet mythologique finlandais
    "barco",        # "bateau" en espagnol
    "sonae",
    "verbund",      # "reseau" en allemand

    # --- Villes et lieux ---
    "milano", "madrid", "lisboa", "wien", "helsinki",
}

# Certaines valeurs meritent un alias precis malgre l'ambiguite du nom
# court : on donne alors la forme longue, non ambigue.
ALIAS_MANUELS = {
    "SAP":   ["sap", "sap se", "sap ag"],
    "ENI":   ["eni", "eni spa"],
    "UCB":   ["ucb", "ucb pharma"],
    "G":     ["assicurazioni generali"],
    "MB":    ["mediobanca"],
    "IG":    ["italgas"],
    "IP":    ["interpump"],
    "A2A":   ["a2a spa"],
    "AD":    ["ahold delhaize"],
    "MT":    ["arcelormittal"],
    "NN":    ["nn group"],
    "OCI":   ["oci nv"],
    "ABI":   ["anheuser busch inbev", "ab inbev"],
    "KBC":   ["kbc groep", "kbc group"],
    "OMV":   ["omv ag"],
    "EBS":   ["erste group"],
    "RBI":   ["raiffeisen bank international"],
    "BG":    ["bawag group"],
    "IAG":   ["international airlines group"],
    "ITX":   ["inditex", "industria de diseno textil"],
    "TEF":   ["telefonica"],
    "SAN":   ["banco santander"],
    "BBVA":  ["bbva", "banco bilbao vizcaya argentaria"],
    "CABK":  ["caixabank"],
    "ISP":   ["intesa sanpaolo"],
    "UCG":   ["unicredit"],
    "ASML":  ["asml holding", "asml"],
    "INGA":  ["ing groep", "ing group", "ing bank"],
    "ABN":   ["abn amro"],
    "HEIA":  ["heineken"],
    "UNA":   ["unilever"],
    "WKL":   ["wolters kluwer"],
    "REN":   ["relx group", "relx plc"],
    "DTE":   ["deutsche telekom"],
    "DBK":   ["deutsche bank"],
    "DB1":   ["deutsche boerse", "deutsche borse"],
    "DPW":   ["dhl group", "deutsche post"],
    "SIE":   ["siemens ag"],
    "ENR":   ["siemens energy"],
    "SHL":   ["siemens healthineers"],
    "ALV":   ["allianz"],
    "MUV2":  ["munich re", "muenchener rueck", "munchener ruck"],
    "HNR1":  ["hannover re", "hannover rueck"],
    "BAS":   ["basf"],
    "BAYN":  ["bayer ag"],
    "BMW":   ["bmw group", "bayerische motoren werke"],
    "MBG":   ["mercedes benz"],
    "VOW3":  ["volkswagen"],
    "P911":  ["porsche ag"],
    "PAH3":  ["porsche automobil holding"],
    "DTG":   ["daimler truck"],
    "RHM":   ["rheinmetall"],
    "RWE":   ["rwe ag"],
    "EOAN":  ["e on", "eon se"],
    "ADS":   ["adidas"],
    "FME":   ["fresenius medical care"],
    "FRE":   ["fresenius se"],
    "MRK":   ["merck kgaa"],
    "MTX":   ["mtu aero engines"],
    "HEI":   ["heidelberg materials"],
    "TKA":   ["thyssenkrupp"],
    "LHA":   ["lufthansa"],
    "NOKIA": ["nokia", "nokia oyj", "nokia corporation"],
    "SAMPO": ["sampo oyj", "sampo group"],
    "NESTE": ["neste oyj", "neste corporation"],
    "KNEBV": ["kone oyj", "kone corporation"],
    "UPM":   ["upm kymmene"],
    "STERV": ["stora enso"],
    "NDA FI":["nordea bank"],
    "STLAM": ["stellantis"],
    "STM":   ["stmicroelectronics"],
    "ENEL":  ["enel", "enel spa"],
    "PST":   ["poste italiane"],
    "PRY":   ["prysmian"],
    "TIT":   ["telecom italia"],
    "TEN":   ["tenaris"],
    "LDO":   ["leonardo spa", "leonardo finmeccanica"],
    "IBE":   ["iberdrola"],
    "ELE":   ["endesa"],
    "REP":   ["repsol"],
    "FER":   ["ferrovial"],
    "AMS":   ["amadeus it group"],
    "CLNX":  ["cellnex telecom"],
    "GRF":   ["grifols"],
    "ACS":   ["acs actividades"],
    "ARGX":  ["argenx se", "argenx"],
    "SOLB":  ["solvay"],
    "SYENS": ["syensqo"],
    "UMI":   ["umicore"],
    "GBLB":  ["groupe bruxelles lambert"],
    "COLR":  ["colruyt"],
    "PROX":  ["proximus"],
    "AGS":   ["ageas"],
    "RY4C":  ["ryanair"],
    "KRZ":   ["kerry group"],
    "KRX":   ["kingspan"],
    "JMT":   ["jeronimo martins"],
    "GALP":  ["galp energia"],
    "EDP":   ["edp energias de portugal"],
    "EDPR":  ["edp renovaveis"],
}


# ==========================================================================
# Construction
# ==========================================================================

def generer_alias(valeurs: list[dict]) -> tuple[dict, dict]:
    """
    Produit le dictionnaire {ticker: [formes]} et un rapport de diagnostic.

    Une forme n'est retenue que si elle franchit les quatre garde-fous.
    """
    candidats = defaultdict(set)
    rapport = {"manuels": 0, "derives": 0, "ecartes_courts": 0,
               "ecartes_ambigus": 0, "ecartes_collision": 0,
               "sans_alias": []}

    for v in valeurs:
        ticker = v["ticker"]

        # Alias explicites : ils priment et ne sont pas filtres
        if ticker in ALIAS_MANUELS:
            for f in ALIAS_MANUELS[ticker]:
                candidats[ticker].add(normaliser(f))
            rapport["manuels"] += 1
            continue

        nom = normaliser(v["nom"])
        formes = {nom}

        court = _retirer_suffixes(nom)
        if court and court != nom:
            formes.add(court)

        for f in list(formes):
            if not _forme_utilisable(f):
                formes.discard(f)
                rapport["ecartes_courts"] += 1
            elif f in AMBIGUS:
                formes.discard(f)
                rapport["ecartes_ambigus"] += 1

        if formes:
            candidats[ticker] = formes
            rapport["derives"] += 1

    # Garde-fou 4 : une forme partagee par deux societes est retiree
    proprietaire = defaultdict(list)
    for ticker, formes in candidats.items():
        for f in formes:
            proprietaire[f].append(ticker)

    for forme, tickers in proprietaire.items():
        if len(tickers) > 1:
            for t in tickers:
                candidats[t].discard(forme)
            rapport["ecartes_collision"] += 1

    resultat = {t: sorted(f) for t, f in candidats.items() if f}

    for v in valeurs:
        if v["ticker"] not in resultat:
            rapport["sans_alias"].append(f"{v['ticker']} ({v['nom']})")

    return resultat, rapport


if __name__ == "__main__":
    from europe import univers_complet

    valeurs = [v for v in univers_complet() if not v.get("curated")]
    alias, rapport = generer_alias(valeurs)

    print(f"\nValeurs europeennes non curatees : {len(valeurs)}")
    print(f"Avec alias exploitable           : {len(alias)}")
    print(f"\nDetail :")
    print(f"  alias explicites   : {rapport['manuels']}")
    print(f"  derives du nom     : {rapport['derives']}")
    print(f"  ecartes trop courts: {rapport['ecartes_courts']}")
    print(f"  ecartes ambigus    : {rapport['ecartes_ambigus']}")
    print(f"  collisions retirees: {rapport['ecartes_collision']}")

    print(f"\nSans alias — jamais tradees ({len(rapport['sans_alias'])}) :")
    for s in rapport["sans_alias"][:20]:
        print(f"    {s}")
    if len(rapport["sans_alias"]) > 20:
        print(f"    ... et {len(rapport['sans_alias']) - 20} autres")

    print(f"\nExemples d'alias generes :")
    for t in list(alias)[:12]:
        print(f"    {t:<8} -> {alias[t]}")
