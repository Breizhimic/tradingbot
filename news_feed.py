"""
Ingestion des actualites en temps reel.

Deux canaux complementaires :
  1. WebSocket Finnhub  -> push instantane des news
  2. Polling REST       -> filet de securite si le WebSocket decroche

Chaque news passe par une deduplication (hash Redis) avant d'etre
poussee dans la file de traitement.
"""

import asyncio
import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta

import redis
import requests
import websocket

import config
from sbf120 import FINNHUB_SYMBOLS, resoudre_ticker

log = logging.getLogger("news")


# ==========================================================================
# Structure d'une news
# ==========================================================================

@dataclass
class NewsItem:
    """Une actualite rattachee a une valeur du SBF 120."""
    ticker: str          # Ticker IBKR (ex: "TTE")
    titre: str
    resume: str
    source: str          # Ex: "Reuters", "Les Echos"
    url: str
    timestamp: float     # Epoch de publication
    empreinte: str       # Hash de deduplication

    def to_dict(self):
        return asdict(self)

    @staticmethod
    def from_dict(d):
        return NewsItem(**d)


# ==========================================================================
# Deduplication
# ==========================================================================

class Deduplicateur:
    """
    Empeche d'analyser deux fois la meme information.

    Principe : on normalise le titre (minuscules, ponctuation retiree,
    mots vides supprimes), on le hache avec le ticker, et on garde
    cette empreinte en Redis pendant DEDUP_TTL secondes.

    En pratique cela elimine 50 a 70% du flux entrant, car une meme
    depeche est reprise par de nombreuses sources.
    """

    MOTS_VIDES = {
        "le", "la", "les", "un", "une", "des", "de", "du", "et", "a", "au",
        "aux", "en", "pour", "par", "sur", "dans", "the", "of", "to", "in",
        "for", "on", "at", "by", "with", "as", "is", "are", "says", "said",
    }

    def __init__(self, r: redis.Redis):
        self.r = r

    @classmethod
    def empreinte(cls, ticker: str, titre: str) -> str:
        """Calcule une empreinte stable pour un couple (valeur, titre)."""
        t = titre.lower()
        t = re.sub(r"[^\w\s]", " ", t)               # retire la ponctuation
        mots = [m for m in t.split() if m not in cls.MOTS_VIDES and len(m) > 2]
        mots = sorted(set(mots))                      # ordre indifferent
        base = f"{ticker}|{' '.join(mots)}"
        return hashlib.sha256(base.encode()).hexdigest()[:20]

    def est_nouveau(self, ticker: str, titre: str) -> tuple[bool, str]:
        """
        Retourne (True, empreinte) si la news n'a pas encore ete vue.
        Retourne (False, empreinte) si c'est un doublon.
        """
        emp = self.empreinte(ticker, titre)
        cle = f"dedup:{emp}"
        # SET NX : ne pose la cle que si elle n'existe pas -> atomique
        pose = self.r.set(cle, "1", nx=True, ex=config.DEDUP_TTL)
        return (bool(pose), emp)


# ==========================================================================
# File de traitement
# ==========================================================================

class FileNews:
    """File Redis simple : les news entrent d'un cote, les workers pompent de l'autre."""

    CLE = "queue:news"

    def __init__(self, r: redis.Redis):
        self.r = r

    def pousser(self, item: NewsItem):
        self.r.rpush(self.CLE, json.dumps(item.to_dict()))

    def tirer(self, timeout: int = 1) -> NewsItem | None:
        """Recupere la prochaine news, ou None si la file est vide."""
        res = self.r.blpop(self.CLE, timeout=timeout)
        if res is None:
            return None
        _, payload = res
        return NewsItem.from_dict(json.loads(payload))

    def taille(self) -> int:
        return self.r.llen(self.CLE)


# ==========================================================================
# Collecteur Finnhub
# ==========================================================================

