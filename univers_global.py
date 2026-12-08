"""
Univers de trading effectif du bot.

Point d'entree unique pour savoir quelles valeurs le bot peut traiter,
et sur quelle place chacune se negocie.

Deux perimetres possibles, selon config.UNIVERS_ELARGI :

  False : les 120 valeurs du SBF 120, alias verifies un par un.
  True  : ces 120 valeurs plus le reste de la zone euro (~340 au total),
          alias generes automatiquement avec garde-fous.

Une valeur presente ici n'est tradable que si :
  - elle possede au moins un alias exploitable (voir alias_auto.py) ;
  - IBKR reconnait son contrat (verifie a la premiere utilisation).

Les valeurs qui echouent sur l'un de ces points sont simplement ignorees,
jamais devinees.
"""

import config


def _construire():
    from sbf120 import SBF120

    valeurs = []
    for v in SBF120:
        valeurs.append({
            "ticker": v["ticker"],
            "nom": v["nom"],
            "bourse": "SBF",
            "devise": "EUR",
            "pays": "FR",
            "isin": v.get("isin", ""),
            "curated": True,
        })

    if getattr(config, "UNIVERS_ELARGI", False):
        try:
            from europe import EUROPE
            vus = {v["ticker"] for v in valeurs}

            # Plusieurs societes sont cotees sur deux places : Stellantis
            # a Paris (STLAP) et Milan (STLAM), STMicroelectronics a Paris
            # (STMPA) et Milan (STM). Les conserver toutes deux creerait
            # une ambiguite : une meme depeche designerait deux tickers,
            # et le bot pourrait ouvrir deux positions sur la meme societe.
            # On ne garde que la premiere place rencontree, Paris en
            # pratique puisque le SBF 120 est charge en premier.
            noms_vus = {_cle_nom(v["nom"]) for v in valeurs}

            for v in EUROPE:
                if v["ticker"] in vus:
                    continue
                cle = _cle_nom(v["nom"])
                if cle in noms_vus:
                    continue          # meme societe, autre place
                vus.add(v["ticker"])
                noms_vus.add(cle)
                valeurs.append({**v, "isin": "", "curated": False})
        except ImportError:
            pass

    return valeurs


def _cle_nom(nom: str) -> str:
    """Cle de comparaison des raisons sociales, insensible a la forme."""
    import re
    import unicodedata
    t = unicodedata.normalize("NFD", nom)
    t = "".join(c for c in t if unicodedata.category(c) != "Mn").lower()
    t = re.sub(r"[^\w\s]", " ", t)
    mots = [m for m in t.split()
            if m not in {"sa", "se", "ag", "nv", "spa", "plc", "group",
                         "groupe", "holding", "holdings", "espana", "sgps"}]
    return " ".join(mots)


UNIVERS = _construire()

TICKERS = [v["ticker"] for v in UNIVERS]
TICKER_INFO = {v["ticker"]: v for v in UNIVERS}


def valeurs_par_bourse() -> dict[str, list[str]]:
    d = {}
    for v in UNIVERS:
        d.setdefault(v["bourse"], []).append(v["ticker"])
    return d


def resume() -> dict:
    from collections import Counter
    return {
        "total": len(UNIVERS),
        "curatees": sum(1 for v in UNIVERS if v.get("curated")),
        "pays": dict(Counter(v["pays"] for v in UNIVERS)),
        "bourses": dict(Counter(v["bourse"] for v in UNIVERS)),
        "devises": dict(Counter(v["devise"] for v in UNIVERS)),
    }


if __name__ == "__main__":
    r = resume()
    print(f"\nUnivers effectif : {r['total']} valeurs")
    print(f"  alias verifies a la main : {r['curatees']}")
    print(f"  alias generes            : {r['total'] - r['curatees']}")
    print(f"\nPays    : {r['pays']}")
    print(f"Devises : {r['devises']}")
    print(f"\nPlaces de cotation :")
    for b, n in sorted(r["bourses"].items(), key=lambda x: -x[1]):
        print(f"  {b:<12}{n:>4}")
