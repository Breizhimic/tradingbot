"""
Verification de l'installation.

A lancer avant le bot pour controler que chaque brique repond :

    python check_setup.py

Chaque test est independant : un echec n'empeche pas les suivants.
Le script indique quoi faire pour chaque probleme rencontre.
"""

import os
import socket
import sys


VERT = "\033[92m"
ROUGE = "\033[91m"
JAUNE = "\033[93m"
GRIS = "\033[90m"
RAZ = "\033[0m"

resultats = []


def ok(titre, detail=""):
    print(f"  {VERT}[OK]{RAZ}   {titre}")
    if detail:
        print(f"         {GRIS}{detail}{RAZ}")
    resultats.append(True)


def echec(titre, aide):
    print(f"  {ROUGE}[KO]{RAZ}   {titre}")
    for ligne in aide.strip().split("\n"):
        print(f"         {JAUNE}{ligne}{RAZ}")
    resultats.append(False)


def info(titre, detail=""):
    print(f"  {GRIS}[--]   {titre}{RAZ}")
    if detail:
        print(f"         {GRIS}{detail}{RAZ}")


def titre_section(t):
    print(f"\n{t}")
    print("-" * 66)


# ==========================================================================

def test_python():
    titre_section("1. Python")
    v = sys.version_info
    if v >= (3, 10):
        ok(f"Python {v.major}.{v.minor}.{v.micro}")
    else:
        echec(
            f"Python {v.major}.{v.minor} — version trop ancienne",
            "Installe Python 3.11 ou 3.12 depuis https://www.python.org/downloads/\n"
            "Coche 'Add Python to PATH' pendant l'installation.",
        )

    if hasattr(sys, "real_prefix") or sys.base_prefix != sys.prefix:
        ok("Environnement virtuel actif", sys.prefix)
    else:
        info(
            "Environnement virtuel non detecte",
            "Pas bloquant, mais recommande :  python -m venv venv "
            "puis  venv\\Scripts\\activate",
        )


def test_dependances():
    titre_section("2. Dependances Python")
    paquets = [
        ("redis", "redis"),
        ("requests", "requests"),
        ("dotenv", "python-dotenv"),
        ("fastapi", "fastapi"),
        ("uvicorn", "uvicorn"),
        ("pytz", "pytz"),
        ("transformers", "transformers"),
        ("torch", "torch"),
        ("ib_insync", "ib_insync"),
    ]
    manquants = []
    for module, paquet in paquets:
        try:
            __import__(module)
        except ImportError:
            manquants.append(paquet)

    if not manquants:
        ok(f"Les {len(paquets)} paquets requis sont installes")
    else:
        echec(
            f"{len(manquants)} paquet(s) manquant(s) : {', '.join(manquants)}",
            "Dans le dossier du projet, environnement virtuel active :\n"
            "    pip install -r requirements.txt",
        )


