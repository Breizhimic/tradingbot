"""
Connecteur Interactive Brokers.

S'appuie sur ib_insync, qui dialogue avec TWS ou IB Gateway tournant
en local. Le meme code fonctionne en paper trading et en compte reel :
seul le port de connexion change (voir config.PAPER_TRADING).

Responsabilites :
  - passer les ordres d'achat et de vente a decouvert
  - suivre les positions ouvertes et leur P&L en temps reel
  - fournir les cours de marche au moteur de decision
  - archiver chaque trade dans un CSV
  - retrouver son etat apres un redemarrage (voir synchroniser_positions)
"""

import csv
import json
import logging
import math
import queue
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

import config

# TICKER_INFO couvre l'univers complet : SBF 120 plus, si l'extension est
# active, les autres valeurs de la zone euro avec leur place de cotation.
try:
    from univers_global import TICKER_INFO
except ImportError:
    from sbf120 import TICKER_INFO

log = logging.getLogger("broker")


# ==========================================================================
# Position
# ==========================================================================

@dataclass
class Position:
    ticker: str
    sens: str                # "LONG" ou "SHORT"
    quantite: int
    prix_entree: float
    montant_investi: float
    ouverte_le: float
    motif: str = ""
    prix_actuel: float = 0.0

    @property
    def nom(self) -> str:
        info = TICKER_INFO.get(self.ticker)
        return info["nom"] if info else self.ticker

    @property
    def pnl_pct(self) -> float:
        if not self.prix_entree or not self.prix_actuel:
            return 0.0
        variation = (self.prix_actuel - self.prix_entree) / self.prix_entree
        return variation if self.sens == "LONG" else -variation

    @property
    def pnl_eur(self) -> float:
        return self.montant_investi * self.pnl_pct

    def to_dict(self):
        return {
            "ticker": self.ticker,
            "nom": self.nom,
            "sens": self.sens,
            "quantite": self.quantite,
            "prix_entree": round(self.prix_entree, 4),
            "prix_actuel": round(self.prix_actuel, 4),
            "montant": round(self.montant_investi, 2),
            "pnl_pct": round(self.pnl_pct * 100, 2),
            "pnl_eur": round(self.pnl_eur, 2),
            "ouverte_le": self.ouverte_le,
            "motif": self.motif,
        }

    def to_json(self):
        """Etat complet, pour sauvegarde sur disque."""
        return {
            "ticker": self.ticker,
            "sens": self.sens,
            "quantite": self.quantite,
            "prix_entree": self.prix_entree,
            "montant_investi": self.montant_investi,
            "ouverte_le": self.ouverte_le,
            "motif": self.motif,
            "prix_actuel": self.prix_actuel,
        }

    @staticmethod
    def from_json(d):
        return Position(**d)


# ==========================================================================
# Serialisation des appels IBKR
#
# ib_insync repose sur une boucle asyncio, et cette boucle appartient au
# thread qui l'a creee. Un appel emis depuis un autre thread obtient sa
# PROPRE boucle, vide : la socket IBKR n'y est pas enregistree, donc rien
# n'est lu, aucun cours n'arrive et aucun statut d'ordre ne revient.
#
# Or le bot est multi-thread par construction : quatre workers de sentiment
# demandent des ouvertures, un thread de surveillance interroge les cours,
# un thread de dashboard rafraichit l'affichage.
#
# D'ou ce mecanisme : un seul thread — celui qui a etabli la connexion —
# touche IBKR. Les autres deposent une tache et attendent le resultat.
# Un appel emis depuis le thread proprietaire s'execute directement, ce qui
# rend les appels imbriques (ouvrir_position -> prix) transparents.
# ==========================================================================

class _Tache:
    """Un appel broker en attente d'execution par le thread proprietaire."""

    __slots__ = ("fn", "args", "kwargs", "resultat", "erreur", "fait")

    def __init__(self, fn, args, kwargs):
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.resultat = None
        self.erreur = None
        self.fait = threading.Event()

    def executer(self):
        try:
            self.resultat = self.fn(*self.args, **self.kwargs)
        except Exception as e:          # noqa: BLE001 — remontee a l'appelant
            self.erreur = e
        finally:
            self.fait.set()

    def abandonner(self, motif: str):
        self.erreur = RuntimeError(motif)
        self.fait.set()


# ==========================================================================
# Connecteur IBKR
# ==========================================================================

