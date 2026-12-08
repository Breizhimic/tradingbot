"""
Diagnostic du flux d'actualites Finnhub.

A lancer quand le bot ne recoit aucune news :

    python diag_news.py

Le script interroge Finnhub directement, sans passer par le bot, et
montre exactement ce que l'API repond pour les valeurs francaises.
Il indique ensuite a quelle etape les news seraient filtrees.
"""

import os
import sys
import time
from collections import Counter
from datetime import datetime, timedelta

import requests

try:
    from dotenv import load_dotenv
    from pathlib import Path
    load_dotenv(Path(__file__).parent / ".env", override=False)
except ImportError:
    pass

from sbf120 import SBF120, resoudre_ticker

CLE = os.getenv("FINNHUB_API_KEY", "")
BASE = "https://finnhub.io/api/v1"

# Echantillon representatif : grosses capitalisations tres suivies
ECHANTILLON = ["TTE", "MC", "SAN", "BNP", "AI", "OR", "AIR", "SU"]


def titre(t):
    print(f"\n{t}")
    print("-" * 72)


def test_cle():
    titre("1. Validite de la cle")
    if not CLE:
        print("  ECHEC : aucune cle trouvee.")
        sys.exit(1)
    print(f"  Cle : {CLE[:4]}...{CLE[-4:]}")

    r = requests.get(f"{BASE}/quote", params={"symbol": "AAPL", "token": CLE}, timeout=10)
    if r.status_code == 200:
        print(f"  OK : l'API repond (test sur AAPL -> {r.json().get('c')} USD)")
        return True
    print(f"  ECHEC : code {r.status_code} — {r.text[:200]}")
    return False


def test_cotation_francaise():
    titre("2. Cotations des valeurs francaises")
    print("  Verifie si Finnhub connait les symboles Euronext Paris.\n")
    connus = 0
    for t in ECHANTILLON:
        info = next(v for v in SBF120 if v["ticker"] == t)
        sym = info["finnhub"]
        try:
            r = requests.get(f"{BASE}/quote",
                             params={"symbol": sym, "token": CLE}, timeout=10)
            if r.status_code == 200:
                c = r.json().get("c", 0)
                if c and c > 0:
                    print(f"  {sym:<12} {c:>10.2f}   OK")
                    connus += 1
                else:
                    print(f"  {sym:<12} {'--':>10}   cours vide")
            else:
                print(f"  {sym:<12} {'--':>10}   code {r.status_code}")
        except requests.RequestException as e:
            print(f"  {sym:<12} erreur : {e}")
        time.sleep(1.1)
    print(f"\n  Resultat : {connus}/{len(ECHANTILLON)} valeurs cotees")
    return connus


