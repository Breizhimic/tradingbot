"""
Moteur de decision : transforme les analyses de sentiment en ordres.

Regles appliquees :
  - Un signal isole ne declenche rien. Il faut CONFIRMATION_REQUISE sources
    independantes allant dans le meme sens, dans une fenetre de
    CONFIRMATION_WINDOW secondes.
  - Sentiment positif  -> achat (position longue)
  - Sentiment negatif  -> vente a decouvert (position courte)
  - Sentiment neutre   -> aucune action
  - Taille de position : POSITION_SIZE_PCT du capital disponible
  - Plafond de MAX_POSITIONS positions simultanees
  - Une seule position par valeur a la fois
  - Aucune ouverture hors horaires de marche
"""

import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

import pytz

import config
from journal import journal
from notifications import bilan_si_fin_de_seance
from secteurs import secteur
from sentiment import Analyse

log = logging.getLogger("decision")
PARIS = pytz.timezone(config.TIMEZONE)


# ==========================================================================
# Fenetre de confirmation
# ==========================================================================

@dataclass
class SignalEnAttente:
    """
    Un signal detecte qui attend d'etre confirme.

    Tant que le compte de confirmations n'atteint pas le seuil, aucun
    ordre n'est passe. Si la fenetre expire, le signal est abandonne.

    Selon CONFIRMATION_SOURCES_DISTINCTES, on compte soit les medias
    distincts, soit les depeches distinctes.
    """
    ticker: str
    sens: str                      # "LONG" ou "SHORT"
    premier_timestamp: float
    sources: set = field(default_factory=set)
    empreintes: set = field(default_factory=set)
    scores: list = field(default_factory=list)
    titres: list = field(default_factory=list)

    @property
    def nb_confirmations(self) -> int:
        if config.CONFIRMATION_SOURCES_DISTINCTES:
            return len(self.sources)
        return len(self.empreintes)

    @property
    def score_moyen(self) -> float:
        return sum(self.scores) / len(self.scores) if self.scores else 0.0

    @property
    def expire(self) -> bool:
        return (time.time() - self.premier_timestamp) > config.CONFIRMATION_WINDOW

    @property
    def confirme(self) -> bool:
        return self.nb_confirmations >= config.CONFIRMATION_REQUISE


class GestionnaireConfirmation:
    """
    Maintient l'etat des signaux en cours de confirmation.

    Structure legere en memoire : un dictionnaire ticker -> SignalEnAttente,
    nettoye en continu par un thread de purge.
    """

    def __init__(self, on_event=None):
        self.en_attente: dict[str, SignalEnAttente] = {}
        self._lock = threading.Lock()
        self.on_event = on_event or (lambda *a, **k: None)

    def soumettre(self, analyse: Analyse, sens: str) -> SignalEnAttente | None:
        """
        Enregistre un signal. Retourne le signal s'il vient d'atteindre
        le seuil de confirmation, sinon None.
        """
        ticker = analyse.news.ticker
        source = analyse.news.source

        with self._lock:
            sig = self.en_attente.get(ticker)

            # Signal existant mais expire ou de sens oppose -> on repart de zero
            if sig and (sig.expire or sig.sens != sens):
                sig = None

            if sig is None:
                sig = SignalEnAttente(
                    ticker=ticker,
                    sens=sens,
                    premier_timestamp=time.time(),
                )
                self.en_attente[ticker] = sig

            deja_confirme = sig.confirme
            sig.sources.add(source)
            sig.empreintes.add(analyse.news.empreinte)
            sig.scores.append(analyse.score)
            sig.titres.append(analyse.news.titre)

            self.on_event("confirmation", {
                "ticker": ticker,
                "sens": sens,
                "confirmations": sig.nb_confirmations,
                "requis": config.CONFIRMATION_REQUISE,
                "score_moyen": round(sig.score_moyen, 3),
                "source": source,
            })

            # On ne declenche qu'au moment precis du franchissement du seuil
            if sig.confirme and not deja_confirme:
                self.en_attente.pop(ticker, None)
                return sig

        return None

    def purger(self):
        """Retire les signaux dont la fenetre est expiree."""
        with self._lock:
            expires = [t for t, s in self.en_attente.items() if s.expire]
            for t in expires:
                sig = self.en_attente.pop(t)
                self.on_event("signal_expire", {
                    "ticker": t,
                    "sens": sig.sens,
                    "confirmations": sig.nb_confirmations,
                })


