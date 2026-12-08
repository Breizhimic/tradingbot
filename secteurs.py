"""
Classification sectorielle de l'univers.

Sert a limiter la concentration : sans elle, le bot peut ouvrir vingt
positions sur des banques le jour ou la BCE s'exprime. Les nouvelles
sectorielles arrivent groupees, et les cours d'un meme secteur bougent
ensemble — la diversification apparente serait alors illusoire.

Classification volontairement grossiere : une dizaine de familles suffit
a eviter la concentration. Une granularite plus fine n'apporterait rien
et multiplierait les erreurs de classement.

Une valeur non classee tombe dans "Autre", qui a sa propre limite.
"""

SECTEURS = {
    # ---------------- Banques et assurance ----------------
    "Finance": [
        # France
        "BNP", "ACA", "GLE", "CS", "SCR", "AMUN", "COFA", "TKO", "LTA",
        # Allemagne
        "DBK", "CBK", "ALV", "MUV2", "HNR1", "DB1",
        # Italie
        "ISP", "UCG", "BAMI", "BPE", "BMED", "BGN", "FBK", "MB", "G", "UNI",
        # Espagne
        "SAN", "BBVA", "CABK", "SAB", "BKT", "MAP",
        # Benelux / autres
        "INGA", "ABN", "NN", "ASRNL", "AGS", "KBC", "GBLB", "SOF", "ACKB",
        "NDA FI", "SAMPO", "EBS", "RBI", "BG",
    ],

    # ---------------- Energie et services aux collectivites ----------------
    "Energie": [
        "TTE", "ENGI", "EDF", "VIE", "RUI", "GTT", "TE", "CGG", "MAU", "VK",
        "EOAN", "RWE", "UN01", "ENR",
        "ENEL", "ENI", "SRG", "TRN", "IG", "A2A", "HER", "ERG", "SPM", "TEN",
        "IBE", "ELE", "REP", "NTGY", "ENG", "RED", "ANE", "SLR",
        "EDP", "EDPR", "GALP", "OMV", "VER", "FORTUM", "NESTE", "ELI",
    ],

    # ---------------- Industrie et biens d'equipement ----------------
    "Industrie": [
        "AIR", "SAF", "HO", "ALO", "SU", "LR", "NEX", "MERY", "EXE", "ATE",
        "SPIE", "BVI", "ELIS", "JCQ", "SFPI",
        "SIE", "MTX", "RHM", "TKA", "G1A", "KGX", "JUN3", "HOT", "ANDR",
        "VOE", "WIE", "NDA",
        "LDO", "PRY", "IP", "IVG", "BZU",
        "ACS", "ANA", "FER", "SCYR", "IDR",
        "KNEBV", "WRT1V", "VALMT", "OUT1V", "AALB", "ARCAD", "BAMNB", "TWEKA",
        "KRX", "AMG", "APAM", "MT",
    ],

    # ---------------- Technologie ----------------
    "Technologie": [
        "CAP", "DSY", "STMPA", "SOI", "WLN", "ATO", "SOP", "INF", "EQS",
        "ID", "OVH", "XFAB", "UBI", "LOCAL",
        "SAP", "IFX", "AIXA", "BC8", "NEM",
        "STM", "NEXI",
        "AMS",
        "ASML", "ASM", "BESI", "ADYEN", "PRX", "TKWY", "NOKIA", "TIETO",
        "MELE", "BAR",
    ],

    # ---------------- Sante et pharmacie ----------------
    "Sante": [
        "SAN", "EL", "IPN", "BIM", "VIRP", "DBV", "NANO", "VLA", "MEDCL",
        "ERF", "ORP", "CLARI",
        "BAYN", "MRK", "FRE", "FME", "SRT3", "QIA", "AFX", "GXI",
        "REC", "DIA", "AMP",
        "GRF", "ROVI",
        "UCB", "ARGX", "PHARM", "ORNBV",
    ],

    # ---------------- Consommation et distribution ----------------
    "Consommation": [
        "MC", "RMS", "KER", "OR", "RI", "RCO", "BN", "CA", "CO", "SW", "SK",
        "BB", "FDR", "SAVE", "TRI", "BEN", "ELIOR", "FDJ", "AC",
        "ADS", "PUM", "BEI", "HEN3", "SY1", "ZAL", "RAA",
        "MONC", "CPR",
        "ITX", "PUIG", "LOG",
        "AD", "HEIA", "UNA", "JDEP", "CRBN", "COLR", "LOTB", "ABI",
        "KRZ", "JMT", "SON", "KESKOB",
    ],

    # ---------------- Automobile et equipementiers ----------------
    "Automobile": [
        "RNO", "STLAP", "ML", "PLX",
        "BMW", "MBG", "VOW3", "PAH3", "P911", "CON", "DTG", "HLE",
        "PIRC",
    ],

    # ---------------- Materiaux et chimie ----------------
    "Materiaux": [
        "AI", "AKE", "SGO", "NK", "ERA", "VCT", "VRLA", "CRI",
        "BAS", "1COV", "EVK", "LXS", "WCH", "SDF", "HEI", "BNR",
        "SOLB", "SYENS", "UMI", "DSFIR", "IMCD", "OCI",
        "STERV", "UPM", "METSB", "HUH1V",
    ],

    # ---------------- Immobilier ----------------
    "Immobilier": [
        "URW", "GFC", "COV", "LI", "NXI", "ALTA", "KOF",
        "VNA", "LEG", "TEG",
        "MRL", "COL",
        "AED", "COFB", "WDP",
    ],

    # ---------------- Telecoms et medias ----------------
    "Telecoms": [
        "ORA", "PUB", "TEP", "VIV", "TFI", "MMT", "DEC", "ETL", "SESG",
        "DTE",
        "TIT", "INW",
        "TEF", "CLNX",
        "KPN", "REN", "WKL", "PROX", "NOS", "ELISA",
    ],

    # ---------------- Transport et infrastructure ----------------
    "Transport": [
        "ADP", "DG", "FGR", "GET", "RXL", "BOL", "ALD",
        "DPW", "LHA", "FRA",
        "PST",
        "AENA", "IAG",
        "RY4C", "VPK", "SBMO", "FUR", "RAND", "LIGHT", "EXO", "DIE",
    ],
}