def test_redis():
    titre_section("3. Redis")

    # a) Le port repond-il ?
    hote = os.getenv("REDIS_HOST", "127.0.0.1")
    port = int(os.getenv("REDIS_PORT", 6379))

    s = socket.socket()
    s.settimeout(2)
    joignable = s.connect_ex((hote, port)) == 0
    s.close()

    if not joignable:
        echec(
            f"Rien n'ecoute sur {hote}:{port}",
            "Redis n'est pas demarre. Selon ton installation :\n"
            "  Memurai  : touche Windows -> 'Services' -> verifier que Memurai\n"
            "             est demarre (clic droit -> Demarrer si besoin)\n"
            "  Docker   : docker start redis\n"
            "             (ou docker run -d --name redis -p 6379:6379 redis:7-alpine)\n"
            "  Pas encore installe : https://www.memurai.com/get-memurai",
        )
        return

    ok(f"Port {port} ouvert sur {hote}")

    # b) Le protocole Redis repond-il vraiment ?
    try:
        import redis
    except ImportError:
        info("Module redis non installe — test approfondi impossible")
        return

    try:
        r = redis.Redis(host=hote, port=port, socket_connect_timeout=3,
                        decode_responses=True)
        if r.ping():
            ok("PING -> PONG")
        version = r.info().get("redis_version", "inconnue")
        ok(f"Version du serveur : {version}")

        # c) Lecture / ecriture reelle, comme le fera le bot
        r.set("bot:selftest", "ok", ex=10)
        if r.get("bot:selftest") == "ok":
            ok("Ecriture et lecture fonctionnelles")
        r.delete("bot:selftest")

        # d) Expiration automatique — utilisee par la deduplication
        r.set("bot:selftest_ttl", "1", ex=30)
        ttl = r.ttl("bot:selftest_ttl")
        if 0 < ttl <= 30:
            ok(f"Expiration automatique operationnelle (TTL {ttl}s)",
               "C'est ce mecanisme qui filtre les actualites en doublon")
        r.delete("bot:selftest_ttl")

    except redis.ConnectionError as e:
        echec("Le port repond mais Redis refuse la connexion",
              f"Detail : {e}")
    except Exception as e:
        echec("Erreur inattendue avec Redis", str(e))


def test_cle_finnhub():
    titre_section("4. Cle API Finnhub")

    try:
        from dotenv import load_dotenv
        from pathlib import Path
        load_dotenv(Path(__file__).parent / ".env", override=False)
    except ImportError:
        pass

    cle = os.getenv("FINNHUB_API_KEY", "")

    if not cle:
        echec(
            "Variable FINNHUB_API_KEY introuvable",
            "1. Recupere une cle gratuite sur https://finnhub.io\n"
            "2. Dans un terminal :  setx FINNHUB_API_KEY \"ta_cle\"\n"
            "3. FERME et ROUVRE le terminal (setx n'agit que sur les nouveaux)\n"
            "   Si tu lances depuis VS Code : redemarre VS Code entierement.",
        )
        return

    # N'afficher que les extremites, jamais la cle entiere
    masque = f"{cle[:4]}...{cle[-4:]}" if len(cle) > 12 else "(courte)"
    ok(f"Cle presente ({masque}, {len(cle)} caracteres)")

    # Test d'appel reel
    try:
        import requests
    except ImportError:
        info("Module requests non installe — test d'appel impossible")
        return

    try:
        rep = requests.get(
            "https://finnhub.io/api/v1/quote",
            params={"symbol": "AAPL", "token": cle},
            timeout=10,
        )
        if rep.status_code == 200:
            ok("Appel a l'API Finnhub reussi", "La cle est valide et active")
        elif rep.status_code in (401, 403):
            echec("Finnhub refuse la cle (code %d)" % rep.status_code,
                  "La cle est invalide ou revoquee.\n"
                  "Regenere-la depuis ton dashboard Finnhub.")
        elif rep.status_code == 429:
            echec("Quota Finnhub depasse (code 429)",
                  "Attends une minute et relance ce script.")
        else:
            echec(f"Reponse inattendue de Finnhub (code {rep.status_code})",
                  rep.text[:200])
    except requests.RequestException as e:
        echec("Impossible de joindre Finnhub", f"{e}\nVerifie ta connexion internet.")


def test_ibkr():
    titre_section("5. IB Gateway / TWS")

    try:
        import config
        port = config.IBKR_PORT
        mode = "paper trading" if config.PAPER_TRADING else "COMPTE REEL"
    except Exception:
        port, mode = 7497, "paper trading"

    s = socket.socket()
    s.settimeout(2)
    joignable = s.connect_ex(("127.0.0.1", port)) == 0
    s.close()

    if joignable:
        ok(f"Port {port} ouvert ({mode})",
           "IB Gateway ou TWS est lance et l'API repond")
    else:
        echec(
            f"Rien n'ecoute sur le port {port} ({mode})",
            "1. Lance IB Gateway et connecte-toi\n"
            "2. Configure -> Settings -> API -> Settings\n"
            "3. Coche 'Enable ActiveX and Socket Clients'\n"
            "4. DECOCHE 'Read-Only API'\n"
            f"5. Verifie que Socket port vaut bien {port}\n"
            "6. Ajoute 127.0.0.1 dans Trusted IPs\n"
            "\n"
            "Normal si ton compte paper n'est pas encore cree.",
        )


