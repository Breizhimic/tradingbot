"""
Univers de trading elargi : grandes et moyennes capitalisations de la zone euro.

Perimetre volontairement limite aux valeurs cotees en EUR.

Pourquoi pas le STOXX Europe 600 complet ? Parce qu'il inclut le
Royaume-Uni (GBP), la Suisse (CHF), la Suede (SEK), le Danemark (DKK),
la Norvege (NOK) et la Pologne (PLN). Avec une enveloppe de 500 EUR et
des positions de 25 EUR, les frais de conversion IBKR et le risque de
change pesent plus que le gain espere. La zone euro offre deja ~300
valeurs liquides sans cette complication.

Chaque valeur porte :
  ticker   : symbole IBKR
  nom      : raison sociale
  bourse   : code de place IBKR
  pays     : code ISO du pays

Codes de place IBKR utilises :
  SBF        Euronext Paris
  IBIS       Xetra (Deutsche Boerse)
  AEB        Euronext Amsterdam
  BVME       Borsa Italiana
  BM         Bolsa de Madrid
  ENEXT.BE   Euronext Bruxelles
  HEX        Nasdaq Helsinki
  BVL        Euronext Lisbonne
  VSE        Wiener Boerse
"""

# ==========================================================================
# Allemagne — DAX 40 et principales MDAX
# ==========================================================================

ALLEMAGNE = [
    ("ADS",  "Adidas",                       "IBIS"),
    ("AIR",  "Airbus",                       "IBIS"),
    ("ALV",  "Allianz",                      "IBIS"),
    ("BAS",  "BASF",                         "IBIS"),
    ("BAYN", "Bayer",                        "IBIS"),
    ("BMW",  "BMW",                          "IBIS"),
    ("BEI",  "Beiersdorf",                   "IBIS"),
    ("BNR",  "Brenntag",                     "IBIS"),
    ("CBK",  "Commerzbank",                  "IBIS"),
    ("CON",  "Continental",                  "IBIS"),
    ("1COV", "Covestro",                     "IBIS"),
    ("DTG",  "Daimler Truck",                "IBIS"),
    ("DBK",  "Deutsche Bank",                "IBIS"),
    ("DB1",  "Deutsche Boerse",              "IBIS"),
    ("DPW",  "DHL Group",                    "IBIS"),
    ("DTE",  "Deutsche Telekom",             "IBIS"),
    ("EOAN", "E.ON",                         "IBIS"),
    ("FME",  "Fresenius Medical Care",       "IBIS"),
    ("FRE",  "Fresenius",                    "IBIS"),
    ("HNR1", "Hannover Rueck",               "IBIS"),
    ("HEI",  "Heidelberg Materials",         "IBIS"),
    ("HEN3", "Henkel",                       "IBIS"),
    ("IFX",  "Infineon Technologies",        "IBIS"),
    ("MBG",  "Mercedes-Benz Group",          "IBIS"),
    ("MRK",  "Merck KGaA",                   "IBIS"),
    ("MTX",  "MTU Aero Engines",             "IBIS"),
    ("MUV2", "Muenchener Rueck",             "IBIS"),
    ("PAH3", "Porsche Automobil Holding",    "IBIS"),
    ("P911", "Porsche AG",                   "IBIS"),
    ("QIA",  "Qiagen",                       "IBIS"),
    ("RHM",  "Rheinmetall",                  "IBIS"),
    ("RWE",  "RWE",                          "IBIS"),
    ("SAP",  "SAP",                          "IBIS"),
    ("SRT3", "Sartorius",                    "IBIS"),
    ("SIE",  "Siemens",                      "IBIS"),
    ("ENR",  "Siemens Energy",               "IBIS"),
    ("SHL",  "Siemens Healthineers",         "IBIS"),
    ("SY1",  "Symrise",                      "IBIS"),
    ("VOW3", "Volkswagen",                   "IBIS"),
    ("VNA",  "Vonovia",                      "IBIS"),
    ("ZAL",  "Zalando",                      "IBIS"),
    ("AFX",  "Carl Zeiss Meditec",           "IBIS"),
    ("AIXA", "Aixtron",                      "IBIS"),
    ("BC8",  "Bechtle",                      "IBIS"),
    ("EVK",  "Evonik Industries",            "IBIS"),
    ("FRA",  "Fraport",                      "IBIS"),
    ("G1A",  "GEA Group",                    "IBIS"),
    ("GXI",  "Gerresheimer",                 "IBIS"),
    ("HLE",  "Hella",                        "IBIS"),
    ("HOT",  "Hochtief",                     "IBIS"),
    ("JUN3", "Jungheinrich",                 "IBIS"),
    ("KGX",  "Kion Group",                   "IBIS"),
    ("LEG",  "LEG Immobilien",               "IBIS"),
    ("LHA",  "Lufthansa",                    "IBIS"),
    ("LXS",  "Lanxess",                      "IBIS"),
    ("NDA",  "Aurubis",                      "IBIS"),
    ("NEM",  "Nemetschek",                   "IBIS"),
    ("PUM",  "Puma",                         "IBIS"),
    ("RAA",  "Rational",                     "IBIS"),
    ("SDF",  "K+S",                          "IBIS"),
    ("TEG",  "TAG Immobilien",               "IBIS"),
    ("TKA",  "ThyssenKrupp",                 "IBIS"),
    ("UN01", "Uniper",                       "IBIS"),
    ("WCH",  "Wacker Chemie",                "IBIS"),
]

