"""
Univers de trading : composition du SBF 120.

Chaque valeur est definie par :
  - ticker    : code Euronext (utilise par IBKR)
  - isin      : identifiant international
  - nom       : raison sociale
  - finnhub   : symbole utilise par Finnhub (suffixe .PA pour Euronext Paris)

ATTENTION : la composition du SBF 120 est revue trimestriellement par Euronext.
Verifier cette liste une fois par trimestre sur :
https://live.euronext.com/fr/product/indices/FR0003999481-XPAR/market-information
"""

SBF120 = [
    # ---------------- CAC 40 ----------------
    {"ticker": "AC",   "isin": "FR0000120404", "nom": "Accor",                 "finnhub": "AC.PA"},
    {"ticker": "AI",   "isin": "FR0000120073", "nom": "Air Liquide",           "finnhub": "AI.PA"},
    {"ticker": "AIR",  "isin": "NL0000235190", "nom": "Airbus",                "finnhub": "AIR.PA"},
    {"ticker": "ALO",  "isin": "FR0010220475", "nom": "Alstom",                "finnhub": "ALO.PA"},
    {"ticker": "MT",   "isin": "LU1598757687", "nom": "ArcelorMittal",         "finnhub": "MT.AS"},
    {"ticker": "CS",   "isin": "FR0000120628", "nom": "AXA",                   "finnhub": "CS.PA"},
    {"ticker": "BNP",  "isin": "FR0000131104", "nom": "BNP Paribas",           "finnhub": "BNP.PA"},
    {"ticker": "EN",   "isin": "FR0000120503", "nom": "Bouygues",              "finnhub": "EN.PA"},
    {"ticker": "CAP",  "isin": "FR0000125338", "nom": "Capgemini",             "finnhub": "CAP.PA"},
    {"ticker": "CA",   "isin": "FR0000120172", "nom": "Carrefour",             "finnhub": "CA.PA"},
    {"ticker": "ACA",  "isin": "FR0000045072", "nom": "Credit Agricole",       "finnhub": "ACA.PA"},
    {"ticker": "BN",   "isin": "FR0000120644", "nom": "Danone",                "finnhub": "BN.PA"},
    {"ticker": "DSY",  "isin": "FR0014003TT8", "nom": "Dassault Systemes",     "finnhub": "DSY.PA"},
    {"ticker": "EDEN", "isin": "FR0011950732", "nom": "Edenred",               "finnhub": "EDEN.PA"},
    {"ticker": "ENGI", "isin": "FR0010208488", "nom": "Engie",                 "finnhub": "ENGI.PA"},
    {"ticker": "EL",   "isin": "FR0000121667", "nom": "EssilorLuxottica",      "finnhub": "EL.PA"},
    {"ticker": "ERF",  "isin": "FR0000121121", "nom": "Eurofins Scientific",   "finnhub": "ERF.PA"},
    {"ticker": "RMS",  "isin": "FR0000052292", "nom": "Hermes International",  "finnhub": "RMS.PA"},
    {"ticker": "KER",  "isin": "FR0000121485", "nom": "Kering",                "finnhub": "KER.PA"},
    {"ticker": "LR",   "isin": "FR0000130213", "nom": "Legrand",               "finnhub": "LR.PA"},
    {"ticker": "OR",   "isin": "FR0000120321", "nom": "L'Oreal",               "finnhub": "OR.PA"},
    {"ticker": "MC",   "isin": "FR0000121014", "nom": "LVMH",                  "finnhub": "MC.PA"},
    {"ticker": "ML",   "isin": "FR001400AJ45", "nom": "Michelin",              "finnhub": "ML.PA"},
    {"ticker": "ORA",  "isin": "FR0000133308", "nom": "Orange",                "finnhub": "ORA.PA"},
    {"ticker": "RI",   "isin": "FR0000120693", "nom": "Pernod Ricard",         "finnhub": "RI.PA"},
    {"ticker": "PUB",  "isin": "FR0000130577", "nom": "Publicis Groupe",       "finnhub": "PUB.PA"},
    {"ticker": "RNO",  "isin": "FR0000131906", "nom": "Renault",               "finnhub": "RNO.PA"},
    {"ticker": "SAF",  "isin": "FR0000073272", "nom": "Safran",                "finnhub": "SAF.PA"},
    {"ticker": "SGO",  "isin": "FR0000125007", "nom": "Saint-Gobain",          "finnhub": "SGO.PA"},
    {"ticker": "SAN",  "isin": "FR0000120578", "nom": "Sanofi",                "finnhub": "SAN.PA"},
    {"ticker": "SU",   "isin": "FR0000121972", "nom": "Schneider Electric",    "finnhub": "SU.PA"},
    {"ticker": "GLE",  "isin": "FR0000130809", "nom": "Societe Generale",      "finnhub": "GLE.PA"},
    {"ticker": "STLAP","isin": "NL00150001Q9", "nom": "Stellantis",            "finnhub": "STLAP.PA"},
    {"ticker": "STMPA","isin": "NL0000226223", "nom": "STMicroelectronics",    "finnhub": "STMPA.PA"},
    {"ticker": "TEP",  "isin": "FR0000121329", "nom": "Teleperformance",       "finnhub": "TEP.PA"},
    {"ticker": "HO",   "isin": "FR0000121329", "nom": "Thales",                "finnhub": "HO.PA"},
    {"ticker": "TTE",  "isin": "FR0000120271", "nom": "TotalEnergies",         "finnhub": "TTE.PA"},
    {"ticker": "URW",  "isin": "FR0013326246", "nom": "Unibail-Rodamco-West.", "finnhub": "URW.AS"},
    {"ticker": "VIE",  "isin": "FR0000124141", "nom": "Veolia Environnement",  "finnhub": "VIE.PA"},
    {"ticker": "DG",   "isin": "FR0000125486", "nom": "Vinci",                 "finnhub": "DG.PA"},

    # ------------- Reste du SBF 120 -------------
    {"ticker": "ADP",  "isin": "FR0010340141", "nom": "Aeroports de Paris",    "finnhub": "ADP.PA"},
    {"ticker": "AKE",  "isin": "FR0010313833", "nom": "Arkema",                "finnhub": "AKE.PA"},
    {"ticker": "AMUN", "isin": "FR0004125920", "nom": "Amundi",                "finnhub": "AMUN.PA"},
    {"ticker": "ATO",  "isin": "FR0000051732", "nom": "Atos",                  "finnhub": "ATO.PA"},
    {"ticker": "BB",   "isin": "FR0000131872", "nom": "Bic",                   "finnhub": "BB.PA"},
    {"ticker": "BVI",  "isin": "FR0013280286", "nom": "Bureau Veritas",        "finnhub": "BVI.PA"},
    {"ticker": "CGG",  "isin": "FR0013181864", "nom": "Viridien (ex-CGG)",     "finnhub": "CGG.PA"},
    {"ticker": "CO",   "isin": "FR0000045213", "nom": "Casino Guichard",       "finnhub": "CO.PA"},
    {"ticker": "COFA", "isin": "FR0010667147", "nom": "Coface",                "finnhub": "COFA.PA"},
    {"ticker": "COV",  "isin": "FR0000064578", "nom": "Covivio",               "finnhub": "COV.PA"},
    {"ticker": "CRI",  "isin": "FR0000130403", "nom": "Chargeurs",             "finnhub": "CRI.PA"},
    {"ticker": "DBV",  "isin": "FR0010417345", "nom": "DBV Technologies",      "finnhub": "DBV.PA"},
    {"ticker": "ELIOR","isin": "FR0011950732", "nom": "Elior Group",           "finnhub": "ELIOR.PA"},
    {"ticker": "ELIS", "isin": "FR0012435121", "nom": "Elis",                  "finnhub": "ELIS.PA"},
    {"ticker": "EQS",  "isin": "FR0014000MR3", "nom": "Equasens",              "finnhub": "EQS.PA"},
    {"ticker": "ETL",  "isin": "FR0000071946", "nom": "Eutelsat",              "finnhub": "ETL.PA"},
    {"ticker": "FDJ",  "isin": "FR0013451333", "nom": "FDJ United",            "finnhub": "FDJ.PA"},
    {"ticker": "FGR",  "isin": "FR0000130452", "nom": "Eiffage",               "finnhub": "FGR.PA"},
    {"ticker": "FDR",  "isin": "FR0000121667", "nom": "Fnac Darty",            "finnhub": "FNAC.PA"},
    {"ticker": "GET",  "isin": "FR0010533075", "nom": "Getlink",               "finnhub": "GET.PA"},
    {"ticker": "GTT",  "isin": "FR0011726835", "nom": "Gaztransport & Techni", "finnhub": "GTT.PA"},
    {"ticker": "IPN",  "isin": "FR0000073298", "nom": "Ipsen",                 "finnhub": "IPN.PA"},
    {"ticker": "IPS",  "isin": "FR0000073298", "nom": "Ipsos",                 "finnhub": "IPS.PA"},
    {"ticker": "JCQ",  "isin": "FR0000033904", "nom": "Jacquet Metals",        "finnhub": "JCQ.PA"},
    {"ticker": "KOF",  "isin": "FR0004035913", "nom": "Kaufman & Broad",       "finnhub": "KOF.PA"},
    {"ticker": "LI",   "isin": "FR0000121964", "nom": "Klepierre",             "finnhub": "LI.PA"},
    {"ticker": "MMT",  "isin": "FR0000053225", "nom": "Metropole Television",  "finnhub": "MMT.PA"},
    {"ticker": "NEX",  "isin": "FR0000044448", "nom": "Nexans",                "finnhub": "NEX.PA"},
    {"ticker": "NK",   "isin": "FR0000120859", "nom": "Imerys",                "finnhub": "NK.PA"},
    {"ticker": "NXI",  "isin": "FR0010112524", "nom": "Nexity",                "finnhub": "NXI.PA"},
    {"ticker": "ORP",  "isin": "FR0000184798", "nom": "Emeis (ex-Orpea)",      "finnhub": "ORP.PA"},
    {"ticker": "RCO",  "isin": "FR0000130395", "nom": "Remy Cointreau",        "finnhub": "RCO.PA"},
    {"ticker": "RXL",  "isin": "FR0010451203", "nom": "Rexel",                 "finnhub": "RXL.PA"},
    {"ticker": "SESG", "isin": "LU0088087324", "nom": "SES",                   "finnhub": "SESG.PA"},
    {"ticker": "SK",   "isin": "FR0000121709", "nom": "SEB",                   "finnhub": "SK.PA"},
    {"ticker": "SOI",  "isin": "FR0000074122", "nom": "Soitec",                "finnhub": "SOI.PA"},
    {"ticker": "SOP",  "isin": "FR0000050809", "nom": "Sopra Steria Group",    "finnhub": "SOP.PA"},
    {"ticker": "SPIE", "isin": "FR0012757854", "nom": "SPIE",                  "finnhub": "SPIE.PA"},
    {"ticker": "SW",   "isin": "FR0000121709", "nom": "Sodexo",                "finnhub": "SW.PA"},
    {"ticker": "TE",   "isin": "FR0000054900", "nom": "Technip Energies",      "finnhub": "TE.PA"},
    {"ticker": "TFI",  "isin": "FR0000054900", "nom": "TF1",                   "finnhub": "TFI.PA"},
    {"ticker": "TRI",  "isin": "FR0000071946", "nom": "Trigano",               "finnhub": "TRI.PA"},
    {"ticker": "UBI",  "isin": "FR0000054470", "nom": "Ubisoft Entertainment", "finnhub": "UBI.PA"},
    {"ticker": "VCT",  "isin": "FR0000031775", "nom": "Vicat",                 "finnhub": "VCT.PA"},
    {"ticker": "VIRP", "isin": "FR0004056851", "nom": "Virbac",                "finnhub": "VIRP.PA"},
    {"ticker": "VIV",  "isin": "FR0000127771", "nom": "Vivendi",               "finnhub": "VIV.PA"},
    {"ticker": "VLA",  "isin": "FR0004056851", "nom": "Valneva",               "finnhub": "VLA.PA"},
    {"ticker": "VRLA", "isin": "FR0000060865", "nom": "Verallia",              "finnhub": "VRLA.PA"},
    {"ticker": "WLN",  "isin": "FR0011981968", "nom": "Worldline",             "finnhub": "WLN.PA"},
    {"ticker": "ALD",  "isin": "FR0013258662", "nom": "Ayvens (ex-ALD)",       "finnhub": "AYV.PA"},
    {"ticker": "ALTA", "isin": "FR0000033219", "nom": "Altarea",               "finnhub": "ALTA.PA"},
    {"ticker": "ATE",  "isin": "FR0000076655", "nom": "Alten",                 "finnhub": "ATE.PA"},
    {"ticker": "BEN",  "isin": "FR0000035164", "nom": "Beneteau",              "finnhub": "BEN.PA"},
    {"ticker": "BIM",  "isin": "FR0000064123", "nom": "BioMerieux",            "finnhub": "BIM.PA"},
    {"ticker": "BOL",  "isin": "FR0000039299", "nom": "Bollore",               "finnhub": "BOL.PA"},
    {"ticker": "CDA",  "isin": "FR0000045239", "nom": "Coface / CDA",          "finnhub": "CDA.PA"},
    {"ticker": "CLARI","isin": "FR0000185506", "nom": "Clariane",              "finnhub": "CLARI.PA"},
    {"ticker": "DEC",  "isin": "FR0000053381", "nom": "JCDecaux",              "finnhub": "DEC.PA"},
    {"ticker": "EDF",  "isin": "FR0010242511", "nom": "EDF",                   "finnhub": "EDF.PA"},
    {"ticker": "ERA",  "isin": "FR0000131757", "nom": "Eramet",                "finnhub": "ERA.PA"},
    {"ticker": "EXE",  "isin": "FR0004527638", "nom": "Exel Industries",       "finnhub": "EXE.PA"},
    {"ticker": "GFC",  "isin": "FR0010040865", "nom": "Gecina",                "finnhub": "GFC.PA"},
    {"ticker": "ID",   "isin": "FR0000125346", "nom": "Ingenico",              "finnhub": "ID.PA"},
    {"ticker": "INF",  "isin": "FR0000071797", "nom": "Infotel",               "finnhub": "INF.PA"},
    {"ticker": "MAU",  "isin": "FR0000051070", "nom": "Maurel & Prom",         "finnhub": "MAU.PA"},
    {"ticker": "LTA",  "isin": "FR0000075343", "nom": "Altamir",               "finnhub": "LTA.PA"},
    {"ticker": "LOCAL","isin": "FR0012872141", "nom": "Solocal Group",         "finnhub": "LOCAL.PA"},
    {"ticker": "MEDCL","isin": "FR0004176535", "nom": "Medincell",             "finnhub": "MEDCL.PA"},
    {"ticker": "MERY", "isin": "FR0000073843", "nom": "Mersen",                "finnhub": "MERY.PA"},
    {"ticker": "NANO", "isin": "FR0011341205", "nom": "Nanobiotix",            "finnhub": "NANO.PA"},
    {"ticker": "OVH",  "isin": "FR0014005HJ9", "nom": "OVH Groupe",            "finnhub": "OVH.PA"},
    {"ticker": "PLX",  "isin": "FR0011027135", "nom": "Plastic Omnium",        "finnhub": "POM.PA"},
    {"ticker": "RUI",  "isin": "FR0000064578", "nom": "Rubis",                 "finnhub": "RUI.PA"},
    {"ticker": "SAVE", "isin": "FR0011950732", "nom": "Savencia",              "finnhub": "SAVE.PA"},
    {"ticker": "SCR",  "isin": "FR0010411983", "nom": "SCOR",                  "finnhub": "SCR.PA"},
    {"ticker": "SFPI", "isin": "FR0004155000", "nom": "SFPI",                  "finnhub": "SFPI.PA"},
    {"ticker": "SOLB", "isin": "BE0003470755", "nom": "Solvay",                "finnhub": "SOLB.BR"},
    {"ticker": "TKO",  "isin": "FR0000031130", "nom": "Tikehau Capital",       "finnhub": "TKO.PA"},
    {"ticker": "VK",   "isin": "FR0000031775", "nom": "Vallourec",             "finnhub": "VK.PA"},
    {"ticker": "XFAB", "isin": "FR0013246738", "nom": "X-Fab Silicon",         "finnhub": "XFAB.PA"},
]