def test_univers():
    titre_section("6. Univers de trading")
    try:
        from univers_global import UNIVERS, resume
        tickers = [v["ticker"] for v in UNIVERS]
        doublons = {t for t in tickers if tickers.count(t) > 1}
        if doublons:
            echec(f"Tickers en doublon : {doublons}",
                  "Corrige europe.py ou sbf120.py")
            return

        r = resume()
        ok(f"{r['total']} valeurs chargees, sans doublon",
           f"{r['curatees']} avec alias verifies, "
           f"{r['total'] - r['curatees']} avec alias generes")
        ok(f"{len(r['bourses'])} place(s) de cotation, "
           f"devise(s) : {'/'.join(r['devises'])}")

        from matching import INDEX
        joignables = len(set(t for _, t in INDEX))
        if joignables < r["total"]:
            info(f"{r['total'] - joignables} valeur(s) sans alias exploitable",
                 "Nom trop court ou ambigu — elles ne seront jamais tradees")
        ok(f"{joignables} valeur(s) joignables par les actualites")
    except Exception as e:
        echec("Chargement de l'univers impossible", str(e))


def test_config():
    titre_section("7. Configuration")
    try:
        import config
    except Exception as e:
        echec("Chargement de config.py impossible", str(e))
        return

    if config.PAPER_TRADING:
        ok("PAPER_TRADING actif", "Argent fictif — aucun risque")
    else:
        print(f"  {ROUGE}[!!]{RAZ}   COMPTE REEL ACTIF")
        print(f"         {ROUGE}Les ordres engageront de l'argent reel.{RAZ}")
        resultats.append(True)

    if config.DRY_RUN:
        info("DRY_RUN actif", "Le bot analysera sans passer aucun ordre")

    if config.AUTORISER_SHORT:
        info("Vente a decouvert activee",
             "Necessite un compte sur marge avec au moins 2000 USD")
    else:
        ok("Vente a decouvert desactivee", "Le bot n'ouvrira que des positions longues")

    if config.CAPITAL_PLAFOND is not None:
        ok(f"Enveloppe bridee a {config.CAPITAL_PLAFOND:.2f} EUR",
           f"Positions d'environ "
           f"{config.CAPITAL_PLAFOND * config.POSITION_SIZE_PCT:.2f} EUR au depart")
    else:
        info("Aucun plafond de capital",
             "Le bot utilisera tout le solde du compte")


# ==========================================================================

def main():
    # Active les couleurs dans le terminal Windows
    if os.name == "nt":
        os.system("")

    print("\n" + "=" * 66)
    print("  VERIFICATION DE L'INSTALLATION")
    print("=" * 66)

    test_python()
    test_dependances()
    test_redis()
    test_cle_finnhub()
    test_ibkr()
    test_univers()
    test_config()

    total = len(resultats)
    reussis = sum(resultats)

    print("\n" + "=" * 66)
    if reussis == total:
        print(f"  {VERT}Tout est pret — {reussis}/{total} verifications reussies{RAZ}")
        print(f"\n  Lance le bot avec :  python main.py")
    else:
        print(f"  {JAUNE}{reussis}/{total} verifications reussies "
              f"— {total - reussis} point(s) a corriger{RAZ}")
        print(f"\n  Suis les indications en jaune ci-dessus, puis relance ce script.")
    print("=" * 66 + "\n")

    return 0 if reussis == total else 1


if __name__ == "__main__":
    sys.exit(main())