# ==========================================================================
# Pays-Bas — AEX 25 et AMX
# ==========================================================================

PAYS_BAS = [
    ("ABN",  "ABN AMRO",                     "AEB"),
    ("ADYEN","Adyen",                        "AEB"),
    ("AD",   "Ahold Delhaize",               "AEB"),
    ("AKZA", "Akzo Nobel",                   "AEB"),
    ("MT",   "ArcelorMittal",                "AEB"),
    ("ASM",  "ASM International",            "AEB"),
    ("ASML", "ASML Holding",                 "AEB"),
    ("ASRNL","ASR Nederland",                "AEB"),
    ("BESI", "BE Semiconductor",             "AEB"),
    ("DSFIR","DSM-Firmenich",                "AEB"),
    ("EXO",  "Exor",                         "AEB"),
    ("HEIA", "Heineken",                     "AEB"),
    ("IMCD", "IMCD",                         "AEB"),
    ("INGA", "ING Groep",                    "AEB"),
    ("TKWY", "Just Eat Takeaway",            "AEB"),
    ("KPN",  "KPN",                          "AEB"),
    ("NN",   "NN Group",                     "AEB"),
    ("PHIA", "Philips",                      "AEB"),
    ("PRX",  "Prosus",                       "AEB"),
    ("RAND", "Randstad",                     "AEB"),
    ("REN",  "Relx",                         "AEB"),
    ("SBMO", "SBM Offshore",                 "AEB"),
    ("LIGHT","Signify",                      "AEB"),
    ("UNA",  "Unilever",                     "AEB"),
    ("WKL",  "Wolters Kluwer",               "AEB"),
    ("AALB", "Aalberts",                     "AEB"),
    ("AMG",  "AMG Advanced Metallurgical",   "AEB"),
    ("APAM", "Aperam",                       "AEB"),
    ("ARCAD","Arcadis",                      "AEB"),
    ("BAMNB","BAM Groep",                    "AEB"),
    ("CRBN", "Corbion",                      "AEB"),
    ("FUR",  "Fugro",                        "AEB"),
    ("JDEP", "JDE Peet's",                   "AEB"),
    ("OCI",  "OCI",                          "AEB"),
    ("PHARM","Pharming Group",               "AEB"),
    ("TWEKA","TKH Group",                    "AEB"),
    ("VPK",  "Vopak",                        "AEB"),
]

# ==========================================================================
# Italie — FTSE MIB
# ==========================================================================

ITALIE = [
    ("A2A",  "A2A",                          "BVME"),
    ("AMP",  "Amplifon",                     "BVME"),
    ("AZM",  "Azimut Holding",               "BVME"),
    ("BGN",  "Banca Generali",               "BVME"),
    ("BAMI", "Banco BPM",                    "BVME"),
    ("BMED", "Banca Mediolanum",             "BVME"),
    ("BPE",  "BPER Banca",                   "BVME"),
    ("BZU",  "Buzzi",                        "BVME"),
    ("CPR",  "Davide Campari-Milano",        "BVME"),
    ("DIA",  "DiaSorin",                     "BVME"),
    ("ENEL", "Enel",                         "BVME"),
    ("ENI",  "Eni",                          "BVME"),
    ("ERG",  "ERG",                          "BVME"),
    ("FBK",  "FinecoBank",                   "BVME"),
    ("G",    "Assicurazioni Generali",       "BVME"),
    ("HER",  "Hera",                         "BVME"),
    ("IG",   "Italgas",                      "BVME"),
    ("ISP",  "Intesa Sanpaolo",              "BVME"),
    ("INW",  "Infrastrutture Wireless",      "BVME"),
    ("IP",   "Interpump Group",              "BVME"),
    ("IVG",  "Iveco Group",                  "BVME"),
    ("LDO",  "Leonardo",                     "BVME"),
    ("MB",   "Mediobanca",                   "BVME"),
    ("MONC", "Moncler",                      "BVME"),
    ("NEXI", "Nexi",                         "BVME"),
    ("PIRC", "Pirelli",                      "BVME"),
    ("PST",  "Poste Italiane",               "BVME"),
    ("PRY",  "Prysmian",                     "BVME"),
    ("REC",  "Recordati",                    "BVME"),
    ("SPM",  "Saipem",                       "BVME"),
    ("SRG",  "Snam",                         "BVME"),
    ("STLAM","Stellantis",                   "BVME"),
    ("STM",  "STMicroelectronics",           "BVME"),
    ("TIT",  "Telecom Italia",               "BVME"),
    ("TEN",  "Tenaris",                      "BVME"),
    ("TRN",  "Terna",                        "BVME"),
    ("UCG",  "UniCredit",                    "BVME"),
    ("UNI",  "Unipol",                       "BVME"),
]

