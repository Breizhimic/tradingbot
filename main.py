"""
Point d'entree du robot de trading SBF 120.

Assemble tous les modules et lance le bot :
    python main.py

Puis ouvrir http://localhost:8080 pour suivre l'activite en direct.

Arret propre : Ctrl+C (les positions ouvertes sont soldees si demande).
"""

import logging
import signal
import sys
import threading
import time
from datetime import datetime

import redis

import config
from broker import ConnecteurIBKR
from dashboard import bus, lancer_dashboard
from decision import (MoteurDecision, marche_ouvert,
                      _heure_paris, _hhmm_en_minutes)
from news_rss import CollecteurRSS, FileNews
from notifications import notifs, observer
from univers_global import UNIVERS, resume as resume_univers
from sentiment import MoteurSentiment, PoolAnalyse


# ==========================================================================
# Journalisation
# ==========================================================================

def configurer_logs():
    fmt = "%(asctime)s | %(levelname)-7s | %(name)-10s | %(message)s"
    logging.basicConfig(
        level=getattr(logging, config.LOG_LEVEL),
        format=fmt,
        datefmt="%H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(
                config.LOG_DIR / f"bot_{datetime.now():%Y-%m-%d}.log",
                encoding="utf-8",
            ),
        ],
    )
    # Reduire le bruit des librairies tierces
    for nom in ("ib_insync", "urllib3", "websocket", "uvicorn"):
        logging.getLogger(nom).setLevel(logging.WARNING)


log = logging.getLogger("main")


# ==========================================================================
# Verifications de demarrage
# ==========================================================================

def verifier_prerequis() -> redis.Redis:
    """Controle que tout est en place avant de lancer le bot."""
    erreurs = []

    if not config.FLUX_RSS:
        erreurs.append(
            "Aucune source d'actualites configuree.\n"
            "    -> Verifie la liste FLUX_RSS dans config.py"
        )

    try:
        r = redis.Redis(
            host=config.REDIS_HOST,
            port=config.REDIS_PORT,
            db=config.REDIS_DB,
            decode_responses=True,
        )
        r.ping()
    except redis.ConnectionError:
        erreurs.append(
            f"Redis injoignable sur {config.REDIS_HOST}:{config.REDIS_PORT}\n"
            "    -> Windows : demarre Redis via Docker ou Memurai\n"
            "    -> Linux/Mac : sudo service redis-server start"
        )
        r = None

    if erreurs:
        print("\n" + "=" * 66)
        print("  DEMARRAGE IMPOSSIBLE")
        print("=" * 66)
        for e in erreurs:
            print(f"\n  - {e}")
        print("\n" + "=" * 66 + "\n")
        sys.exit(1)

    return r