def test_news():
    titre("3. Actualites par valeur (endpoint company-news)")

    aujourdhui = datetime.utcnow().date()
    debut = aujourdhui - timedelta(days=7)
    print(f"  Fenetre interrogee : {debut} -> {aujourdhui}\n")

    total_articles = 0
    ages = []
    sources = Counter()
    exemples = []
    rattachement_ok = 0

    for t in ECHANTILLON:
        info = next(v for v in SBF120 if v["ticker"] == t)
        sym = info["finnhub"]
        try:
            r = requests.get(
                f"{BASE}/company-news",
                params={"symbol": sym, "from": debut.isoformat(),
                        "to": aujourdhui.isoformat(), "token": CLE},
                timeout=15,
            )
            if r.status_code != 200:
                print(f"  {sym:<12} code {r.status_code} — {r.text[:80]}")
                time.sleep(1.1)
                continue

            articles = r.json()
            n = len(articles)
            total_articles += n
            print(f"  {sym:<12} {n:>4} article(s) sur 7 jours")

            for a in articles:
                ts = float(a.get("datetime") or 0)
                if ts:
                    ages.append((time.time() - ts) / 3600)
                sources[a.get("source", "?")] += 1
                cible = a.get("related") or sym
                if resoudre_ticker(cible) or resoudre_ticker(a.get("headline", "")):
                    rattachement_ok += 1
                if len(exemples) < 5 and a.get("headline"):
                    exemples.append((sym, a))

        except requests.RequestException as e:
            print(f"  {sym:<12} erreur : {e}")
        time.sleep(1.1)

    print(f"\n  Total : {total_articles} article(s) sur {len(ECHANTILLON)} valeurs")

    if total_articles == 0:
        print("\n  >>> Finnhub ne renvoie AUCUNE actualite pour ces valeurs.")
        print("      La couverture des actions europeennes est insuffisante")
        print("      sur ce plan. Il faut une autre source (voir conclusion).")
        return {"total": 0}

    # Fraicheur — c'est le point critique
    if ages:
        recents_2h = sum(1 for a in ages if a <= 2)
        recents_24h = sum(1 for a in ages if a <= 24)
        print(f"\n  Fraicheur des articles :")
        print(f"    moins de 2h   : {recents_2h:>4}  <-- seuls ceux-la passent le filtre du bot")
        print(f"    moins de 24h  : {recents_24h:>4}")
        print(f"    plus ancien   : {len(ages) - recents_24h:>4}")
        print(f"    age median    : {sorted(ages)[len(ages)//2]:.1f} h")

    print(f"\n  Rattachement a une valeur du SBF 120 : "
          f"{rattachement_ok}/{total_articles}")

    print(f"\n  Principales sources :")
    for s, n in sources.most_common(6):
        print(f"    {s:<28} {n:>4}")

    if exemples:
        print(f"\n  Exemples d'articles :")
        for sym, a in exemples:
            dt = datetime.fromtimestamp(float(a.get("datetime") or 0))
            print(f"    [{sym}] {dt:%d/%m %H:%M} — {a.get('headline','')[:70]}")
            print(f"           source : {a.get('source','?')} | "
                  f"related : {a.get('related','(vide)')}")

    return {
        "total": total_articles,
        "recents_2h": sum(1 for a in ages if a <= 2) if ages else 0,
        "rattaches": rattachement_ok,
    }


def test_websocket_news():
    titre("4. WebSocket news (disponibilite sur le plan gratuit)")
    print("  Le WebSocket news de Finnhub est une fonction payante sur")
    print("  la plupart des plans. La connexion reussit, mais aucune")
    print("  donnee n'est poussee — ce qui explique un silence total")
    print("  sans le moindre message d'erreur.")
    print("\n  C'est coherent avec ce que tu observes : 'WebSocket Finnhub")
    print("  connecte' puis plus rien.")


def conclusion(res_news, nb_cotes):
    titre("CONCLUSION")

    if res_news.get("total", 0) == 0:
        print("  Finnhub ne couvre pas les actualites des valeurs francaises")
        print("  sur le plan gratuit. Le bot ne recevra jamais rien ainsi.")
        print("\n  Options :")
        print("    1. Ajouter une source RSS francaise (Boursorama, Les Echos,")
        print("       ABC Bourse) — gratuit, bonne couverture SBF 120")
        print("    2. Passer a Marketaux ou EODHD (~20 EUR/mois), meilleure")
        print("       couverture Europe")
        print("\n  L'option 1 est la plus sensee pour continuer les tests.")
    elif res_news.get("recents_2h", 0) == 0:
        print("  Finnhub renvoie bien des articles, mais AUCUN de moins de 2h.")
        print("  Le filtre de fraicheur du bot les rejette donc tous,")
        print("  silencieusement.")
        print("\n  Deux corrections a faire :")
        print("    1. Elargir la fenetre de fraicheur (config)")
        print("    2. Journaliser les rejets, pour ne plus avoir de silence")
        print("       inexplicable")
    else:
        print(f"  Finnhub fournit {res_news['recents_2h']} article(s) recent(s).")
        print("  Le flux devrait fonctionner. Si le bot ne recoit rien,")
        print("  le probleme est dans le rattachement ou le polling.")

    if nb_cotes == 0:
        print("\n  A noter : aucune cotation francaise non plus. Les prix")
        print("  viendront d'IBKR, ce n'est donc pas bloquant.")


if __name__ == "__main__":
    print("\n" + "=" * 72)
    print("  DIAGNOSTIC DU FLUX D'ACTUALITES")
    print("=" * 72)

    if not test_cle():
        sys.exit(1)
    nb = test_cotation_francaise()
    res = test_news()
    test_websocket_news()
    conclusion(res, nb)
    print("\n" + "=" * 72 + "\n")
