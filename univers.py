"""
Controle de la composition du SBF 120.

Euronext revoit la composition de l'indice chaque trimestre : des valeurs
entrent, d'autres sortent. Une liste figee finit donc par deriver.

Ce module tente de recuperer la composition officielle et la compare a
la liste locale (sbf120.py).

Choix de conception important : ce module ne modifie JAMAIS sbf120.py
automatiquement. Il se contente de signaler les ecarts.

Pourquoi ? Parce que l'univers de trading determine sur quoi le bot engage
de l'argent. Une page qui change de format, une reponse partielle ou un
blocage temporaire pourraient corrompre la liste et faire trader le bot
sur de mauvaises valeurs, ou l'empecher de trader du tout. Un signalement
que tu lis et arbitres vaut mieux qu'une mise a jour silencieuse.

Utilisation autonome :
    python univers.py
"""

import logging
import re

import requests

from sbf120 import SBF120
TICKERS = [v["ticker"] for v in SBF120]

log = logging.getLogger("univers")

# Page publique Euronext listant les composants de l'indice
URL_EURONEXT = (
    "https://live.euronext.com/en/product/indices/FR0003999481-XPAR/"
    "index-composition"
)

TIMEOUT = 15


def _recuperer_composition_officielle() -> set[str] | None:
    """
    Tente de lire la composition publiee par Euronext.

    Retourne un ensemble de tickers, ou None si la recuperation echoue.
    Aucune exception ne remonte : l'echec est un cas normal, pas une erreur.
    """
    try:
        rep = requests.get(
            URL_EURONEXT,
            timeout=TIMEOUT,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
            },
        )
        if rep.status_code != 200:
            log.debug("Euronext a repondu %d", rep.status_code)
            return None

        # Les pages Euronext exposent les codes ISIN dans le tableau de
        # composition. On les extrait, puis on les rapproche de notre liste.
        isins = set(re.findall(r"\b(FR[0-9A-Z]{10}|NL[0-9A-Z]{10}|"
                               r"LU[0-9A-Z]{10}|BE[0-9A-Z]{10})\b", rep.text))
        if len(isins) < 50:
            # Trop peu de resultats : la page a probablement change de
            # structure, ou son contenu est genere cote navigateur.
            log.debug("Seulement %d ISIN extraits — page inexploitable",
                      len(isins))
            return None

        isin_vers_ticker = {v["isin"]: v["ticker"] for v in SBF120}
        return {isin_vers_ticker[i] for i in isins if i in isin_vers_ticker}

    except requests.RequestException as e:
        log.debug("Euronext injoignable : %s", e)
        return None
    except Exception as e:
        log.debug("Extraction impossible : %s", e)
        return None


def verifier_composition(on_event=None) -> dict:
    """
    Compare la liste locale a la composition officielle.

    Retourne un dictionnaire de synthese. En cas d'echec de recuperation,
    retourne simplement {"verifie": False} sans rien perturber.
    """
    emettre = on_event or (lambda *a, **k: None)

    officielle = _recuperer_composition_officielle()

    if officielle is None:
        log.info("Composition officielle non verifiable automatiquement — "
                 "controle manuel trimestriel recommande (voir README)")
        emettre("univers", {
            "verifie": False,
            "message": "Verification automatique indisponible",
            "valeurs_locales": len(TICKERS),
        })
        return {"verifie": False, "valeurs_locales": len(TICKERS)}

    locale = set(TICKERS)
    reconnues = officielle & locale
    inconnues = locale - officielle    # chez nous mais pas reconnues

    couverture = 100 * len(reconnues) / len(locale) if locale else 0

    resultat = {
        "verifie": True,
        "valeurs_locales": len(locale),
        "reconnues": len(reconnues),
        "couverture_pct": round(couverture, 1),
        "non_reconnues": sorted(inconnues),
    }

    if couverture >= 95:
        log.info("Univers coherent : %d/%d valeurs confirmees (%.0f%%)",
                 len(reconnues), len(locale), couverture)
    else:
        log.warning(
            "Univers a verifier : seulement %d/%d valeurs confirmees (%.0f%%). "
            "Valeurs non reconnues : %s",
            len(reconnues), len(locale), couverture,
            ", ".join(sorted(inconnues)[:15]),
        )
        log.warning("La composition a peut-etre change. Consulte "
                    "https://live.euronext.com/fr/product/indices/"
                    "FR0003999481-XPAR et mets a jour sbf120.py si besoin.")

    emettre("univers", resultat)
    return resultat


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)-7s | %(message)s",
    )
    print(f"\nListe locale : {len(TICKERS)} valeurs")
    print("Interrogation d'Euronext...\n")

    r = verifier_composition()

    if not r["verifie"]:
        print("\nLa verification automatique n'a pas abouti.")
        print("C'est frequent : Euronext genere sa page cote navigateur,")
        print("et le contenu n'est pas toujours lisible par un script.\n")
        print("Controle manuel, une fois par trimestre :")
        print("  https://live.euronext.com/fr/product/indices/FR0003999481-XPAR")
    else:
        print(f"\nValeurs confirmees : {r['reconnues']}/{r['valeurs_locales']} "
              f"({r['couverture_pct']}%)")
        if r["non_reconnues"]:
            print(f"\nNon reconnues ({len(r['non_reconnues'])}) :")
            for t in r["non_reconnues"]:
                print(f"  - {t}")
            print("\nCes valeurs sont peut-etre sorties de l'indice,")
            print("ou leur code ISIN a change. A verifier avant de modifier.")
    print()