def afficher_banniere():
    mode = "PAPER TRADING (argent fictif)" if config.PAPER_TRADING else "COMPTE REEL"
    print("\n" + "=" * 66)
    print("  ROBOT DE TRADING — SBF 120")
    print("=" * 66)
    print(f"  Mode              : {mode}")
    if config.DRY_RUN:
        print("  DRY RUN           : actif — aucun ordre ne sera envoye")
    r = resume_univers()
    pays = ", ".join(f"{p}:{n}" for p, n in sorted(
        r["pays"].items(), key=lambda x: -x[1])[:6])
    print(f"  Univers           : {r['total']} valeurs ({pays}...)")
    print(f"  Places            : {len(r['bourses'])} bourses, "
          f"{'/'.join(r['devises'])}")
    if config.CAPITAL_PLAFOND is not None:
        print(f"  Enveloppe         : {config.CAPITAL_PLAFOND:.2f} EUR "
              f"(bridee — le solde reel du compte est ignore)")
    else:
        print(f"  Capital           : {config.CAPITAL_INITIAL:.2f} EUR")
    enveloppe = config.CAPITAL_PLAFOND or config.CAPITAL_INITIAL
    # Une seule decimale : 4.5% s'affichait "4%", ce qui laissait croire
    # a des lignes de 2 000 EUR au lieu de 1 800.
    pleine = enveloppe * config.POSITION_SIZE_PCT
    print(f"  Taille position   : {config.POSITION_SIZE_PCT * 100:.1f}% "
          f"du capital {config.BASE_TAILLE_POSITION} "
          f"= {pleine:.2f} EUR")
    # La ligne pleine est le cas rare : la plupart des ordres passent par
    # le signal unique, donc en demi-position. C'est ce montant-la qui
    # determine le poids reel des frais.
    print(f"    signal unique   : {pleine * config.SIGNAL_UNIQUE_TAILLE:.2f} EUR "
          f"(frais = {config.frais_aller_retour(pleine * config.SIGNAL_UNIQUE_TAILLE) / (pleine * config.SIGNAL_UNIQUE_TAILLE):.2%} "
          f"de la ligne)")
    print(f"    + descriptif    : "
          f"{pleine * config.SIGNAL_UNIQUE_TAILLE * config.TAILLE_DESCRIPTIF:.2f} EUR")
    print(f"  Positions max     : {config.MAX_POSITIONS} "
          f"(max {config.MAX_POSITIONS_PAR_SECTEUR} par secteur)")
    print(f"  Reserve           : {config.RESERVE_LIQUIDITES:.0%} "
          f"= {enveloppe * config.RESERVE_LIQUIDITES:,.0f} EUR non engages")
    print(f"  Coupe-circuit     : {config.PERTE_MAX_JOURNALIERE:.0%} de perte "
          f"journaliere = {config.PERTE_MAX_JOURNALIERE * enveloppe:,.0f} EUR")
    print(f"  Vente a decouvert : {'activee' if config.AUTORISER_SHORT else 'DESACTIVEE'}")
    print(f"  Sources news      : {len(config.FLUX_RSS)} flux RSS, "
          f"relus toutes les {config.RSS_INTERVALLE}s")
    print(f"  Take profit       : +{config.TAKE_PROFIT_PCT * 100:.1f}%")
    print(f"  Stop loss         : {config.STOP_LOSS_PCT * 100:.1f}%")
    print(f"  Frais IBKR        : {config.COMMISSION_MIN:.2f} EUR mini/ordre "
          f"({config.COMMISSION_PCT * 100:.2f}%)")
    print(f"  Ordre minimum     : {config.MIN_ORDER_VALUE:.2f} EUR "
          f"(point mort {config.POINT_MORT:.0f} EUR)")
    print(f"  Confirmation      : {config.CONFIRMATION_REQUISE} sources "
          f"en {config.CONFIRMATION_WINDOW}s")
    print(f"  Horaires          : {config.MARKET_OPEN} - {config.MARKET_CLOSE} (Paris)")
    print(f"  Dashboard         : http://localhost:{config.DASHBOARD_PORT}")
    print("=" * 66)
    _avertir_rentabilite()
    print()


