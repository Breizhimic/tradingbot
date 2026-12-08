"""
Diagnostic des flux d'actualites.

    python diag_rss.py

Interroge chaque flux configure, montre ce qu'il renvoie, et simule
le parcours complet d'une depeche : rattachement a une valeur,
filtrage macro, controle de fraicheur.

A lancer quand le bot ne recoit rien, ou apres avoir ajoute une source.
"""

import time
from collections import Counter
from datetime import datetime

import config
from matching import rattacher, toutes_les_valeurs
from news_rss import lire_flux


def titre(t):
    print(f"\n{t}")
    print("-" * 78)


def main():
    print("\n" + "=" * 78)
    print("  DIAGNOSTIC DES FLUX D'ACTUALITES")
    print("=" * 78)

    tous = []
    sante = {}

    generalistes = [s for s in config.FLUX_RSS if not s.get("cible")]
    ciblees = [s for s in config.FLUX_RSS if s.get("cible")]

    titre("1. Fils generalistes")
    for source in generalistes:
        t0 = time.time()
        articles = lire_flux(source["url"], source["nom"])
        duree = time.time() - t0
        sante[source["nom"]] = len(articles)
        etat = "OK " if articles else "KO "
        print(f"  [{etat}] {source['nom']:<24} {len(articles):>3} article(s)"
              f"   {duree:>5.1f}s   (relu toutes les "
              f"{source.get('periode', 60)}s)")
        tous.extend(articles)

    if ciblees:
        titre("2. Requetes ciblees par societe")
        print(f"  {len(ciblees)} lots couvrant les 120 valeurs.")
        print(f"  Le bot en interroge {config.LOTS_CIBLES_PAR_CYCLE} par cycle ;")
        print(f"  ici on les teste tous, ce qui prend une minute environ.\n")
        for source in ciblees:
            t0 = time.time()
            articles = lire_flux(source["url"], source["nom"])
            duree = time.time() - t0
            sante[source["nom"]] = len(articles)
            etat = "OK " if articles else "KO "
            print(f"  [{etat}] {source['nom']:<12} {len(articles):>3} article(s)"
                  f"  {duree:>5.1f}s   {source.get('tickers','')[:44]}")
            tous.extend(articles)
            time.sleep(0.5)

    actives = sum(1 for c in sante.values() if c > 0)
    print(f"\n  {actives}/{len(config.FLUX_RSS)} source(s) active(s), "
          f"{len(tous)} depeche(s) au total")

    if not tous:
        print("\n  Aucune depeche recuperee. Verifie ta connexion internet,")
        print("  ou remplace les URLs dans config.py (FLUX_RSS).")
        return

    # ---------------------------------------------------------------
    titre("3. Parcours d'une depeche dans le bot")

    compteurs = Counter()
    rattachees = []
    rejetees_macro = []
    non_reconnues = []
    hors_sujet = []

    for a in tous:
        ticker, motif = rattacher(a["titre"], a.get("resume", ""))
        age_h = (time.time() - a["timestamp"]) / 3600

        if ticker is None:
            if motif == "depeche macro":
                compteurs["macro"] += 1
                rejetees_macro.append(a["titre"])
            elif motif == "hors sujet financier":
                compteurs["hors_sujet"] += 1
                hors_sujet.append(a["titre"])
            else:
                compteurs["non_reconnue"] += 1
                non_reconnues.append(a["titre"])
            continue

        if age_h * 3600 > config.AGE_MAX_NEWS:
            compteurs["trop_ancienne"] += 1
            continue

        compteurs["retenue"] += 1
        rattachees.append((ticker, a, age_h))

    total = len(tous)
    print(f"  Depeches lues              : {total}")
    print(f"    rattachees et fraiches   : {compteurs['retenue']:>4}"
          f"   <-- traitees par le bot")
    print(f"    trop anciennes           : {compteurs['trop_ancienne']:>4}"
          f"   (seuil : {config.AGE_MAX_NEWS // 60} min)")
    print(f"    macro / marche general   : {compteurs['macro']:>4}"
          f"   (ecartees volontairement)")
    print(f"    societe citee, hors sujet: {compteurs['hors_sujet']:>4}"
          f"   (programmes TV, sport, faits divers)")
    print(f"    aucune valeur reconnue   : {compteurs['non_reconnue']:>4}")

    if hors_sujet:
        titre("3bis. Ecartees : societe citee sans portee financiere")
        print("  Ces depeches nomment une valeur du SBF 120 mais ne parlent")
        print("  pas de son cours. Sans ce filtre, le bot traderait dessus.\n")
        for t in hors_sujet[:12]:
            print(f"    {t[:70]}")
        if len(hors_sujet) > 12:
            print(f"    ... et {len(hors_sujet) - 12} autre(s)")

    # ---------------------------------------------------------------
    if rattachees:
        titre("4. Depeches qui seraient traitees")
        for ticker, a, age_h in sorted(rattachees, key=lambda x: x[2])[:20]:
            dt = datetime.fromtimestamp(a["timestamp"])
            print(f"  {ticker:<7} {dt:%H:%M}  ({age_h*60:>4.0f} min)  "
                  f"{a['titre'][:52]}")
            print(f"          {a['source']}")

        valeurs = Counter(t for t, _, _ in rattachees)
        print(f"\n  Valeurs concernees : "
              f"{', '.join(f'{v}({n})' for v, n in valeurs.most_common(12))}")

    # ---------------------------------------------------------------
    if non_reconnues:
        titre("5. Depeches non rattachees")
        print("  Ces titres ne correspondent a aucune valeur du SBF 120.")
        print("  Si tu y vois une societe de l'indice, son nom manque")
        print("  dans le dictionnaire ALIAS de matching.py.\n")
        for t in non_reconnues[:15]:
            print(f"    {t[:72]}")
        if len(non_reconnues) > 15:
            print(f"    ... et {len(non_reconnues) - 15} autre(s)")

    # ---------------------------------------------------------------
    titre("CONCLUSION")

    if compteurs["retenue"] == 0:
        if compteurs["trop_ancienne"] > 0:
            print("  Des depeches arrivent, mais toutes sont trop anciennes.")
            print(f"  C'est normal hors seance. Le seuil actuel est de "
                  f"{config.AGE_MAX_NEWS // 60} minutes")
            print("  (AGE_MAX_NEWS dans config.py).")
        else:
            print("  Aucune depeche exploitable. Verifie le dictionnaire ALIAS")
            print("  dans matching.py et la liste FLUX_RSS dans config.py.")
    else:
        rythme = compteurs["retenue"]
        print(f"  {rythme} depeche(s) exploitable(s) sur ce passage.")
        print(f"  Le bot relit les flux toutes les {config.RSS_INTERVALLE}s.")
        print()
        print(f"  Rappel : un ordre exige {config.CONFIRMATION_REQUISE} sources")
        print(f"  distinctes sur la meme valeur en {config.CONFIRMATION_WINDOW}s.")
        print("  C'est volontairement selectif — peu d'ordres, mieux fondes.")

    print("\n" + "=" * 78 + "\n")


if __name__ == "__main__":
    main()
