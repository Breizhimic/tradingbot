"""
Distribution des scores de sentiment et de confiance.

    python diag_confiance.py

Repond a deux questions concretes :

  1. Le seuil SIGNAL_UNIQUE_CONFIANCE_MIN filtre-t-il vraiment quelque chose ?
     Si la plupart des depeches depassent deja 90% de confiance, la regle
     du signal unique ne selectionne rien : elle supprime purement et
     simplement la confirmation croisee.

  2. Pourquoi le bot ne prend-il aucune position ?
     Le script rejoue le parcours complet sur les depeches du moment et
     montre a quelle etape les signaux disparaissent.

Le modele est charge en memoire : compter une minute au premier lancement.
"""

import time
from collections import Counter

import config
from matching import rattacher
from news_rss import lire_flux, NewsItem
from sentiment import MoteurSentiment, LIBELLES


def titre(t):
    print(f"\n{t}")
    print("-" * 78)


def collecter() -> list[dict]:
    """Recupere les depeches courantes de toutes les sources."""
    tous = []
    for source in config.FLUX_RSS:
        articles = lire_flux(source["url"], source["nom"])
        tous.extend(articles)
        time.sleep(0.3)
    return tous


def main():
    print("\n" + "=" * 78)
    print("  DISTRIBUTION DES SENTIMENTS ET DES CONFIANCES")
    print("=" * 78)

    titre("1. Collecte")
    print(f"  Interrogation de {len(config.FLUX_RSS)} sources...")
    bruts = collecter()
    print(f"  {len(bruts)} depeche(s) recuperee(s)")

    # Filtrage identique a celui du bot, deduplication comprise.
    # Sans elle, un meme article repris par plusieurs flux compterait
    # plusieurs fois et donnerait l'illusion d'une confirmation croisee.
    from news_rss import Deduplicateur

    retenues = []
    compteurs = Counter()
    empreintes_vues = set()

    for a in bruts:
        ticker, motif = rattacher(a["titre"], a.get("resume", ""))
        if ticker is None:
            compteurs[motif] += 1
            continue
        if time.time() - a["timestamp"] > config.AGE_MAX_NEWS:
            compteurs["trop ancienne"] += 1
            continue

        emp = Deduplicateur.empreinte(ticker, a["titre"])
        if emp in empreintes_vues:
            compteurs["doublon"] += 1
            continue
        empreintes_vues.add(emp)

        retenues.append((ticker, a, motif))

    print(f"  {len(retenues)} depeche(s) exploitable(s)")
    for motif, n in compteurs.most_common():
        print(f"    ecartees — {motif:<26}{n:>4}")

    descriptives = sum(1 for _, _, m in retenues if m == "titre descriptif")
    if descriptives:
        print(f"\n  Dont {descriptives} depeche(s) descriptive(s) : elles rendent")
        print(f"  compte d'un mouvement deja survenu (traitement : "
              f"{config.TRAITEMENT_DESCRIPTIF}).")

    if not retenues:
        print("\n  Aucune depeche a analyser. Relance en seance.")
        return

    titre("2. Chargement des modeles")
    moteur = MoteurSentiment()
    moteur.charger()

    titre("3. Analyse")
    analyses = []
    for ticker, a, motif in retenues:
        news = NewsItem(
            ticker=ticker, titre=a["titre"], resume=a.get("resume", ""),
            source=a["source"], url=a.get("url", ""),
            timestamp=a["timestamp"], empreinte="",
            descriptif=(motif == "titre descriptif"),
        )
        analyses.append(moteur.analyser(news))

    # ---- Repartition des niveaux ----
    niveaux = Counter(x.niveau for x in analyses)
    print(f"  {len(analyses)} depeche(s) analysee(s)\n")
    print(f"  {'Niveau':<16}{'Nombre':>8}{'Part':>8}")
    print("  " + "-" * 32)
    for n in ["tres_positif", "positif", "neutre", "negatif", "tres_negatif"]:
        c = niveaux.get(n, 0)
        pct = 100 * c / len(analyses)
        barre = "#" * int(pct / 4)
        print(f"  {LIBELLES[n]:<16}{c:>8}{pct:>7.0f}%  {barre}")

    non_neutres = sum(1 for x in analyses if x.niveau != "neutre")
    print(f"\n  Depeches non neutres : {non_neutres}/{len(analyses)}"
          f"  ({100*non_neutres/len(analyses):.0f}%)")
    print("  Seules celles-ci peuvent declencher un ordre.")

    # ---- Distribution de la confiance ----
    titre("4. Confiance du modele")
    print("  Attention : c'est la certitude du MODELE dans sa propre")
    print("  classification, pas la fiabilite de l'information.\n")

    tranches = [(0.0, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.9),
                (0.9, 0.95), (0.95, 1.01)]
    print(f"  {'Tranche':<14}{'Nombre':>8}{'Part':>8}")
    print("  " + "-" * 32)
    for bas, haut in tranches:
        c = sum(1 for x in analyses if bas <= x.confiance < haut)
        pct = 100 * c / len(analyses)
        barre = "#" * int(pct / 4)
        print(f"  {bas:.0%} - {haut if haut <= 1 else 1:.0%}      "
              f"{c:>6}{pct:>7.0f}%  {barre}")

    seuil = config.SIGNAL_UNIQUE_CONFIANCE_MIN
    au_dessus = sum(1 for x in analyses if x.confiance >= seuil)
    print(f"\n  Au-dessus de {seuil:.0%} : {au_dessus}/{len(analyses)}"
          f"  ({100*au_dessus/len(analyses):.0f}%)")

    if au_dessus / len(analyses) > 0.5:
        print("\n  >>> Plus de la moitie des depeches depassent ce seuil.")
        print("      La regle du signal unique ne filtre presque rien :")
        print("      elle revient a supprimer la confirmation croisee.")
        print("      Releve SIGNAL_UNIQUE_CONFIANCE_MIN dans config.py.")
    elif au_dessus == 0:
        print("\n  >>> Aucune depeche n'atteint ce seuil.")
        print("      La regle du signal unique ne se declenchera jamais.")
        print("      Abaisse SIGNAL_UNIQUE_CONFIANCE_MIN dans config.py.")
    else:
        print("\n  >>> Le seuil est selectif. C'est ce qu'on veut.")

    # ---- Ce qui declencherait un ordre ----
    titre("5. Depeches qui declencheraient un ordre")

    eligibles_uniques = [
        x for x in analyses
        if x.niveau in config.SIGNAL_UNIQUE_NIVEAUX
        and x.confiance >= seuil
    ]
    print(f"  Signal unique (position reduite) : {len(eligibles_uniques)}")
    for x in eligibles_uniques[:10]:
        marque = "[desc]" if x.news.descriptif else "      "
        print(f"    {marque} {x.news.ticker:<7}{x.libelle:<14}"
              f"conf {x.confiance:.0%}  {x.news.titre[:40]}")
    if any(x.news.descriptif for x in eligibles_uniques):
        print("\n    [desc] = depeche descriptive : le mouvement a deja eu lieu.")
        print("            Position encore reduite (traitement "
              f"'{config.TRAITEMENT_DESCRIPTIF}').")

    # Confirmation croisee : compter les valeurs citees plusieurs fois
    par_ticker = Counter(x.news.ticker for x in analyses
                         if x.niveau != "neutre"
                         and x.confiance >= config.MIN_CONFIDENCE)
    confirmables = {t: n for t, n in par_ticker.items()
                    if n >= config.CONFIRMATION_REQUISE}
    print(f"\n  Valeurs avec {config.CONFIRMATION_REQUISE}+ depeches "
          f"concordantes : {len(confirmables)}")
    for t, n in list(confirmables.items())[:10]:
        print(f"    {t:<7}{n} depeches")

    # ---- Conclusion ----
    titre("CONCLUSION")
    total_ordres = len(eligibles_uniques) + len(confirmables)
    if total_ordres == 0:
        print("  Aucun ordre ne serait declenche sur cet echantillon.")
        print()
        print("  Causes possibles, par ordre de frequence :")
        print(f"    - trop de depeches neutres "
              f"({niveaux.get('neutre', 0)}/{len(analyses)})")
        print(f"    - confiance sous le seuil general "
              f"({config.MIN_CONFIDENCE:.0%})")
        print("    - pas assez de depeches sur une meme valeur")
        print()
        print("  Leviers, du moins risque au plus risque :")
        print("    1. attendre — le flux d'actualite est irregulier")
        print("    2. elargir CONFIRMATION_WINDOW (plus de temps pour recouper)")
        print("    3. abaisser MIN_CONFIDENCE")
        print("    4. abaisser SIGNAL_UNIQUE_CONFIANCE_MIN")
        print("    5. abaisser les seuils de sentiment (SENTIMENT_THRESHOLDS)")
    else:
        print(f"  {total_ordres} ordre(s) potentiel(s) sur cet echantillon :")
        print(f"    {len(eligibles_uniques)} sur signal unique (position reduite)")
        print(f"    {len(confirmables)} sur confirmation croisee (position pleine)")

    print("\n" + "=" * 78 + "\n")


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.WARNING,
                        format="%(levelname)s | %(message)s")
    main()
