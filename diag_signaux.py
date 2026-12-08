"""
Lecture du journal des signaux.

    python diag_signaux.py            toute la periode
    python diag_signaux.py 3          les 3 derniers jours

Repond a trois questions que seule la donnee peut trancher :

  1. Ou meurent les signaux ? Si la quasi-totalite s'arrete au meme
     endroit, c'est ce filtre-la qu'il faut regarder.

  2. Quelle voie declenche les ordres ? Le projet suppose que c'est la
     confirmation croisee ; le 19/08, c'etait le signal unique dans
     100% des cas.

  3. Les seuils filtrent-ils quelque chose ? Un seuil que 90% des
     depeches franchissent ne filtre rien.

Ce script ne mesure pas encore le rendement a terme — il faudra pour
cela recuperer les cours (yfinance) une fois quelques semaines de
journal accumulees. Il donne l'entonnoir, qui suffit deja a voir si
un reglage se comporte comme prevu.
"""

import csv
import re
import sys
from collections import Counter
from datetime import datetime, timedelta

import config


def charger(jours: int | None = None) -> list[dict]:
    if not config.SIGNAUX_CSV.exists():
        print(f"\n  Aucun journal a {config.SIGNAUX_CSV}")
        print("  Le bot n'a pas encore tourne avec JOURNAL_SIGNAUX active.\n")
        sys.exit(0)

    limite = None
    if jours:
        limite = datetime.now() - timedelta(days=jours)

    with open(config.SIGNAUX_CSV, newline="", encoding="utf-8") as f:
        lignes = list(csv.DictReader(f))

    if limite is None:
        return lignes

    gardees = []
    for l in lignes:
        try:
            if datetime.fromisoformat(l["horodatage"]) >= limite:
                gardees.append(l)
        except ValueError:
            continue
    return gardees


def barre(part: float, largeur: int = 28) -> str:
    plein = int(round(part * largeur))
    return "#" * plein + "." * (largeur - plein)


def section(titre: str):
    print(f"\n{titre}")
    print("-" * 70)