class CollecteurNews:
    """
    Alimente la file de news depuis Finnhub.

    Le WebSocket gratuit de Finnhub est limite a 50 symboles simultanes.
    On l'utilise donc pour les 50 valeurs les plus liquides, et on complete
    par un polling REST sur l'ensemble du SBF 120.
    """

    WS_URL = "wss://ws.finnhub.io"
    REST_URL = "https://finnhub.io/api/v1/company-news"

    def __init__(self, r: redis.Redis, on_event=None):
        self.r = r
        self.dedup = Deduplicateur(r)
        self.file = FileNews(r)
        self.on_event = on_event or (lambda *a, **k: None)
        self.ws = None
        self._stop = False
        self.stats = {"recues": 0, "doublons": 0, "retenues": 0, "hors_univers": 0}

    # ---------------- WebSocket ----------------

    def _sur_message(self, _ws, message):
        try:
            data = json.loads(message)
        except json.JSONDecodeError:
            return

        if data.get("type") != "news":
            return

        for brut in data.get("data", []):
            self._traiter_brut(brut)

    def _sur_erreur(self, _ws, err):
        log.warning("WebSocket Finnhub : %s", err)

    def _sur_fermeture(self, _ws, code, msg):
        log.warning("WebSocket ferme (%s %s) — reconnexion dans 5s", code, msg)

    def _sur_ouverture(self, ws):
        log.info("WebSocket Finnhub connecte")
        # Le tier gratuit plafonne a 50 abonnements simultanes
        for sym in FINNHUB_SYMBOLS[:50]:
            ws.send(json.dumps({"type": "subscribe-news", "symbol": sym}))

    def demarrer_websocket(self):
        """Boucle de connexion avec reconnexion automatique."""
        while not self._stop:
            try:
                self.ws = websocket.WebSocketApp(
                    f"{self.WS_URL}?token={config.FINNHUB_API_KEY}",
                    on_message=self._sur_message,
                    on_error=self._sur_erreur,
                    on_close=self._sur_fermeture,
                    on_open=self._sur_ouverture,
                )
                self.ws.run_forever(ping_interval=20, ping_timeout=10)
            except Exception as e:
                log.error("WebSocket en erreur : %s", e)
            if not self._stop:
                time.sleep(5)

    # ---------------- Polling REST ----------------

    def _poll_valeur(self, symbole_finnhub: str):
        """Recupere les news recentes d'une valeur via l'API REST."""
        aujourdhui = datetime.utcnow().date()
        hier = aujourdhui - timedelta(days=1)
        try:
            rep = requests.get(
                self.REST_URL,
                params={
                    "symbol": symbole_finnhub,
                    "from": hier.isoformat(),
                    "to": aujourdhui.isoformat(),
                    "token": config.FINNHUB_API_KEY,
                },
                timeout=10,
            )
            if rep.status_code != 200:
                return
            for brut in rep.json():
                self._traiter_brut(brut, symbole_defaut=symbole_finnhub)
        except requests.RequestException as e:
            log.debug("Polling %s : %s", symbole_finnhub, e)

    def demarrer_polling(self):
        """
        Parcourt l'univers en continu.

        Le tier gratuit Finnhub autorise 60 requetes/minute. On repartit
        donc les 120 valeurs sur une rotation lente et reguliere.
        """
        i = 0
        n = len(FINNHUB_SYMBOLS)
        delai = 60.0 / 55  # ~55 requetes par minute, marge de securite
        while not self._stop:
            self._poll_valeur(FINNHUB_SYMBOLS[i % n])
            i += 1
            time.sleep(delai)

    # ---------------- Traitement commun ----------------

    def _traiter_brut(self, brut: dict, symbole_defaut: str | None = None):
        """Normalise, deduplique, et met en file une news brute Finnhub."""
        self.stats["recues"] += 1

        titre = (brut.get("headline") or "").strip()
        if not titre:
            return

        resume = (brut.get("summary") or "").strip()
        source = (brut.get("source") or "inconnu").strip()
        url = brut.get("url", "")
        ts = float(brut.get("datetime") or time.time())

        # Rattacher la news a une valeur du SBF 120
        cible = brut.get("related") or symbole_defaut or ""
        ticker = resoudre_ticker(cible) or resoudre_ticker(titre)
        if ticker is None:
            self.stats["hors_univers"] += 1
            return

        # Ignorer les news trop anciennes (> 2h) : elles sont deja dans les cours
        if time.time() - ts > 7200:
            return

        nouveau, empreinte = self.dedup.est_nouveau(ticker, titre)
        if not nouveau:
            self.stats["doublons"] += 1
            self.on_event("news_doublon", {"ticker": ticker, "titre": titre})
            return

        item = NewsItem(
            ticker=ticker,
            titre=titre,
            resume=resume,
            source=source,
            url=url,
            timestamp=ts,
            empreinte=empreinte,
        )
        self.file.pousser(item)
        self.stats["retenues"] += 1
        self.on_event("news_recue", item.to_dict())
        log.info("[NEWS] %s | %s | %s", ticker, source, titre[:80])

    def arreter(self):
        self._stop = True
        if self.ws:
            self.ws.close()