# Rattachements complementaires
SECTEURS["Materiaux"].append("AKZA")        # Akzo Nobel, peintures
SECTEURS["Finance"].append("AZM")           # Azimut, gestion d'actifs
SECTEURS["Consommation"].extend(["CDA", "EDEN"])   # Compagnie des Alpes, Edenred
SECTEURS["Industrie"].append("EN")          # Bouygues, construction
SECTEURS["Technologie"].append("IPS")       # Ipsos, etudes
SECTEURS["Sante"].extend(["PHIA", "SHL"])   # Philips, Siemens Healthineers


# Index inverse : ticker -> secteur
TICKER_SECTEUR = {}
for secteur, tickers in SECTEURS.items():
    for t in tickers:
        # Une valeur peut apparaitre dans deux listes (Sanofi en Sante et
        # Banco Santander en Finance partagent le ticker "SAN" selon la
        # place). Le premier secteur rencontre fait foi.
        TICKER_SECTEUR.setdefault(t, secteur)


def secteur(ticker: str) -> str:
    """Secteur d'une valeur, ou 'Autre' si non classee."""
    return TICKER_SECTEUR.get(ticker, "Autre")


def repartition(tickers) -> dict[str, int]:
    """Compte les valeurs par secteur."""
    d = {}
    for t in tickers:
        s = secteur(t)
        d[s] = d.get(s, 0) + 1
    return d


if __name__ == "__main__":
    from univers_global import TICKERS

    rep = repartition(TICKERS)
    total = sum(rep.values())
    print(f"\nUnivers : {total} valeurs reparties en {len(rep)} secteurs\n")
    for s, n in sorted(rep.items(), key=lambda x: -x[1]):
        barre = "#" * (n // 2)
        print(f"  {s:<15}{n:>4}  {barre}")

    non_classees = [t for t in TICKERS if t not in TICKER_SECTEUR]
    if non_classees:
        print(f"\nNon classees ({len(non_classees)}) — secteur 'Autre' :")
        print("  " + ", ".join(sorted(non_classees)[:30]))
        if len(non_classees) > 30:
            print(f"  ... et {len(non_classees) - 30} autres")