def main():
    jours = int(sys.argv[1]) if len(sys.argv) > 1 else None
    lignes = charger(jours)

    if not lignes:
        print("\n  Journal vide sur la periode demandee.\n")
        return

    debut = lignes[0]["horodatage"][:16].replace("T", " ")
    fin = lignes[-1]["horodatage"][:16].replace("T", " ")

    print("\n" + "=" * 70)
    print("  JOURNAL DES SIGNAUX")
    print("=" * 70)
    print(f"  Periode  : {debut}  ->  {fin}")
    print(f"  Signaux  : {len(lignes)}")

    # ---- 1. Entonnoir ----
    issues = Counter(l["issue"] for l in lignes)
    section("1. Devenir des signaux")
    for issue in ("ordre", "refus", "ignore"):
        n = issues.get(issue, 0)
        part = n / len(lignes)
        print(f"  {issue:<10}{n:>6}  {part:>6.1%}  {barre(part)}")

    # ---- 2. Ou meurent-ils ----
    section("2. Motifs, du plus frequent au plus rare")

    def famille(motif: str) -> str:
        """Regroupe les motifs qui ne different que par leurs chiffres."""
        base = motif.split(" (")[0].split(" :")[0]
        return re.sub(r"[-+]?\d[\d.,]*", "N", base).strip()

    motifs = Counter(famille(l["motif"]) for l in lignes
                     if l["issue"] != "ordre")
    for motif, n in motifs.most_common(12):
        print(f"  {n:>6}  {n/len(lignes):>6.1%}  {motif[:54]}")

    # ---- 3. Les ordres ----
    ordres = [l for l in lignes if l["issue"] == "ordre"]
    section(f"3. Ordres passes ({len(ordres)})")
    if not ordres:
        print("  Aucun ordre sur la periode.")
    else:
        uniques = sum(1 for l in ordres if "unique" in l["motif"])
        montant = sum(float(l["montant"] or 0) for l in ordres)
        frais = sum(config.frais_aller_retour(float(l["montant"] or 0))
                    for l in ordres)
        print(f"  Par signal unique       : {uniques} "
              f"({uniques/len(ordres):.0%})")
        print(f"  Par confirmation croisee: {len(ordres)-uniques} "
              f"({(len(ordres)-uniques)/len(ordres):.0%})")
        print(f"  Montant engage cumule   : {montant:,.0f} EUR")
        print(f"  Frais aller-retour dus  : {frais:,.2f} EUR")
        print(f"  Il faut donc une derive moyenne de "
              f"{frais/montant:+.3%} par ligne pour rentrer dans ses frais.")

        descr = sum(1 for l in ordres if l["descriptif"] == "1")
        if descr:
            print(f"  Dont depeches descriptives : {descr} "
                  f"({descr/len(ordres):.0%})")

        # Separation indispensable : le short n'est actif qu'en paper.
        # Seuls les trades longs prefigurent ce que fera le bot avec de
        # l'argent reel. Melanger les deux populations donnerait une
        # mesure qui ne se transpose pas.
        longs = [l for l in ordres if l["sens"] == "LONG"]
        shorts = [l for l in ordres if l["sens"] == "SHORT"]
        if shorts:
            print(f"\n  Repartition par sens :")
            print(f"    LONG  : {len(longs):>3} ordre(s), "
                  f"{sum(float(l['montant'] or 0) for l in longs):>9,.0f} EUR"
                  f"   <- seul sous-ensemble transposable au reel")
            print(f"    SHORT : {len(shorts):>3} ordre(s), "
                  f"{sum(float(l['montant'] or 0) for l in shorts):>9,.0f} EUR"
                  f"   <- paper uniquement")
            if not longs:
                print("\n    Aucun ordre long : la campagne ne dit pour l'instant")
                print("    RIEN de ce que ferait le bot en compte reel.")

    # ---- 4. Les seuils filtrent-ils ? ----
    section("4. Selectivite des seuils")
    conf = sorted(float(l["confiance"]) for l in lignes)
    if conf:
        seuils = sorted({config.MIN_CONFIDENCE, 0.80, 0.90,
                         config.SIGNAL_UNIQUE_CONFIANCE_MIN, 0.95, 0.99})
        for seuil in seuils:
            au_dessus = sum(1 for c in conf if c >= seuil)
            print(f"  confiance >= {seuil:.2f} : {au_dessus:>6} "
                  f"({au_dessus/len(conf):>5.1%})")
        med = conf[len(conf) // 2]
        print(f"\n  Mediane : {med:.3f}")
        print("  Un seuil franchi par la plupart des depeches ne filtre rien.")

    # ---- 5. Repartition ----
    section("5. Repartition")
    niveaux = Counter(l["niveau"] for l in lignes)
    for niv in ("tres_positif", "positif", "neutre", "negatif", "tres_negatif"):
        n = niveaux.get(niv, 0)
        if n:
            print(f"  {niv:<16}{n:>6}  {n/len(lignes):>6.1%}")

    langues = Counter(l["langue"] for l in lignes)
    print(f"\n  Langues : " + ", ".join(f"{k} {v}" for k, v in langues.most_common()))

    tickers = Counter(l["ticker"] for l in lignes)
    print(f"  Valeurs distinctes : {len(tickers)}")
    print("  Les plus citees    : " +
          ", ".join(f"{t} ({n})" for t, n in tickers.most_common(8)))

    sources = Counter(l["source"] for l in lignes if l["issue"] == "ordre")
    if sources:
        print("\n  Sources ayant declenche un ordre :")
        for s, n in sources.most_common(8):
            print(f"    {n:>4}  {s}")

    print("\n" + "=" * 70)
    print(f"  Journal complet : {config.SIGNAUX_CSV}")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    main()