# ==========================================================================
# Horaires de marche
# ==========================================================================

def _heure_paris() -> datetime:
    return datetime.now(PARIS)


def _hhmm_en_minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def marche_ouvert() -> bool:
    """Vrai si Euronext Paris est en seance (jours ouvres uniquement)."""
    now = _heure_paris()
    if now.weekday() >= 5:          # samedi / dimanche
        return False
    minutes = now.hour * 60 + now.minute
    return (_hhmm_en_minutes(config.MARKET_OPEN)
            <= minutes <
            _hhmm_en_minutes(config.MARKET_CLOSE))


def peut_ouvrir_position() -> bool:
    """
    Vrai si on est dans la fenetre d'ouverture de positions.

    Bornee des deux cotes : trop tot, les donnees differees n'ont encore
    rien a offrir et le bot achete sur la cloture de la veille ; trop
    tard, la position n'a plus le temps de se developper avant la
    cloture generale.
    """
    if not marche_ouvert():
        return False
    now = _heure_paris()
    minutes = now.hour * 60 + now.minute
    return (_hhmm_en_minutes(config.NO_NEW_POSITION_BEFORE)
            <= minutes <
            _hhmm_en_minutes(config.NO_NEW_POSITION_AFTER))


def heure_cloture_generale() -> bool:
    """Vrai s'il est temps de solder toutes les positions."""
    if not config.CLOSE_ALL_AT_EOD:
        return False
    now = _heure_paris()
    if now.weekday() >= 5:
        return False
    minutes = now.hour * 60 + now.minute
    return minutes >= _hhmm_en_minutes(config.EOD_CLOSE_TIME)


# ==========================================================================
# Moteur de decision
# ==========================================================================