def _avertir_rentabilite():
    """
    Verifie que la taille de position permet de couvrir les frais.

    Sans ce controle, le bot passerait des ordres perdants par
    construction, sans que rien ne le signale : un take profit atteint
    se solderait quand meme par une perte nette apres commissions.
    """
    enveloppe = config.CAPITAL_PLAFOND or config.CAPITAL_INITIAL
    taille = enveloppe * config.POSITION_SIZE_PCT

    if taille >= config.MIN_ORDER_VALUE:
        gain = taille * config.TAKE_PROFIT_PCT
        frais = config.frais_aller_retour(taille)
        part = frais / gain if gain else 1.0
        print(f"\n  Economie d'un trade gagnant : "
              f"+{gain:.2f} EUR brut, {frais:.2f} EUR de frais, "
              f"{gain - frais:+.2f} EUR net")

        if part > config.ALERTE_PART_FRAIS:
            n_confortable = int(enveloppe / (config.POINT_MORT * 3))
            print(f"\n  Note : les frais absorbent {part:.0%} du gain brut.")
            print(f"  La configuration fonctionne, mais la marge est mince —")
            print(f"  un ecart de prix a l'execution suffit a effacer le gain.")
            if n_confortable >= 2:
                print(f"  Avec {n_confortable} positions de "
                      f"{enveloppe / n_confortable:.0f} EUR, les frais "
                      f"tomberaient a 33%.")
        return

    gain = taille * config.TAKE_PROFIT_PCT
    frais = config.frais_aller_retour(taille)
    enveloppe_requise = config.MIN_ORDER_VALUE / config.POSITION_SIZE_PCT
    pct_requis = config.MIN_ORDER_VALUE / enveloppe

    print("\n  " + "!" * 62)
    print("  ATTENTION — LES POSITIONS SONT TROP PETITES POUR ETRE RENTABLES")
    print("  " + "!" * 62)
    print(f"\n  Position calculee   : {taille:.2f} EUR "
          f"({config.POSITION_SIZE_PCT:.0%} de {enveloppe:.0f} EUR)")
    print(f"  Gain a +{config.TAKE_PROFIT_PCT:.0%}        : "
          f"{gain:.2f} EUR")
    print(f"  Frais aller-retour  : {frais:.2f} EUR")
    print(f"  Resultat net        : {gain - frais:+.2f} EUR"
          "   <-- perte sur un trade GAGNANT")
    print(f"\n  Trois facons de corriger :")
    print(f"    1. augmenter l'enveloppe a {enveloppe_requise:.0f} EUR "
          f"(CAPITAL_PLAFOND)")
    print(f"    2. augmenter POSITION_SIZE_PCT a {pct_requis:.0%} "
          f"({int(1/pct_requis)} positions max au lieu de "
          f"{config.MAX_POSITIONS})")
    print(f"    3. viser un gain plus eleve : TAKE_PROFIT_PCT")
    print(f"\n  Lance 'python diag_frais.py' pour comparer les options.")

    if config.PAPER_TRADING:
        print(f"\n  En paper trading, les frais sont fictifs : tu peux")
        print(f"  observer le comportement du bot malgre cet avertissement.")
    print("  " + "!" * 62)


# ==========================================================================
# Orchestration
# ==========================================================================

def emettre(type_evenement: str, donnees: dict):
    """
    Diffuse un evenement vers le dashboard ET vers les notifications.

    Point d'integration unique : plutot que de parsemer broker.py et
    decision.py d'appels aux notifications, on se branche sur le flux
    qui existe deja. Aucun chemin de sortie ne peut etre oublie.
    """
    bus.emettre(type_evenement, donnees)
    observer(type_evenement, donnees)