# ==========================================================================
# Espagne — IBEX 35
# ==========================================================================

ESPAGNE = [
    ("ACS",  "ACS Actividades",              "BM"),
    ("AENA", "Aena",                         "BM"),
    ("AMS",  "Amadeus IT Group",             "BM"),
    ("ANA",  "Acciona",                      "BM"),
    ("ANE",  "Acciona Energias Renovables",  "BM"),
    ("BBVA", "Banco Bilbao Vizcaya",         "BM"),
    ("BKT",  "Bankinter",                    "BM"),
    ("CABK", "CaixaBank",                    "BM"),
    ("CLNX", "Cellnex Telecom",              "BM"),
    ("COL",  "Inmobiliaria Colonial",        "BM"),
    ("ELE",  "Endesa",                       "BM"),
    ("ENG",  "Enagas",                       "BM"),
    ("FDR",  "Fluidra",                      "BM"),
    ("FER",  "Ferrovial",                    "BM"),
    ("GRF",  "Grifols",                      "BM"),
    ("IAG",  "International Airlines Group", "BM"),
    ("IBE",  "Iberdrola",                    "BM"),
    ("IDR",  "Indra Sistemas",               "BM"),
    ("ITX",  "Industria de Diseno Textil",   "BM"),
    ("LOG",  "Logista",                      "BM"),
    ("MAP",  "Mapfre",                       "BM"),
    ("MRL",  "Merlin Properties",            "BM"),
    ("MTS",  "ArcelorMittal Espana",         "BM"),
    ("NTGY", "Naturgy Energy",               "BM"),
    ("PUIG", "Puig Brands",                  "BM"),
    ("RED",  "Redeia",                       "BM"),
    ("REP",  "Repsol",                       "BM"),
    ("ROVI", "Laboratorios Rovi",            "BM"),
    ("SAB",  "Banco Sabadell",               "BM"),
    ("SAN",  "Banco Santander",              "BM"),
    ("SCYR", "Sacyr",                        "BM"),
    ("SLR",  "Solaria Energia",              "BM"),
    ("TEF",  "Telefonica",                   "BM"),
    ("UNI",  "Unicaja Banco",                "BM"),
]

# ==========================================================================
# Belgique — BEL 20
# ==========================================================================

BELGIQUE = [
    ("ABI",  "Anheuser-Busch InBev",         "ENEXT.BE"),
    ("ACKB", "Ackermans van Haaren",         "ENEXT.BE"),
    ("AED",  "Aedifica",                     "ENEXT.BE"),
    ("AGS",  "Ageas",                        "ENEXT.BE"),
    ("APAM", "Aperam Belgique",              "ENEXT.BE"),
    ("ARGX", "Argenx",                       "ENEXT.BE"),
    ("BAR",  "Barco",                        "ENEXT.BE"),
    ("COFB", "Cofinimmo",                    "ENEXT.BE"),
    ("COLR", "Colruyt",                      "ENEXT.BE"),
    ("DIE",  "D'Ieteren Group",              "ENEXT.BE"),
    ("ELI",  "Elia Group",                   "ENEXT.BE"),
    ("GBLB", "Groupe Bruxelles Lambert",     "ENEXT.BE"),
    ("KBC",  "KBC Groupe",                   "ENEXT.BE"),
    ("LOTB", "Lotus Bakeries",               "ENEXT.BE"),
    ("MELE", "Melexis",                      "ENEXT.BE"),
    ("PROX", "Proximus",                     "ENEXT.BE"),
    ("SOF",  "Sofina",                       "ENEXT.BE"),
    ("SOLB", "Solvay",                       "ENEXT.BE"),
    ("SYENS","Syensqo",                      "ENEXT.BE"),
    ("UCB",  "UCB",                          "ENEXT.BE"),
    ("UMI",  "Umicore",                      "ENEXT.BE"),
    ("WDP",  "Warehouses De Pauw",           "ENEXT.BE"),
]

# ==========================================================================
# Finlande — OMX Helsinki
# ==========================================================================