# ------------------------------------------------------------------------
# Index de recherche rapide
# ------------------------------------------------------------------------

TICKERS = [v["ticker"] for v in SBF120]
FINNHUB_SYMBOLS = [v["finnhub"] for v in SBF120]

# Mapping symbole Finnhub -> ticker IBKR
FINNHUB_TO_TICKER = {v["finnhub"]: v["ticker"] for v in SBF120}

# Mapping ticker -> fiche complete
TICKER_INFO = {v["ticker"]: v for v in SBF120}

# Mapping nom de societe (minuscules) -> ticker, pour rattacher une news
# qui mentionne le nom de l'entreprise sans donner le symbole boursier.
NOM_TO_TICKER = {v["nom"].lower(): v["ticker"] for v in SBF120}


def resoudre_ticker(texte: str) -> str | None:
    """
    Tente d'identifier a quelle valeur du SBF 120 se rapporte un texte libre.
    Retourne le ticker IBKR, ou None si aucune correspondance.
    """
    if not texte:
        return None
    t = texte.lower()

    # 1. Correspondance exacte sur le symbole Finnhub
    if texte in FINNHUB_TO_TICKER:
        return FINNHUB_TO_TICKER[texte]

    # 2. Correspondance sur le nom de societe
    for nom, ticker in NOM_TO_TICKER.items():
        if nom in t:
            return ticker

    return None


if __name__ == "__main__":
    print(f"Univers charge : {len(SBF120)} valeurs")
    print(f"Exemple : {SBF120[0]}")
