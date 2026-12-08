"""
Diagnostic des horodatages.

    python diag_dates.py

Quand toutes les depeches sont jugees "trop anciennes" alors que les
flux publient normalement, le probleme vient du calcul de l'age.

Causes possibles :
  - fuseau horaire absent ou mal interprete dans le flux
  - horloge du PC decalee
  - flux reellement peu actif

Ce script affiche, pour chaque depeche, la date brute telle que publiee,
la date interpretee, et l'age calcule. La comparaison rend l'erreur visible.
"""

import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import config
from matching import rattacher
from news_rss import ENTETES

import requests
import xml.etree.ElementTree as ET


def analyser_flux(url: str, nom: str):
    print(f"\n{nom}")
    print("-" * 88)
    try:
        rep = requests.get(url, headers=ENTETES, timeout=15)
        racine = ET.fromstring(rep.content)
    except Exception as e:
        print(f"  Flux inaccessible : {e}")
        return []

    items = racine.findall(".//item") or racine.findall(
        ".//{http://www.w3.org/2005/Atom}entry")

    if not items:
        print("  Aucune entree dans ce flux.")
        return []

    resultats = []
    maintenant = time.time()

    for el in items[:6]:
        te = el.find("title")
        titre = te.text.strip() if te is not None and te.text else "(sans titre)"

        de = el.find("pubDate")
        brut = de.text.strip() if de is not None and de.text else ""

        if not brut:
            print(f"  [!] Pas de date de publication")
            print(f"      {titre[:70]}")
            continue

        try:
            dt = parsedate_to_datetime(brut)
        except Exception as e:
            print(f"  [!] Date illisible : {brut!r} ({e})")
            continue

        naive = dt.tzinfo is None
        ts = dt.timestamp()
        age_min = (maintenant - ts) / 60

        marque = "OK " if age_min <= config.AGE_MAX_NEWS / 60 else "VIEUX"
        alerte = "  <-- fuseau absent !" if naive else ""

        print(f"  [{marque}] age {age_min:>7.1f} min{alerte}")
        print(f"          brut    : {brut}")
        print(f"          lu      : {dt.astimezone():%d/%m/%Y %H:%M:%S %Z}")
        print(f"          titre   : {titre[:64]}")

        ticker, motif = rattacher(titre)
        print(f"          valeur  : {ticker or '--'} ({motif})")

        resultats.append({"age_min": age_min, "naive": naive,
                          "ticker": ticker, "titre": titre})
    return resultats


def main():
    print("\n" + "=" * 88)
    print("  DIAGNOSTIC DES HORODATAGES")
    print("=" * 88)

    maintenant = time.time()
    print(f"\n  Horloge du PC")
    print(f"    heure locale : {datetime.now():%d/%m/%Y %H:%M:%S}")
    print(f"    heure UTC    : {datetime.now(timezone.utc):%d/%m/%Y %H:%M:%S}")
    print(f"    fuseau       : {datetime.now().astimezone().tzname()}")
    print(f"    epoch        : {maintenant:.0f}")
    print(f"\n  Seuil configure : {config.AGE_MAX_NEWS / 60:.0f} minutes"
          f"  (AGE_MAX_NEWS)")

    tous = []
    for source in config.FLUX_RSS:
        tous.extend(analyser_flux(source["url"], source["nom"]))

    print("\n" + "=" * 88)
    print("  SYNTHESE")
    print("=" * 88)

    if not tous:
        print("\n  Aucune depeche analysable.")
        return

    ages = [r["age_min"] for r in tous]
    naives = sum(1 for r in tous if r["naive"])
    frais = sum(1 for a in ages if a <= config.AGE_MAX_NEWS / 60)
    rattaches = sum(1 for r in tous if r["ticker"])

    print(f"\n  Depeches examinees      : {len(tous)}")
    print(f"  Plus recente            : {min(ages):.1f} min")
    print(f"  Plus ancienne           : {max(ages):.1f} min")
    print(f"  Dans le seuil actuel    : {frais}")
    print(f"  Rattachees a une valeur : {rattaches}")
    if naives:
        print(f"  Sans fuseau horaire     : {naives}  <-- source d'erreur")

    print()
    if naives:
        print("  >>> Certaines dates n'indiquent pas de fuseau horaire.")
        print("      Python les interprete alors comme de l'heure locale,")
        print("      ce qui decale l'age de 1 a 2 heures selon la saison.")
        print("      Correction a apporter dans news_rss.py.")
    elif min(ages) < 0:
        print("  >>> Des depeches ont un age negatif : l'horloge du PC")
        print("      est en retard, ou le flux publie dans le futur.")
    elif frais == 0:
        print(f"  >>> Les dates sont correctes, mais aucune depeche n'a")
        print(f"      moins de {config.AGE_MAX_NEWS / 60:.0f} minutes.")
        print(f"      Le flux est simplement calme en ce moment.")
        print(f"      Envisage d'elargir AGE_MAX_NEWS dans config.py.")
    else:
        print(f"  >>> {frais} depeche(s) passent le filtre d'age.")
        print(f"      Si le bot n'en traite aucune, le blocage est ailleurs")
        print(f"      (rattachement ou deduplication).")
    print()


if __name__ == "__main__":
    main()