FINLANDE = [
    ("ELISA","Elisa",                        "HEX"),
    ("FORTUM","Fortum",                      "HEX"),
    ("HUH1V","Huhtamaki",                    "HEX"),
    ("KESKOB","Kesko",                       "HEX"),
    ("KNEBV","Kone",                         "HEX"),
    ("METSB","Metsa Board",                  "HEX"),
    ("NDA FI","Nordea Bank",                 "HEX"),
    ("NESTE","Neste",                        "HEX"),
    ("NOKIA","Nokia",                        "HEX"),
    ("ORNBV","Orion",                        "HEX"),
    ("OUT1V","Outokumpu",                    "HEX"),
    ("SAMPO","Sampo",                        "HEX"),
    ("STERV","Stora Enso",                   "HEX"),
    ("TIETO","TietoEVRY",                    "HEX"),
    ("UPM",  "UPM-Kymmene",                  "HEX"),
    ("VALMT","Valmet",                       "HEX"),
    ("WRT1V","Wartsila",                     "HEX"),
]

# ==========================================================================
# Portugal, Autriche, Irlande
# ==========================================================================

PORTUGAL = [
    ("EDP",  "EDP Energias de Portugal",     "BVL"),
    ("EDPR", "EDP Renovaveis",               "BVL"),
    ("GALP", "Galp Energia",                 "BVL"),
    ("JMT",  "Jeronimo Martins",             "BVL"),
    ("NOS",  "NOS SGPS",                     "BVL"),
    ("SON",  "Sonae",                        "BVL"),
]

AUTRICHE = [
    ("ANDR", "Andritz",                      "VSE"),
    ("BG",   "BAWAG Group",                  "VSE"),
    ("EBS",  "Erste Group Bank",             "VSE"),
    ("OMV",  "OMV",                          "VSE"),
    ("RBI",  "Raiffeisen Bank International","VSE"),
    ("VER",  "Verbund",                      "VSE"),
    ("VOE",  "Voestalpine",                  "VSE"),
    ("WIE",  "Wienerberger",                 "VSE"),
]

IRLANDE = [
    ("KRZ",  "Kerry Group",                  "ISE"),
    ("KRX",  "Kingspan Group",               "ISE"),
    ("RY4C", "Ryanair Holdings",             "ISE"),
]


# ==========================================================================
# Assemblage
# ==========================================================================

_BLOCS = [
    ("DE", ALLEMAGNE), ("NL", PAYS_BAS), ("IT", ITALIE), ("ES", ESPAGNE),
    ("BE", BELGIQUE), ("FI", FINLANDE), ("PT", PORTUGAL),
    ("AT", AUTRICHE), ("IE", IRLANDE),
]

EUROPE = []
for pays, bloc in _BLOCS:
    for ticker, nom, bourse in bloc:
        EUROPE.append({
            "ticker": ticker,
            "nom": nom,
            "bourse": bourse,
            "pays": pays,
            "devise": "EUR",
        })


def univers_complet(inclure_sbf120: bool = True) -> list[dict]:
    """
    Univers de trading complet.

    Les valeurs francaises viennent de sbf120.py, qui porte des alias
    verifies a la main. Les autres viennent d'ici, avec des alias
    generes automatiquement (voir matching.py).
    """
    valeurs = []

    if inclure_sbf120:
        from sbf120 import SBF120
        for v in SBF120:
            valeurs.append({
                "ticker": v["ticker"],
                "nom": v["nom"],
                "bourse": "SBF",
                "pays": "FR",
                "devise": "EUR",
                "isin": v.get("isin", ""),
                "curated": True,        # alias verifies manuellement
            })

    vus = {v["ticker"] for v in valeurs}
    for v in EUROPE:
        # Une valeur cotee sur deux places (ArcelorMittal, Stellantis...)
        # n'est conservee qu'une fois, sur sa place principale.
        if v["ticker"] in vus:
            continue
        vus.add(v["ticker"])
        valeurs.append({**v, "curated": False})

    return valeurs


if __name__ == "__main__":
    from collections import Counter

    tout = univers_complet()
    print(f"\nUnivers complet : {len(tout)} valeurs\n")

    par_pays = Counter(v["pays"] for v in tout)
    for pays, n in par_pays.most_common():
        print(f"  {pays}  {n:>4} valeurs")

    par_bourse = Counter(v["bourse"] for v in tout)
    print(f"\nPlaces de cotation : {len(par_bourse)}")
    for b, n in par_bourse.most_common():
        print(f"  {b:<12}{n:>4}")

    devises = Counter(v["devise"] for v in tout)
    print(f"\nDevises : {dict(devises)}")

    cur = sum(1 for v in tout if v.get("curated"))
    print(f"\nAlias verifies a la main : {cur}")
    print(f"Alias generes automatiquement : {len(tout) - cur}")