class MoteurDecision:
    """
    Recoit les analyses de sentiment, applique les regles,
    et demande au broker d'agir.

    Le broker est injecte (interface ConnecteurIBKR) pour pouvoir
    tester le moteur sans connexion reelle.
    """

    def __init__(self, broker, on_event=None):
        self.broker = broker
        self.on_event = on_event or (lambda *a, **k: None)
        self.confirmations = GestionnaireConfirmation(on_event=self.on_event)
        self.stats = {
            "signaux_recus": 0,
            "ordres_envoyes": 0,
            "refus_plafond": 0,
            "refus_horaire": 0,
            "refus_deja_investi": 0,
            "refus_capital": 0,
            "refus_short_desactive": 0,
            "refus_secteur": 0,
            "refus_coupe_circuit": 0,
            "refus_quota_jour": 0,
            "signaux_uniques": 0,
        }
        self._stop = False

    # ---------------- Entree principale ----------------

    def traiter(self, analyse: Analyse):
        """Point d'entree appele par les workers de sentiment."""
        niveau = analyse.niveau
        ticker = analyse.news.ticker

        # 1. Le sentiment neutre n'appelle aucune action
        if niveau == "neutre":
            journal.consigner(analyse, "ignore", "sentiment neutre")
            return

        self.stats["signaux_recus"] += 1

        # 2. Determiner le sens suggere par le sentiment.
        #    On le calcule toujours, y compris quand le short est desactive :
        #    un signal negatif reste utile pour sortir d'une position longue.
        if niveau in config.SIGNAUX_ACHAT:
            sens = "LONG"
        elif niveau in config.SIGNAUX_SHORT:
            sens = "SHORT"
        else:
            return

        # 3. Si une position est deja ouverte sur cette valeur, le signal
        #    sert eventuellement de sortie anticipee plutot que d'entree.
        position = self.broker.position(ticker)
        if position is not None:
            journal.consigner(analyse, "ignore", "position deja ouverte", sens)
            self._verifier_inversion(position, sens, analyse)
            return

        # 4. Ouverture d'une position courte : verifier qu'elle est autorisee.
        #    Sans compte sur marge, le broker refuserait l'ordre de toute facon.
        if sens == "SHORT" and not config.AUTORISER_SHORT:
            self.stats["refus_short_desactive"] += 1
            journal.consigner(analyse, "refus",
                              "vente a decouvert desactivee", sens)
            self.on_event("refus", {
                "ticker": ticker,
                "raison": "vente a decouvert desactivee (compte cash)",
            })
            return

        # 5. Facteur de taille : une depeche descriptive rend compte d'un
        #    mouvement deja survenu, on y engage moins.
        facteur = 1.0
        if analyse.news.descriptif and config.TRAITEMENT_DESCRIPTIF == "reduire":
            facteur = config.TAILLE_DESCRIPTIF

        # 6. Signal exceptionnellement net : entree possible sans confirmation,
        #    mais en position reduite (voir _signal_unique_eligible).
        if self._signal_unique_eligible(analyse):
            signal = SignalEnAttente(
                ticker=ticker,
                sens=sens,
                premier_timestamp=time.time(),
                sources={analyse.news.source},
                empreintes={analyse.news.empreinte},
                scores=[analyse.score],
                titres=[analyse.news.titre],
            )
            self.stats["signaux_uniques"] += 1
            self.on_event("signal_unique", {
                "ticker": ticker,
                "sens": sens,
                "niveau": analyse.niveau,
                "libelle": analyse.libelle,
                "confiance": round(analyse.confiance, 3),
                "source": analyse.news.source,
                "titre": analyse.news.titre,
                "taille": config.SIGNAL_UNIQUE_TAILLE,
            })
            self._executer(signal, analyse,
                           facteur_taille=config.SIGNAL_UNIQUE_TAILLE * facteur)
            return

        # 7. Sinon, soumettre a confirmation multi-sources
        signal = self.confirmations.soumettre(analyse, sens)
        if signal is None:
            # Pas encore assez de depeches concordantes. Consigne quand
            # meme : si la quasi-totalite des signaux meurt ici, c'est que
            # la fenetre de confirmation est trop courte pour le rythme
            # reel de la collecte.
            journal.consigner(analyse, "ignore",
                              "en attente de confirmation", sens)
            return

        # 8. Signal confirme -> verifier les garde-fous puis passer l'ordre
        self._executer(signal, analyse, facteur_taille=facteur)

    def _signal_unique_eligible(self, analyse) -> bool:
        """
        Un ordre peut-il etre passe sur cette seule depeche ?

        Cinq conditions cumulatives, volontairement strictes : sans
        recoupement, c'est le seul rempart contre une reaction a du bruit.

        Le seuil de confiance depend du sens : un seuil unique
        n'autoriserait que les shorts (voir config.py).
        """
        if not config.SIGNAL_UNIQUE_AUTORISE:
            return False
        if analyse.niveau not in config.SIGNAL_UNIQUE_NIVEAUX:
            return False
        # Seuil propre a chaque sens : le modele est nettement plus sur
        # de lui sur le negatif, et un seuil unique reviendrait a
        # n'autoriser que les shorts (voir config.py).
        seuil = (config.SIGNAL_UNIQUE_CONFIANCE_MIN_LONG
                 if analyse.niveau in config.SIGNAUX_ACHAT
                 else config.SIGNAL_UNIQUE_CONFIANCE_MIN)
        if analyse.confiance < seuil:
            return False
        # Une depeche descriptive rend compte d'un mouvement deja fait :
        # sa nettete mesure l'ampleur du passe, pas la portee du futur.
        # C'est le pire cas pour se passer de recoupement.
        if (config.SIGNAL_UNIQUE_EXCLUT_DESCRIPTIF
                and analyse.news.descriptif):
            return False
        if (config.SIGNAL_UNIQUE_SOURCES
                and analyse.news.source not in config.SIGNAL_UNIQUE_SOURCES):
            return False
        return True

    # ---------------- Garde-fous et execution ----------------

    def _refuser(self, cle: str, analyse: "Analyse", ticker: str,
                 raison: str, sens: str = "-"):
        """
        Refus d'un signal : compteur, evenement dashboard, journal.

        Regroupe les trois gestes en un seul appel — les sept garde-fous
        de _executer les repetaient a l'identique, et le journal aurait
        fini par etre oublie sur l'un d'eux.
        """
        self.stats[cle] += 1
        journal.consigner(analyse, "refus", raison, sens)
        self.on_event("refus", {"ticker": ticker, "raison": raison})

    def _executer(self, signal: SignalEnAttente, analyse: Analyse,
                  facteur_taille: float = 1.0):
        ticker = signal.ticker

        if not peut_ouvrir_position():
            self._refuser("refus_horaire", analyse, ticker,
                          "hors horaires", signal.sens)
            return

        if self.broker.nb_positions() >= config.MAX_POSITIONS:
            self._refuser("refus_plafond", analyse, ticker,
                          f"plafond de {config.MAX_POSITIONS} positions atteint",
                          signal.sens)
            return

        # Coupe-circuit journalier : au-dela d'un certain niveau de pertes
        # realisees, on cesse d'ouvrir. Les positions en cours restent
        # surveillees et soldees normalement.
        enveloppe = self.broker.capital_total()
        perte_jour = self.broker.pnl_jour()
        seuil = -abs(config.PERTE_MAX_JOURNALIERE) * enveloppe
        if perte_jour <= seuil:
            self._refuser("refus_coupe_circuit", analyse, ticker,
                          f"coupe-circuit : {perte_jour:+.2f} EUR sur la seance "
                          f"(seuil {seuil:.2f} EUR)", signal.sens)
            return

        if self.broker.ordres_du_jour() >= config.MAX_ORDRES_PAR_JOUR:
            self._refuser("refus_quota_jour", analyse, ticker,
                          f"quota de {config.MAX_ORDRES_PAR_JOUR} ordres/jour "
                          f"atteint", signal.sens)
            return

        # Concentration sectorielle : les nouvelles arrivent par secteur,
        # et les cours d'un meme secteur bougent ensemble. Sans cette
        # limite, vingt lignes bancaires donneraient l'illusion d'une
        # diversification inexistante.
        sect = secteur(ticker)
        deja = sum(1 for p in self.broker.positions_ouvertes()
                   if secteur(p.ticker) == sect)
        if deja >= config.MAX_POSITIONS_PAR_SECTEUR:
            self._refuser("refus_secteur", analyse, ticker,
                          f"{deja} position(s) deja ouvertes sur le secteur "
                          f"{sect} (max {config.MAX_POSITIONS_PAR_SECTEUR})",
                          signal.sens)
            return

        if self.broker.position(ticker) is not None:
            self._refuser("refus_deja_investi", analyse, ticker,
                          "position deja ouverte", signal.sens)
            return

        # Taille de position, eventuellement reduite pour un signal
        # non recoupe ou une depeche descriptive.
        #
        # La base de calcul depend de BASE_TAILLE_POSITION : sur le
        # capital total, toutes les lignes font la meme taille ; sur le
        # capital disponible, elles retrecissent a chaque ouverture.
        if config.BASE_TAILLE_POSITION == "total":
            base = self.broker.capital_total()
        else:
            base = self.broker.capital_disponible()

        montant_plein = base * config.POSITION_SIZE_PCT
        montant = montant_plein * facteur_taille

        # Une reduction ne doit pas rendre l'ordre irrentable. Si la
        # position pleine serait viable mais que la version reduite
        # tombe sous le seuil, on la ramene au minimum rentable :
        # l'exposition reste moindre, et l'ordre garde un sens economique.
        if (facteur_taille < 1.0
                and config.REDUCTION_SOUS_SEUIL == "plancher"
                and montant < config.MIN_ORDER_VALUE
                and montant_plein >= config.MIN_ORDER_VALUE):
            montant = config.MIN_ORDER_VALUE

        # Ne jamais engager plus que les liquidites reellement disponibles
        dispo = self.broker.capital_disponible()
        if montant > dispo:
            montant = dispo

        if montant < config.MIN_ORDER_VALUE:
            self._refuser("refus_capital", analyse, ticker,
                          f"montant {montant:.2f} EUR sous le minimum "
                          f"({config.MIN_ORDER_VALUE:.2f} EUR)", signal.sens)
            return

        unique = facteur_taille < 1.0
        self.on_event("decision", {
            "ticker": ticker,
            "sens": signal.sens,
            "montant": round(montant, 2),
            "score": round(signal.score_moyen, 3),
            "niveau": analyse.niveau,
            "libelle": analyse.libelle,
            "sources": list(signal.sources),
            "titres": signal.titres[:3],
            "signal_unique": unique,
        })

        if unique:
            motif = (f"{analyse.libelle} — depeche unique "
                     f"(confiance {analyse.confiance:.0%}, position reduite)")
        else:
            motif = f"{analyse.libelle} ({signal.nb_confirmations} depeches)"

        ok = self.broker.ouvrir_position(
            ticker=ticker,
            sens=signal.sens,
            montant_eur=montant,
            motif=motif,
        )
        if ok:
            self.stats["ordres_envoyes"] += 1
            journal.consigner(analyse, "ordre", motif, signal.sens, montant)
        else:
            journal.consigner(analyse, "refus", "ordre refuse par le broker",
                              signal.sens, montant)

    def _verifier_inversion(self, position, sens_signal: str, analyse: Analyse):
        """
        Sortie anticipee : si le sentiment s'inverse alors qu'une position
        est ouverte, on sort sans attendre le seuil de prix.
        """
        if not config.SORTIE_SUR_INVERSION:
            return

        inverse = (
            (position.sens == "LONG" and sens_signal == "SHORT") or
            (position.sens == "SHORT" and sens_signal == "LONG")
        )
        if not inverse:
            return

        # On exige la meme rigueur de confirmation pour sortir
        signal = self.confirmations.soumettre(analyse, sens_signal)
        if signal is None:
            return

        self.on_event("decision", {
            "ticker": position.ticker,
            "sens": "CLOTURE",
            "raison": "inversion du sentiment",
            "niveau": analyse.niveau,
            "libelle": analyse.libelle,
        })
        self.broker.fermer_position(position.ticker, motif="inversion sentiment")

    # ---------------- Surveillance des positions ----------------

    def boucle_surveillance(self):
        """
        Thread de fond : verifie en continu les seuils de sortie
        (+3% / -3%) et la cloture de fin de seance.
        """
        while not self._stop:
            try:
                self.confirmations.purger()

                if heure_cloture_generale():
                    for pos in self.broker.positions_ouvertes():
                        self.broker.fermer_position(pos.ticker, motif="fin de seance")
                    # Une fois toutes les lignes soldees, le recapitulatif
                    # du jour. Protege contre la repetition : la boucle
                    # repasse ici toutes les 5 s jusqu'a minuit.
                    if not self.broker.positions_ouvertes():
                        bilan_si_fin_de_seance(self.broker)

                elif marche_ouvert():
                    for pos in self.broker.positions_ouvertes():
                        self._verifier_seuils(pos)

            except Exception as e:
                log.exception("Erreur surveillance : %s", e)

            time.sleep(config.POSITION_CHECK_INTERVAL)

    def _verifier_seuils(self, pos):
        """Applique le take profit et le stop loss."""
        pnl = self.broker.pnl_pct(pos.ticker)
        if pnl is None:
            return

        if pnl >= config.TAKE_PROFIT_PCT:
            self.on_event("sortie", {
                "ticker": pos.ticker,
                "type": "take_profit",
                "pnl_pct": round(pnl * 100, 2),
            })
            self.broker.fermer_position(pos.ticker, motif="take profit")

        elif pnl <= config.STOP_LOSS_PCT:
            self.on_event("sortie", {
                "ticker": pos.ticker,
                "type": "stop_loss",
                "pnl_pct": round(pnl * 100, 2),
            })
            self.broker.fermer_position(pos.ticker, motif="stop loss")

    def demarrer_surveillance(self):
        t = threading.Thread(target=self.boucle_surveillance, daemon=True)
        t.start()
        return t

    def arreter(self):
        self._stop = True