class Bot:
    def __init__(self):
        self.r = None
        self.broker = None
        self.collecteur = None
        self.pool = None
        self.moteur_decision = None
        self._stop = threading.Event()
        self._arrete = False
        self._demarre_le = None

    def demarrer(self):
        self._demarre_le = _heure_paris()
        afficher_banniere()
        self.r = verifier_prerequis()

        # 1. Dashboard en premier, pour voir la suite du demarrage
        lancer_dashboard()
        time.sleep(1)
        bus.emettre("systeme", {"message": "Demarrage du bot"})

        # 2. Modele de sentiment
        log.info("Chargement du modele de sentiment...")
        moteur_sentiment = MoteurSentiment()
        moteur_sentiment.charger()

        # 3. Broker
        self.broker = ConnecteurIBKR(on_event=emettre)
        try:
            self.broker.connecter()
        except Exception as e:
            log.error("Connexion IBKR impossible : %s", e)
            print("\n  Verifie que TWS ou IB Gateway est lance et que")
            print("  l'API est activee (Configuration > API > Enable Socket Clients).")
            print(f"  Port attendu : {config.IBKR_PORT}\n")
            sys.exit(1)

        # 4. Reprise des positions en cours.
        #    Indispensable : sans cela, une position ouverte avant un
        #    redemarrage resterait sans stop loss ni take profit.
        log.info("Reconciliation avec les positions IBKR...")
        self.broker.synchroniser_positions()

        # 5. Moteur de decision
        self.moteur_decision = MoteurDecision(self.broker, on_event=emettre)
        self.moteur_decision.demarrer_surveillance()

        # 5. Workers d'analyse
        file = FileNews(self.r)
        self.pool = PoolAnalyse(
            file=file,
            moteur=moteur_sentiment,
            on_analyse=self.moteur_decision.traiter,
            on_event=emettre,
        )
        self.pool.demarrer()

        # 6. Collecte des actualites
        self.collecteur = CollecteurRSS(self.r, on_event=emettre)
        threading.Thread(target=self.collecteur.demarrer, daemon=True).start()

        # 7. Rafraichissement du dashboard
        threading.Thread(target=self._boucle_etat, daemon=True).start()

        # 8. Controle de la composition de l'indice (non bloquant)
        if config.VERIFIER_UNIVERS_AU_DEMARRAGE:
            threading.Thread(target=self._verifier_univers, daemon=True).start()

        notifs.demarrer()
        notifs.demarrage(
            enveloppe=config.CAPITAL_PLAFOND or config.CAPITAL_INITIAL,
            univers=len(UNIVERS),
            mode="PAPER TRADING" if config.PAPER_TRADING else "COMPTE REEL",
        )

        log.info("Bot operationnel — dashboard sur http://localhost:%d",
                 config.DASHBOARD_PORT)
        bus.emettre("systeme", {"message": "Bot operationnel"})

        if not marche_ouvert():
            log.info("Marche ferme — le bot collecte et analyse, "
                     "mais n'ouvrira aucune position avant l'ouverture.")

    def _solder_ou_laisser(self):
        """
        Que faire des positions encore ouvertes a l'arret ?

        La question etait posee au clavier. Lance par le planificateur de
        taches, sans console, input() leve EOFError ou bloque : la synthese
        et la notification d'arret ne partaient jamais, et les positions
        restaient ouvertes sans que personne en soit informe.

        On ne demande donc que si quelqu'un peut repondre.
        """
        n = self.broker.nb_positions()
        interactif = sys.stdin is not None and sys.stdin.isatty()

        if interactif:
            try:
                reponse = input(
                    f"\n{n} position(s) encore ouverte(s). "
                    "Les solder maintenant ? [o/N] "
                ).strip().lower()
            except (EOFError, KeyboardInterrupt):
                reponse = ""
            solder = reponse == "o"
        else:
            solder = config.SOLDER_POSITIONS_A_L_ARRET
            log.info("Arret non interactif : positions %s (SOLDER_POSITIONS_A_L_ARRET)",
                     "soldees" if solder else "laissees ouvertes")

        if solder:
            self.broker.fermer_tout(motif="arret du bot")
        else:
            log.warning("%d position(s) laissee(s) ouverte(s) — plus aucun stop "
                        "loss ni take profit ne s'y applique.", n)

    def pomper(self):
        """
        Un tour de boucle du thread principal.

        Deleguee au broker : c'est lui qui possede la connexion IBKR et la
        file d'appels des autres threads. Sans broker (cas theorique), on
        se contente de ne pas consommer de CPU.
        """
        if self.broker is not None:
            self.broker.pomper(config.PAS_BOUCLE_IBKR)
        else:
            time.sleep(config.PAS_BOUCLE_IBKR)

    def doit_s_arreter(self) -> bool:
        """
        Vrai s'il est l'heure de rendre la main.

        Sans cela, un bot lance chaque matin par le planificateur tournerait
        indefiniment, et la tache du lendemain serait refusee — une seule
        instance a la fois. S'arreter apres la cloture rend le cycle
        quotidien propre : demarrage, seance, synthese, extinction.
        """
        if config.ARRET_APRES_CLOTURE is None or self._demarre_le is None:
            return False
        seuil = _hhmm_en_minutes(config.ARRET_APRES_CLOTURE)

        # Lance apres l'heure limite — le soir, pour un test — le bot ne
        # doit pas rendre la main aussitot. On ne s'arrete que si la
        # seance a ete franchie pendant l'execution.
        debut = self._demarre_le.hour * 60 + self._demarre_le.minute
        if debut >= seuil:
            return False

        now = _heure_paris()
        if now.weekday() >= 5:
            return False
        return (now.hour * 60 + now.minute) >= seuil

    def _verifier_univers(self):
        """
        Compare la liste locale du SBF 120 a la composition officielle.

        Volontairement non bloquant et sans modification automatique :
        une liste de valeurs traitees ne doit pas changer toute seule
        pendant que le bot tourne. Le resultat est signale, la decision
        de mettre a jour sbf120.py reste manuelle.
        """
        try:
            from univers import verifier_composition
            verifier_composition(on_event=bus.emettre)
        except Exception as e:
            log.debug("Verification de l'univers impossible : %s", e)

    def _boucle_etat(self):
        """Pousse regulierement l'etat complet vers le dashboard."""
        while not self._stop.is_set():
            try:
                self.broker.rafraichir_prix()
                stats = {
                    **self.pool.stats,
                    **self.collecteur.stats,
                    **self.moteur_decision.stats,
                    "file_en_attente": self.collecteur.file.taille(),
                    "duree_moyenne_ms": round(self.pool.duree_moyenne_ms, 1),
                }
                bus.maj_etat(
                    positions=[p.to_dict() for p in self.broker.positions_ouvertes()],
                    synthese=self.broker.synthese(),
                    stats=stats,
                )
            except Exception as e:
                log.debug("Rafraichissement etat : %s", e)
            self._stop.wait(3)

    def arreter(self):
        # Ctrl+C declenche le gestionnaire de signal ET l'exception :
        # sans ce verrou, la synthese s'affichait deux fois et deux
        # notifications d'arret partaient.
        if self._arrete:
            return
        self._arrete = True

        log.info("Arret en cours...")
        self._stop.set()

        if self.collecteur:
            self.collecteur.arreter()
        if self.pool:
            self.pool.arreter()
        if self.moteur_decision:
            self.moteur_decision.arreter()

        if self.broker:
            if self.broker.positions_ouvertes():
                reponse = input(
                    f"\n{self.broker.nb_positions()} position(s) encore ouverte(s). "
                    "Les solder maintenant ? [o/N] "
                ).strip().lower()
                if reponse == "o":
                    self.broker.fermer_tout(motif="arret manuel")
                else:
                    log.warning("Positions laissees ouvertes — a surveiller manuellement.")

            s = self.broker.synthese()
            print("\n" + "=" * 66)
            print("  SYNTHESE DE SESSION")
            print("=" * 66)
            print(f"  Capital final     : {s['capital_total']:.2f} EUR")
            print(f"  P&L realise (net) : {s['pnl_realise']:+.2f} EUR")
            print(f"  Frais payes       : {s['frais_payes']:.2f} EUR")
            print(f"  Trades clotures   : {s['trades_clotures']}")
            print(f"  Taux de reussite  : {s['taux_reussite']:.1f}% net "
                  f"({s['taux_reussite_brut']:.1f}% avant frais)")
            print(f"  Journal des trades: {config.TRADES_CSV}")
            print("=" * 66 + "\n")

            self.broker.deconnecter()

        log.info("Bot arrete.")


def main():
    configurer_logs()
    bot = Bot()

    def _sur_signal(signum, frame):
        bot.arreter()
        sys.exit(0)

    signal.signal(signal.SIGINT, _sur_signal)
    signal.signal(signal.SIGTERM, _sur_signal)

    try:
        bot.demarrer()
        # Le thread principal ne dort pas : il fait tourner la boucle
        # d'evenements IBKR et execute les appels deposes par les autres
        # threads. C'est la condition pour que les cours arrivent et que
        # les ordres soient suivis (voir ConnecteurIBKR.pomper).
        while True:
            bot.pomper()
            if bot.doit_s_arreter():
                log.info("Fin de seance depassee — arret automatique "
                         "(ARRET_APRES_CLOTURE)")
                break
        bot.arreter()
    except KeyboardInterrupt:
        bot.arreter()
    except Exception as e:
        log.exception("Erreur fatale : %s", e)
        bot.arreter()
        sys.exit(1)


if __name__ == "__main__":
    main()