class ConnecteurIBKR:
    """
    Interface avec Interactive Brokers.

    Prerequis : TWS ou IB Gateway doit tourner sur la meme machine,
    avec l'API activee (Configuration > API > Enable ActiveX and Socket Clients).
    """

    def __init__(self, on_event=None):
        self.ib = None
        self.on_event = on_event or (lambda *a, **k: None)
        self._positions: dict[str, Position] = {}
        self._contrats: dict[str, object] = {}
        self._contrats_absents: set[str] = set()
        self._ouvertures: list[str] = []      # dates d'ouverture, pour le quota
        self._tickers_marche: dict[str, object] = {}
        self._lock = threading.Lock()
        self.capital_initial = config.CAPITAL_INITIAL
        self.historique: list[dict] = []

        # Serialisation des appels IBKR (voir _Tache et pomper)
        self._cmd: queue.Queue = queue.Queue()
        self._thread_ib: int | None = None
        self._ferme = False
        self._etait_connecte = False

        self._init_csv()

    # ======================================================================
    # Acces serialise a IBKR
    # ======================================================================

    def _appel(self, fn, *args, timeout: float = 60.0, **kwargs):
        """
        Execute `fn` sur le thread proprietaire de la connexion IBKR.

        Depuis ce thread, l'appel est direct. Depuis un autre, la tache est
        deposee dans la file et l'appelant attend le resultat.
        """
        if self._ferme:
            return None
        if self._thread_ib is None or threading.get_ident() == self._thread_ib:
            return fn(*args, **kwargs)

        tache = _Tache(fn, args, kwargs)
        self._cmd.put(tache)
        if not tache.fait.wait(timeout):
            log.error("Appel broker %s sans reponse apres %.0fs — "
                      "le thread IBKR ne pompe plus ?", fn.__name__, timeout)
            return None
        if tache.erreur is not None:
            raise tache.erreur
        return tache.resultat

    def pomper(self, duree: float = 0.2):
        """
        Fait tourner la boucle d'evenements IBKR et execute les taches en
        attente. A appeler en boucle depuis le thread qui a etabli la
        connexion — c'est ce qui alimente les cours et les statuts d'ordre.
        """
        connecte = self.ib is not None and self.ib.isConnected()

        # Transition vers la deconnexion : sans cours ni statut d'ordre,
        # les positions ouvertes ne sont plus surveillees du tout. C'est
        # l'incident le plus grave que le bot puisse subir en seance.
        if self._etait_connecte and not connecte and not self._ferme:
            log.error("Connexion IBKR perdue — positions non surveillees")
            self.on_event("broker_deconnecte", {})
        self._etait_connecte = connecte

        if connecte:
            try:
                self.ib.sleep(duree)
            except Exception as e:      # noqa: BLE001
                log.debug("Boucle IBKR : %s", e)
        else:
            time.sleep(duree)

        while True:
            try:
                tache = self._cmd.get_nowait()
            except queue.Empty:
                break
            tache.executer()

    def _vider_file(self, motif: str):
        """Libere les threads en attente lors de l'arret."""
        while True:
            try:
                self._cmd.get_nowait().abandonner(motif)
            except queue.Empty:
                return

    # ======================================================================
    # Persistance de l'etat
    #
    # Le bot doit pouvoir etre arrete et relance sans perdre le fil de ses
    # positions. Deux sources se completent :
    #
    #   - IBKR, qui fait foi sur ce qui est reellement detenu (quantite,
    #     prix de revient). C'est la reference.
    #   - le fichier local, qui conserve ce qu'IBKR ignore : a quel moment
    #     LE BOT a ouvert la position, sur quel signal, et son historique
    #     de trades du jour.
    #
    # Au demarrage, on croise les deux (voir synchroniser_positions).
    # ======================================================================

    def _sauvegarder_etat(self):
        """Ecrit l'etat courant sur disque. Appele apres chaque mouvement."""
        try:
            etat = {
                "horodatage": time.time(),
                "positions": [p.to_json() for p in self._positions.values()],
                "historique": self.historique,
                # Le quota d'ordres journalier borne les frais : le perdre
                # a chaque redemarrage le rendrait inoperant. Trois
                # relances dans la journee remettaient le compteur a zero.
                "ouvertures": self._ouvertures,
            }
            tmp = config.ETAT_JSON.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(etat, f, ensure_ascii=False, indent=2)
            tmp.replace(config.ETAT_JSON)   # remplacement atomique
        except Exception as e:
            log.warning("Sauvegarde de l'etat impossible : %s", e)

    def _charger_etat(self) -> dict:
        """Relit l'etat sauvegarde. Retourne un dict vide si absent ou illisible."""
        if not config.ETAT_JSON.exists():
            return {}
        try:
            with open(config.ETAT_JSON, encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            log.warning("Etat sauvegarde illisible (%s) — on repart a zero", e)
            return {}

    def synchroniser_positions(self):
        """
        Reconcilie l'etat du bot avec les positions reellement detenues chez IBKR.

        A appeler juste apres connecter(). Trois cas sont traites :

          1. Position chez IBKR + connue du fichier local
             -> restauree avec toutes ses metadonnees (heure d'ouverture, motif).
                Le bot reprend sa surveillance exactement ou il l'avait laissee.

          2. Position chez IBKR mais inconnue du fichier local
             -> adoptee. Cela arrive si tu as achete a la main, ou si le
                fichier a ete perdu. Le prix de revient IBKR sert de reference.
                Sans cette reprise, la position resterait orpheline : plus
                aucun stop loss, plus aucun take profit ne s'y appliquerait.

          3. Position dans le fichier local mais absente chez IBKR
             -> abandonnee. Elle a ete soldee pendant l'arret du bot,
                manuellement ou par un ordre en attente.
        """
        etat = self._charger_etat()
        sauvegardees = {p["ticker"]: p for p in etat.get("positions", [])}
        self.historique = etat.get("historique", [])
        self._ouvertures = list(etat.get("ouvertures", []))

        # Ce qu'IBKR detient reellement, filtre sur notre univers
        reelles = {}
        try:
            for p in self.ib.positions():
                if p.position == 0:
                    continue
                ticker = p.contract.symbol
                if ticker not in TICKER_INFO:
                    continue        # position hors SBF 120, on n'y touche pas
                reelles[ticker] = p
        except Exception as e:
            log.error("Lecture des positions IBKR impossible : %s", e)
            return

        restaurees, adoptees, disparues = [], [], []

        for ticker, p_ibkr in reelles.items():
            qte = abs(int(p_ibkr.position))
            sens = "LONG" if p_ibkr.position > 0 else "SHORT"
            prix_revient = float(p_ibkr.avgCost or 0)

            sauv = sauvegardees.get(ticker)
            if sauv and sauv["sens"] == sens:
                pos = Position.from_json(sauv)
                # IBKR fait foi sur la quantite et le prix de revient
                pos.quantite = qte
                if prix_revient > 0:
                    pos.prix_entree = prix_revient
                    pos.montant_investi = qte * prix_revient
                restaurees.append(ticker)
            else:
                pos = Position(
                    ticker=ticker,
                    sens=sens,
                    quantite=qte,
                    prix_entree=prix_revient,
                    montant_investi=qte * prix_revient,
                    ouverte_le=time.time(),
                    motif="reprise au demarrage (origine inconnue)",
                    prix_actuel=prix_revient,
                )
                adoptees.append(ticker)

            self._positions[ticker] = pos

        for ticker in sauvegardees:
            if ticker not in reelles:
                disparues.append(ticker)

        # Journalisation claire de ce qui s'est passe
        if restaurees:
            log.info("Positions reprises : %s", ", ".join(restaurees))
        if adoptees:
            log.warning("Positions adoptees (absentes du fichier local) : %s",
                        ", ".join(adoptees))
        if disparues:
            log.warning("Positions soldees pendant l'arret : %s",
                        ", ".join(disparues))
        if not self._positions:
            log.info("Aucune position ouverte a reprendre")

        self.on_event("synchronisation", {
            "restaurees": restaurees,
            "adoptees": adoptees,
            "disparues": disparues,
            "total": len(self._positions),
            "trades_historique": len(self.historique),
        })

        self._sauvegarder_etat()

    # ---------------- Connexion ----------------

    def connecter(self):
        """Etablit la connexion avec TWS / IB Gateway."""
        from ib_insync import IB, util
        util.patchAsyncio()

        self.ib = IB()
        mode = "PAPER TRADING" if config.PAPER_TRADING else "COMPTE REEL"
        log.info("Connexion IBKR (%s) sur %s:%d ...",
                 mode, config.IBKR_HOST, config.IBKR_PORT)

        self.ib.connect(
            config.IBKR_HOST,
            config.IBKR_PORT,
            clientId=config.IBKR_CLIENT_ID,
            timeout=15,
        )
        log.info("Connecte a IBKR")

        # A partir d'ici, ce thread est le seul autorise a parler a IBKR.
        # Tous les autres passent par _appel (voir pomper).
        self._thread_ib = threading.get_ident()
        self._ferme = False
        self._etait_connecte = True

        # Type de donnees de marche.
        #
        # Sans abonnement aux places europeennes, le temps reel ne renvoie
        # RIEN : les champs restent a NaN, prix() rend None et chaque ordre
        # est refuse sans explication. Le mode differe (3) est gratuit et
        # suffit a valider la mecanique en paper trading.
        try:
            self.ib.reqMarketDataType(config.TYPE_DONNEES_MARCHE)
            log.info("Donnees de marche : %s",
                     config.LIBELLE_DONNEES_MARCHE.get(
                         config.TYPE_DONNEES_MARCHE, "?"))
        except Exception as e:          # noqa: BLE001
            log.warning("Type de donnees de marche non applique : %s", e)

        # Recuperer le capital reel du compte
        solde_reel = None
        for v in self.ib.accountValues():
            if v.tag == "NetLiquidation" and v.currency == config.CURRENCY:
                solde_reel = float(v.value)
                break

        if solde_reel is not None:
            log.info("Solde reel du compte : %.2f %s", solde_reel, config.CURRENCY)
            self.capital_initial = solde_reel

        if config.CAPITAL_PLAFOND is not None:
            log.info("Enveloppe bridee a %.2f %s (CAPITAL_PLAFOND)",
                     config.CAPITAL_PLAFOND, config.CURRENCY)
            self.capital_initial = config.CAPITAL_PLAFOND

        self.on_event("broker_connecte", {
            "mode": mode,
            "capital": round(self.capital_initial, 2),
            "solde_reel": round(solde_reel, 2) if solde_reel else None,
            "plafond": config.CAPITAL_PLAFOND,
        })

    def deconnecter(self):
        self._ferme = True
        self._vider_file("broker deconnecte")
        if self.ib and self.ib.isConnected():
            self.ib.disconnect()
            log.info("Deconnecte d'IBKR")

    # ---------------- Contrats et cours ----------------

    def _contrat(self, ticker: str):
        """
        Construit (et met en cache) le contrat IBKR d'une valeur.

        L'univers couvre plusieurs places : Paris, Xetra, Amsterdam,
        Milan, Madrid, Bruxelles, Helsinki, Lisbonne, Vienne, Dublin.
        Chacune a son code IBKR, porte par la fiche de la valeur.

        Un contrat introuvable n'est pas une erreur bloquante : la valeur
        est simplement ignoree. Cela arrive pour les tickers renommes ou
        les places auxquelles le compte n'a pas souscrit.
        """
        if ticker in self._contrats:
            return self._contrats[ticker]
        if ticker in self._contrats_absents:
            return None

        from ib_insync import Stock
        info = TICKER_INFO.get(ticker, {})
        bourse = info.get("bourse", config.EXCHANGE)
        devise = info.get("devise", config.CURRENCY)

        contrat = Stock(
            symbol=ticker,
            exchange="SMART",          # routage intelligent IBKR
            currency=devise,
            primaryExchange=bourse,    # place de cotation principale
        )
        if info.get("isin"):
            contrat.secIdType = "ISIN"
            contrat.secId = info["isin"]

        try:
            details = self.ib.qualifyContracts(contrat)
        except Exception as e:
            log.debug("Qualification impossible pour %s : %s", ticker, e)
            details = None

        if not details:
            # Second essai sans routage SMART, directement sur la place
            try:
                contrat.exchange = bourse
                details = self.ib.qualifyContracts(contrat)
            except Exception:
                details = None

        if not details:
            # Signale une seule fois par valeur (_contrats_absents garde
            # l'entree). En WARNING et non en debug : une valeur dont le
            # contrat est introuvable ne sera jamais tradee, et c'est le
            # genre d'echec qui reste invisible pendant des semaines.
            log.warning("Contrat introuvable : %s (%s) — valeur ignoree",
                        ticker, bourse)
            self._contrats_absents.add(ticker)
            return None

        self._contrats[ticker] = details[0]
        return details[0]

    @staticmethod
    def _valide(valeur) -> bool:
        return bool(valeur) and not math.isnan(valeur) and valeur > 0

    def _prix_ib(self, ticker: str) -> float | None:
        """Cours courant. A n'appeler que depuis le thread proprietaire."""
        contrat = self._contrat(ticker)
        if contrat is None:
            return None

        if ticker not in self._tickers_marche:
            self._tickers_marche[ticker] = self.ib.reqMktData(
                contrat, "", False, False)
            # Premiere souscription : on attend une cotation exploitable
            # plutot qu'un delai fixe. En differe, la premiere valeur peut
            # mettre plusieurs secondes a arriver.
            attente = 0.0
            while attente < config.DELAI_PREMIERE_COTATION:
                self.ib.sleep(0.25)
                attente += 0.25
                t = self._tickers_marche[ticker]
                if self._valide(t.last) or self._valide(t.marketPrice()):
                    break

        t = self._tickers_marche[ticker]

        # Ordre volontaire : le dernier echange, puis le point milieu.
        for champ in (t.last, t.marketPrice()):
            if self._valide(champ):
                return float(champ)

        # t.close est la CLOTURE DE LA VEILLE.
        #
        # Le 03/09, Bouygues et Legrand ont ete achetes a 09h01 sur ce
        # repli : les donnees differees de 15 minutes n'avaient encore rien
        # a offrir a l'ouverture. Les deux lignes ont ensuite ete
        # surveillees toute la seance contre ce prix fige — 86
        # avertissements pour la seule Bouygues. Ni le take profit ni le
        # stop loss ne pouvaient se declencher correctement.
        #
        # Un prix perime ne doit jamais fonder une decision de trading.
        # Hors seance il reste utile a l'affichage ; en seance, mieux vaut
        # ne pas savoir que croire savoir.
        if self._valide(t.close):
            from decision import marche_ouvert
            if not marche_ouvert():
                return float(t.close)
            log.warning("%s : aucune cotation en cours — la cloture de la "
                        "veille (%.2f) est refusee en seance", ticker, t.close)
            return None

        log.warning("%s : aucun cours disponible", ticker)
        return None

    def prix(self, ticker: str) -> float | None:
        """Dernier cours connu d'une valeur (appelable depuis tout thread)."""
        return self._appel(self._prix_ib, ticker)

    # ---------------- Capital ----------------

    def _lire_compte(self, tag: str) -> float | None:
        for v in self.ib.accountValues():
            if v.tag == tag and v.currency == config.CURRENCY:
                return float(v.value)
        return None

    def _valeur_compte(self, tag: str) -> float | None:
        """Lit une valeur du compte IBKR, depuis n'importe quel thread."""
        if not self.ib or not self.ib.isConnected():
            return None
        # Marge large : un ordre en cours d'execution monopolise le thread
        # proprietaire jusqu'a 30 s. En cas d'expiration, l'appelant
        # retombe sur capital_initial plutot que de rester bloque.
        return self._appel(self._lire_compte, tag, timeout=45.0)

    def _pnl_realise(self) -> float:
        """
        Somme des gains et pertes deja encaisses, NETTE de commissions
        (voir fermer_position : historique porte le P&L apres frais).
        """
        return sum(h["pnl_eur"] for h in self.historique)

    def _montant_engage(self) -> float:
        return sum(p.montant_investi for p in self._positions.values())

    def capital_total(self) -> float:
        """
        Capital de reference du bot.

        Si CAPITAL_PLAFOND est defini, le bot raisonne sur cette enveloppe
        et ignore le solde reel du compte. C'est ce qui rend les tests en
        paper trading representatifs : IBKR credite 1 000 000 USD fictifs,
        mais le bot se comporte comme s'il n'avait que l'enveloppe prevue.
        """
        if config.CAPITAL_PLAFOND is not None:
            return config.CAPITAL_PLAFOND + self._pnl_realise()

        solde = self._valeur_compte("NetLiquidation")
        return solde if solde is not None else self.capital_initial

    def pnl_jour(self) -> float:
        """P&L realise depuis le debut de la seance."""
        from datetime import date
        aujourdhui = date.today().isoformat()
        return sum(h["pnl_eur"] for h in self.historique
                   if h.get("jour") == aujourdhui)

    def ordres_du_jour(self) -> int:
        """Nombre de positions ouvertes depuis le debut de la seance."""
        from datetime import date
        aujourdhui = date.today().isoformat()
        return sum(1 for h in self._ouvertures if h == aujourdhui)

    def capital_disponible(self) -> float:
        """
        Liquidites engageables.

        Une part de l'enveloppe (RESERVE_LIQUIDITES) est mise de cote :
        elle permet de saisir un signal exceptionnel quand toutes les
        lignes sont prises, et evite d'etre investi a 100% en permanence.
        """
        if config.CAPITAL_PLAFOND is not None:
            engageable = self.capital_total() * (1 - config.RESERVE_LIQUIDITES)
            return max(0.0, engageable - self._montant_engage())

        dispo = self._valeur_compte("AvailableFunds")
        if dispo is not None:
            return dispo
        return max(0.0, self.capital_initial - self._montant_engage())

    # ---------------- Positions ----------------

    def position(self, ticker: str) -> Position | None:
        return self._positions.get(ticker)

    def positions_ouvertes(self) -> list[Position]:
        return list(self._positions.values())

    def nb_positions(self) -> int:
        return len(self._positions)

    def pnl_pct(self, ticker: str) -> float | None:
        """P&L courant d'une position, en fraction (0.03 = +3%)."""
        pos = self._positions.get(ticker)
        if pos is None:
            return None
        prix = self.prix(ticker)
        if prix is None:
            return None
        pos.prix_actuel = prix
        return pos.pnl_pct

    def _rafraichir_ib(self):
        for ticker, pos in list(self._positions.items()):
            p = self._prix_ib(ticker)
            if p:
                pos.prix_actuel = p

    def rafraichir_prix(self):
        """
        Met a jour le cours de toutes les positions ouvertes.

        Une seule tache pour l'ensemble : les appels imbriques s'executent
        alors directement, sans un aller-retour de file par position.
        """
        self._appel(self._rafraichir_ib)

    # ---------------- Ordres ----------------

    def _ordre_marche(self, action: str, quantite: int):
        """
        Ordre au marche, avec duree de validite explicite.

        Sans tif explicite, IBKR applique le prereglage du compte et
        renvoie l'erreur 10349 « Order TIF was set to DAY based on order
        preset » — en ANNULANT l'ordre initial avant de le resoumettre
        corrige. Constate sur la totalite des ordres des 25 et 26/08 :

            Error 10349, reqId 24: Order TIF was set to DAY based on
            order preset
            Canceled order: ... status='Cancelled', filled=0.0

        Le bot voyait alors un statut « Cancelled », concluait a l'echec
        et oubliait la position — qui s'ouvrait pourtant chez IBKR. Deux
        positions fantomes en deux seances (GXI, ADS), non surveillees
        jusqu'au redemarrage suivant, et un doublon sur GXI qui a
        contourne la regle « une seule position par valeur ».

        Fixer tif="DAY" supprime le conflit a la source.
        """
        from ib_insync import MarketOrder
        ordre = MarketOrder(action, quantite)
        ordre.tif = "DAY"
        # Ne pas s'executer hors seance : les ordres au marche y sont
        # servis a des ecarts de prix sans rapport avec le cours affiche.
        ordre.outsideRth = False
        return ordre

    def _quantite_detenue(self, ticker: str) -> int:
        """
        Quantite reellement detenue chez IBKR, signee (negatif = short).

        Sert de recours quand le statut d'un ordre est ambigu : IBKR fait
        foi sur ce qui est detenu, pas le statut d'un objet Trade.
        """
        try:
            for p in self.ib.positions():
                if p.contract.symbol == ticker:
                    return int(p.position)
        except Exception as e:      # noqa: BLE001
            log.debug("Lecture des positions IBKR impossible : %s", e)
        return 0

    def _quantite(self, ticker: str, montant_eur: float, prix: float) -> int:
        """
        Nombre d'actions pour un montant vise.

        Arrondi vers le bas : depasser le montant vise reviendrait a engager
        plus que les liquidites verifiees par le moteur de decision. En
        contrepartie la position reelle peut etre sensiblement plus petite
        que prevu — sur une action a 700 EUR visee a 900 EUR, une seule
        action, soit 700 EUR. Comme la commission minimale est fixe, cet
        ecart renchérit la ligne : on le journalise.
        """
        quantite = int(montant_eur // prix)
        if quantite < 1:
            log.warning("%s ecarte : une action vaut %.2f EUR, au-dela de la "
                        "taille de ligne visee (%.2f EUR)",
                        ticker, prix, montant_eur)
            self.on_event("refus", {
                "ticker": ticker,
                "raison": f"1 action = {prix:.2f} EUR > taille de ligne "
                          f"{montant_eur:.2f} EUR",
            })
            return 0

        reel = quantite * prix
        ecart = 1 - (reel / montant_eur)
        if ecart > 0.15:
            log.info("%s : %d action(s) a %.2f = %.2f EUR, soit %.0f%% sous la "
                     "taille visee (%.2f EUR) — les frais fixes pesent d'autant plus",
                     ticker, quantite, prix, reel, ecart * 100, montant_eur)
        return quantite

    def ouvrir_position(self, ticker: str, sens: str,
                        montant_eur: float, motif: str = "") -> bool:
        """
        Ouvre une position longue (achat) ou courte (vente a decouvert).
        Retourne True si l'ordre a ete execute.

        Appelable depuis n'importe quel thread : l'ordre est execute par le
        thread proprietaire de la connexion IBKR (voir _appel).
        """
        return bool(self._appel(self._ouvrir_ib, ticker, sens, montant_eur, motif,
                                timeout=90.0))

    def _ouvrir_ib(self, ticker: str, sens: str,
                   montant_eur: float, motif: str = "") -> bool:
        if config.DRY_RUN:
            log.info("[DRY RUN] %s %s pour %.2f EUR — aucun ordre envoye",
                     sens, ticker, montant_eur)
            self.on_event("ordre_simule", {
                "ticker": ticker, "sens": sens, "montant": round(montant_eur, 2),
            })
            return False

        contrat = self._contrat(ticker)
        if contrat is None:
            return False

        prix = self._prix_ib(ticker)
        if prix is None or prix <= 0:
            log.warning("Pas de cours pour %s — ordre annule", ticker)
            return False

        quantite = self._quantite(ticker, montant_eur, prix)
        if quantite < 1:
            return False

        # Derniere verification avant d'engager : IBKR detient-il deja
        # cette valeur ? Le 25/08, un ordre GXI juge echoue s'etait
        # pourtant execute ; un second signal sept minutes plus tard a
        # ouvert une deuxieme ligne sur la meme valeur, contournant la
        # regle « une seule position par valeur ». IBKR fait foi.
        detenu = self._quantite_detenue(ticker)
        if detenu != 0:
            log.warning("%s : IBKR detient deja %+d titre(s) — ouverture "
                        "annulee pour ne pas doubler la ligne", ticker, detenu)
            self.on_event("refus", {
                "ticker": ticker,
                "raison": f"position deja detenue chez IBKR ({detenu:+d})",
            })
            return False

        action = "BUY" if sens == "LONG" else "SELL"
        ordre = self._ordre_marche(action, quantite)

        log.info("ORDRE %s %s x%d @ ~%.2f EUR (%s)",
                 action, ticker, quantite, prix, motif)

        trade = self.ib.placeOrder(contrat, ordre)

        # Attendre l'execution (max 30s)
        debut = time.time()
        while not trade.isDone() and (time.time() - debut) < 30:
            self.ib.sleep(0.25)

        if trade.orderStatus.status not in ("Filled", "Submitted", "PreSubmitted"):
            # Statut d'echec — mais un ordre annule par IBKR peut avoir ete
            # resoumis et execute (voir _quantite_detenue). Ne jamais
            # conclure a l'echec sans verifier ce qui est reellement detenu.
            detenu = self._quantite_detenue(ticker)
            attendu = quantite if sens == "LONG" else -quantite
            if detenu == attendu:
                log.warning("Ordre %s annonce '%s' mais la position EXISTE "
                            "chez IBKR (%+d) — elle est reprise",
                            ticker, trade.orderStatus.status, detenu)
            else:
                log.warning("Ordre %s non execute : %s", ticker,
                            trade.orderStatus.status)
                self.on_event("ordre_echec", {
                    "ticker": ticker, "statut": trade.orderStatus.status,
                })
                return False

        prix_execute = trade.orderStatus.avgFillPrice or prix

        with self._lock:
            pos = Position(
                ticker=ticker,
                sens=sens,
                quantite=quantite,
                prix_entree=prix_execute,
                montant_investi=quantite * prix_execute,
                ouverte_le=time.time(),
                motif=motif,
                prix_actuel=prix_execute,
            )
            self._positions[ticker] = pos

        from datetime import date
        self._ouvertures.append(date.today().isoformat())

        self.on_event("position_ouverte", pos.to_dict())
        self._archiver("OUVERTURE", pos, 0.0, 0.0, motif)
        self._sauvegarder_etat()
        return True

    def fermer_position(self, ticker: str, motif: str = "") -> bool:
        """
        Solde une position ouverte.

        Appelable depuis n'importe quel thread (voir _appel).
        """
        return bool(self._appel(self._fermer_ib, ticker, motif, timeout=90.0))

    def _fermer_ib(self, ticker: str, motif: str = "") -> bool:
        pos = self._positions.get(ticker)
        if pos is None:
            return False

        if config.DRY_RUN:
            log.info("[DRY RUN] Cloture %s — aucun ordre envoye", ticker)
            return False

        contrat = self._contrat(ticker)
        if contrat is None:
            return False

        action = "SELL" if pos.sens == "LONG" else "BUY"
        ordre = self._ordre_marche(action, pos.quantite)

        log.info("CLOTURE %s %s x%d (%s)", action, ticker, pos.quantite, motif)
        trade = self.ib.placeOrder(contrat, ordre)

        debut = time.time()
        while not trade.isDone() and (time.time() - debut) < 30:
            self.ib.sleep(0.25)

        prix_sortie = (trade.orderStatus.avgFillPrice
                       or self._prix_ib(ticker) or pos.prix_actuel)
        pos.prix_actuel = prix_sortie
        pnl_pct = pos.pnl_pct
        pnl_brut = pos.pnl_eur

        # Commissions du cycle complet, imputees a la cloture.
        #
        # Sans cette ligne, tout ce qui derive du P&L — taux de reussite,
        # coupe-circuit journalier, capital de reference — raisonne sur du
        # brut. Sur des positions de cette taille, l'aller-retour represente
        # environ 5% du gain vise : l'ignorer rend la campagne de paper
        # trading inexploitable pour trancher quoi que ce soit.
        frais = config.frais_aller_retour(pos.montant_investi)
        pnl_eur = pnl_brut - frais

        with self._lock:
            self._positions.pop(ticker, None)

        from datetime import date
        resultat = {
            **pos.to_dict(),
            "prix_sortie": round(prix_sortie, 4),
            "pnl_pct": round(pnl_pct * 100, 2),
            "pnl_brut": round(pnl_brut, 2),
            "frais": round(frais, 2),
            "pnl_eur": round(pnl_eur, 2),      # net de frais — fait foi
            "motif_sortie": motif,
            "jour": date.today().isoformat(),
        }
        self.historique.append(resultat)
        self.on_event("position_fermee", resultat)
        self._archiver("CLOTURE", pos, pnl_eur, frais, motif)
        self._sauvegarder_etat()

        log.info("%s solde : %+.2f%% — brut %+.2f EUR, frais %.2f EUR, "
                 "net %+.2f EUR — %s",
                 ticker, pnl_pct * 100, pnl_brut, frais, pnl_eur, motif)
        return True

    def fermer_tout(self, motif: str = "arret du bot"):
        for ticker in list(self._positions.keys()):
            self.fermer_position(ticker, motif=motif)

    # ---------------- Archivage CSV ----------------

    # "frais" et "pnl_eur" (net) sont separes pour permettre l'analyse :
    # pnl_eur - (-frais) redonne le brut, et l'on voit d'un coup d'oeil
    # combien de trades gagnants en brut sont perdants en net.
    ENTETE_CSV = [
        "horodatage", "action", "ticker", "nom", "sens", "quantite",
        "prix_entree", "prix_actuel", "montant", "frais", "pnl_eur", "motif",
    ]

    def _init_csv(self):
        """
        Cree le journal des trades, ou met son en-tete a jour.

        Un fichier existant qui ne contient que l'ancien en-tete est
        reecrit : conserver un en-tete perime decalerait toutes les
        colonnes. Un fichier contenant deja des trades est laisse intact
        et archive a cote, pour ne rien perdre.
        """
        if not config.TRADES_CSV.exists():
            with open(config.TRADES_CSV, "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(self.ENTETE_CSV)
            return

        try:
            with open(config.TRADES_CSV, newline="", encoding="utf-8") as f:
                lignes = list(csv.reader(f))
        except Exception as e:
            log.warning("Journal des trades illisible : %s", e)
            return

        if lignes and lignes[0] == self.ENTETE_CSV:
            return

        if len(lignes) <= 1:
            with open(config.TRADES_CSV, "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(self.ENTETE_CSV)
            log.info("Journal des trades : en-tete mis a jour "
                     "(colonne 'frais' ajoutee)")
            return

        ancien = config.TRADES_CSV.with_name("trades_avant_frais.csv")
        config.TRADES_CSV.replace(ancien)
        with open(config.TRADES_CSV, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(self.ENTETE_CSV)
        log.warning("Journal des trades archive dans %s — nouvelle colonne "
                    "'frais', les deux formats ne se melangent pas", ancien.name)

    def _archiver(self, action: str, pos: Position, pnl_eur: float,
                  frais: float, motif: str):
        try:
            with open(config.TRADES_CSV, "a", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow([
                    datetime.now().isoformat(timespec="seconds"),
                    action, pos.ticker, pos.nom, pos.sens, pos.quantite,
                    round(pos.prix_entree, 4), round(pos.prix_actuel, 4),
                    round(pos.montant_investi, 2), round(frais, 2),
                    round(pnl_eur, 2), motif,
                ])
        except Exception as e:
            log.warning("Archivage CSV impossible : %s", e)

    # ---------------- Synthese ----------------

    def synthese(self) -> dict:
        # pnl_realise est net de commissions (voir _fermer_ib).
        pnl_realise = sum(h["pnl_eur"] for h in self.historique)
        frais_payes = sum(h.get("frais", 0.0) for h in self.historique)

        # Le latent est affiche net des frais qu'il reste a payer : c'est
        # ce que vaudrait la position si elle etait soldee maintenant.
        frais_a_venir = sum(config.frais_aller_retour(p.montant_investi)
                            for p in self._positions.values())
        pnl_latent = sum(p.pnl_eur for p in self._positions.values())

        gagnants = sum(1 for h in self.historique if h["pnl_eur"] > 0)
        gagnants_bruts = sum(1 for h in self.historique
                             if h.get("pnl_brut", h["pnl_eur"]) > 0)
        total = len(self.historique)
        return {
            "capital_initial": round(self.capital_initial, 2),
            "capital_total": round(self.capital_total(), 2),
            "capital_disponible": round(self.capital_disponible(), 2),
            "positions_ouvertes": len(self._positions),
            "positions_max": config.MAX_POSITIONS,
            "pnl_realise": round(pnl_realise, 2),
            "frais_payes": round(frais_payes, 2),
            "pnl_latent": round(pnl_latent - frais_a_venir, 2),
            "pnl_latent_brut": round(pnl_latent, 2),
            "trades_clotures": total,
            "taux_reussite": round(100 * gagnants / total, 1) if total else 0.0,
            # Ecart revelateur : des trades gagnants en brut mais perdants
            # une fois les frais payes.
            "taux_reussite_brut": (round(100 * gagnants_bruts / total, 1)
                                   if total else 0.0),
        }
