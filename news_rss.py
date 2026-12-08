"""
Collecte des actualites depuis des flux RSS francais.

Remplace Finnhub, dont le plan gratuit ne couvre que les valeurs
americaines (403 sur toutes les valeurs Euronext).

Principe : plusieurs flux sont interroges en parallele a intervalle
regulier. Chaque depeche est rattachee a une valeur du SBF 120,
dedupliquee, puis poussee dans la file de traitement.

Avoir plusieurs sources n'est pas seulement une securite : c'est ce
qui rend possible la confirmation croisee exigee avant tout ordre.
"""

import hashlib
import logging
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from email.utils import parsedate_to_datetime

import redis
import requests

import config
from matching import rattacher

log = logging.getLogger("rss")


# ==========================================================================
# Structure d'une depeche
# ==========================================================================

@dataclass
class NewsItem:
    ticker: str
    titre: str
    resume: str
    source: str
    url: str
    timestamp: float
    empreinte: str
    # True si la depeche decrit un mouvement de cours deja survenu
    # plutot qu'une information nouvelle (voir matching.est_descriptif)
    descriptif: bool = False

    def to_dict(self):
        return asdict(self)

    @staticmethod
    def from_dict(d):
        return NewsItem(**d)


# ==========================================================================
# Lecture d'un flux RSS
# ==========================================================================

ENTETES = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) TradingBot/1.0",
    "Accept": "application/rss+xml, application/xml, text/xml",
}

# En-tetes de repli, essayes une seule fois quand la source refuse l'acces.
#
# Le flux AMF Communiques renvoie 403 au bot alors que la meme requete,
# passee a la main depuis la meme machine avec ces memes en-tetes, renvoie
# 200. Le refus est donc intermittent — probablement un pare-feu applicatif
# qui note le client. Une seconde tentative avec une signature de
# navigateur complet coute une requete et recupere la source quand elle
# est la cause.
ENTETES_NAVIGATEUR = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
    "Accept-Language": "fr-FR,fr;q=0.9,en-US;q=0.8,en;q=0.7",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
}


def _texte(element, *balises) -> str:
    """Recupere le premier des champs demandes, ou une chaine vide."""
    for b in balises:
        e = element.find(b)
        if e is not None and e.text:
            return e.text.strip()
    return ""


def _horodatage(element) -> float:
    """
    Convertit la date de publication en epoch.

    Certains flux annoncent "GMT" alors qu'ils publient en heure locale
    francaise (constate sur ABC Bourse). La depeche parait alors publiee
    dans le futur, de 1 a 2 heures selon la saison.

    On ne cherche pas a deviner le fuseau reel de chaque source : une
    date dans le futur est simplement ramenee a maintenant. Une depeche
    fraiche reste fraiche, et aucune ne peut etre rejetee a tort pour
    une raison de fuseau.
    """
    brut = _texte(element, "pubDate", "date", "published")
    if not brut:
        return time.time()
    try:
        ts = parsedate_to_datetime(brut).timestamp()
    except (TypeError, ValueError):
        return time.time()

    maintenant = time.time()
    if ts > maintenant:
        return maintenant
    return ts


def _ecart_futur(element) -> float:
    """Ecart en secondes entre la date annoncee et maintenant, si future."""
    brut = _texte(element, "pubDate", "date", "published")
    if not brut:
        return 0.0
    try:
        return max(0.0, parsedate_to_datetime(brut).timestamp() - time.time())
    except (TypeError, ValueError):
        return 0.0


# ==========================================================================
# Sante des sources et mise en pause progressive
#
# Constate le 19/08 : "AMF Communiques : code 403" trente et une fois dans
# la journee. Le flux repond pourtant normalement — verifie a la main le
# 24/08, il rend 200. C'est l'insistance qui le fait fermer : relu toutes
# les 10 minutes sans jamais tenir compte des echecs, le bot se faisait
# bloquer.
#
# (Le contenu de ce flux s'est revele sans valeur pour le trading — voir
# le commentaire dans sources.py. Le mecanisme de back-off, lui, vaut
# pour toutes les sources.)
#
# Chaque echec double donc le delai avant la tentative suivante, jusqu'a
# une heure. Un succes remet le compteur a zero.
# ==========================================================================

ETAT_SOURCES: dict[str, dict] = {}

PAUSE_INITIALE = 120        # secondes apres le premier echec
PAUSE_MAX = 3600            # plafond : une heure


def _signaler_echec(nom_source: str, raison: str):
    etat = ETAT_SOURCES.setdefault(nom_source, {"echecs": 0, "reprise": 0.0})
    etat["echecs"] += 1
    etat["raison"] = raison
    pause = min(PAUSE_MAX, PAUSE_INITIALE * (2 ** (etat["echecs"] - 1)))
    etat["reprise"] = time.time() + pause
    niveau = log.warning if etat["echecs"] <= 3 else log.debug
    niveau("%s : %s (echec %d, nouvelle tentative dans %d min)",
           nom_source, raison, etat["echecs"], pause // 60)


def _signaler_succes(nom_source: str):
    etat = ETAT_SOURCES.get(nom_source)
    if etat and etat["echecs"]:
        log.info("%s : de nouveau joignable apres %d echec(s)",
                 nom_source, etat["echecs"])
    ETAT_SOURCES[nom_source] = {"echecs": 0, "reprise": 0.0}


def source_en_pause(nom_source: str) -> bool:
    """Vrai si la source est encore en periode d'attente apres un echec."""
    etat = ETAT_SOURCES.get(nom_source)
    return bool(etat and time.time() < etat["reprise"])


# Caracteres interdits par la norme XML 1.0. Certains flux en laissent
# passer, ce qui rend tout le document illisible : "not well-formed
# (invalid token)". Constate sur ABC Chroniques.
_CARACTERES_INVALIDES = re.compile(
    rb"[\x00-\x08\x0b\x0c\x0e-\x1f]")

# Esperluette isolee : "Marks & Spencer" au lieu de "Marks &amp; Spencer".
_ESPERLUETTE_NUE = re.compile(rb"&(?!#?\w{1,8};)")


def _reparer_xml(contenu: bytes) -> bytes:
    """
    Rend analysable un flux legerement malforme.

    Un document rejete en bloc pour un seul caractere fait perdre toutes
    ses depeches. On tente une reparation minimale avant d'abandonner :
    caracteres de controle interdits, esperluettes non echappees.
    """
    contenu = _CARACTERES_INVALIDES.sub(b"", contenu)
    return _ESPERLUETTE_NUE.sub(b"&amp;", contenu)


def lire_flux(url: str, nom_source: str, timeout: int = 15) -> list[dict]:
    """
    Telecharge et analyse un flux RSS.

    Retourne une liste de depeches brutes. Un flux indisponible
    renvoie une liste vide : la panne d'une source ne doit jamais
    interrompre les autres.
    """
    try:
        rep = requests.get(url, headers=ENTETES, timeout=timeout)

        # Acces refuse : seconde et derniere tentative avec une signature
        # de navigateur complet (voir ENTETES_NAVIGATEUR).
        if rep.status_code in (401, 403, 429):
            rep = requests.get(url, headers=ENTETES_NAVIGATEUR, timeout=timeout)
            if rep.status_code == 200:
                log.info("%s : accepte au second essai (en-tetes navigateur)",
                         nom_source)

        if rep.status_code != 200:
            _signaler_echec(nom_source, f"code {rep.status_code}")
            return []

        try:
            racine = ET.fromstring(rep.content)
        except ET.ParseError:
            # Seconde chance apres reparation. Si elle echoue aussi,
            # l'exception remonte au gestionnaire ci-dessous.
            racine = ET.fromstring(_reparer_xml(rep.content))
            log.info("%s : flux malforme, repare et analyse", nom_source)

        _signaler_succes(nom_source)
        articles = []
        futurs = 0

        # RSS 2.0 : channel/item — Atom : entry
        elements = racine.findall(".//item") or racine.findall(
            ".//{http://www.w3.org/2005/Atom}entry")

        for el in elements:
            titre = _texte(el, "title", "{http://www.w3.org/2005/Atom}title")
            if not titre:
                continue
            lien = _texte(el, "link", "guid")
            if not lien:
                e = el.find("{http://www.w3.org/2005/Atom}link")
                lien = e.get("href", "") if e is not None else ""

            if _ecart_futur(el) > 600:
                futurs += 1

            articles.append({
                "titre": titre,
                "resume": _texte(el, "description", "summary",
                                 "{http://www.w3.org/2005/Atom}summary"),
                "url": lien,
                "timestamp": _horodatage(el),
                "source": nom_source,
            })

        if futurs:
            log.debug("%s : %d depeche(s) datee(s) dans le futur "
                      "(fuseau mal declare) — ramenees a maintenant",
                      nom_source, futurs)
        return articles

    except ET.ParseError as e:
        _signaler_echec(nom_source, f"flux illisible ({e})")
        return []
    except requests.RequestException as e:
        _signaler_echec(nom_source, f"injoignable ({type(e).__name__})")
        return []


# ==========================================================================
# Deduplication
# ==========================================================================

class Deduplicateur:
    """
    Empeche d'analyser deux fois la meme information.

    Les flux RSS renvoient les memes articles a chaque interrogation :
    sans deduplication, le bot analyserait cent fois la meme depeche
    et declencherait des ordres en boucle.

    L'empreinte porte sur les mots significatifs du titre, pas sur le
    titre exact : deux sources qui formulent differemment la meme
    information produisent alors la meme empreinte.
    """

    MOTS_VIDES = {
        "le", "la", "les", "un", "une", "des", "de", "du", "et", "au", "aux",
        "en", "pour", "par", "sur", "dans", "avec", "son", "sa", "ses", "se",
        "est", "sont", "a", "the", "of", "to", "in", "for", "on", "at",
    }

    def __init__(self, r: redis.Redis):
        self.r = r

    @classmethod
    def empreinte(cls, ticker: str, titre: str) -> str:
        t = re.sub(r"[^\w\s]", " ", titre.lower())
        mots = [m for m in t.split() if m not in cls.MOTS_VIDES and len(m) > 2]
        mots = sorted(set(mots))
        return hashlib.sha256(f"{ticker}|{' '.join(mots)}".encode()).hexdigest()[:20]

    def est_nouveau(self, ticker: str, titre: str) -> tuple[bool, str]:
        emp = self.empreinte(ticker, titre)
        pose = self.r.set(f"dedup:{emp}", "1", nx=True, ex=config.DEDUP_TTL)
        return (bool(pose), emp)


# ==========================================================================
# File de traitement
# ==========================================================================

import json


class FileNews:
    CLE = "queue:news"

    def __init__(self, r: redis.Redis):
        self.r = r

    def pousser(self, item: NewsItem):
        self.r.rpush(self.CLE, json.dumps(item.to_dict()))

    def tirer(self, timeout: int = 1) -> NewsItem | None:
        res = self.r.blpop(self.CLE, timeout=timeout)
        if res is None:
            return None
        return NewsItem.from_dict(json.loads(res[1]))

    def taille(self) -> int:
        return self.r.llen(self.CLE)


# ==========================================================================
# Collecteur
# ==========================================================================

class CollecteurRSS:
    """
    Interroge les flux configures en boucle et alimente la file.

    Le premier passage sert de reference : les depeches deja publiees
    avant le demarrage sont enregistrees comme vues, sans etre traitees.
    Sinon le bot ouvrirait des positions sur des informations
    potentiellement vieilles de plusieurs heures, deja integrees
    dans les cours.
    """

    def __init__(self, r: redis.Redis, on_event=None):
        self.r = r
        self.dedup = Deduplicateur(r)
        self.file = FileNews(r)
        self.on_event = on_event or (lambda *a, **k: None)
        self._stop = False
        self._amorcage = True
        self._rotation = 0
        self._derniere_lecture = {}
        self.stats = {
            "lues": 0,
            "retenues": 0,
            "doublons": 0,
            "macro": 0,
            "hors_sujet": 0,
            "bruit": 0,
            "sans_evenement": 0,
            "descriptives": 0,
            "non_rattachees": 0,
            "trop_anciennes": 0,
            "amorcage": 0,
        }
        self.sante = {}      # nom de source -> nb d'articles au dernier passage

    # ---------------- Traitement ----------------

    def _traiter(self, brut: dict):
        self.stats["lues"] += 1

        titre = brut["titre"]
        resume = brut.get("resume", "")

        ticker, motif = rattacher(titre, resume)
        if ticker is None:
            if motif == "depeche macro":
                self.stats["macro"] += 1
            elif motif == "hors sujet financier":
                self.stats["hors_sujet"] += 1
            elif motif == "bruit de flux":
                self.stats["bruit"] += 1
            elif motif == "sans evenement":
                self.stats["sans_evenement"] += 1
            else:
                self.stats["non_rattachees"] += 1
            return

        descriptif = motif == "titre descriptif"
        if descriptif:
            self.stats["descriptives"] += 1
            if config.TRAITEMENT_DESCRIPTIF == "ignorer":
                return

        age = time.time() - brut["timestamp"]
        if age > config.AGE_MAX_NEWS:
            self.stats["trop_anciennes"] += 1
            return

        nouveau, empreinte = self.dedup.est_nouveau(ticker, titre)
        if not nouveau:
            self.stats["doublons"] += 1
            return

        # Amorcage : on memorise sans traiter, sauf pour les depeches
        # vraiment fraiches, que le marche n'a pas encore digerees.
        if self._amorcage and age > config.AMORCAGE_AGE_TRAITE:
            self.stats["amorcage"] += 1
            return

        item = NewsItem(
            ticker=ticker,
            titre=titre,
            resume=resume,
            source=brut["source"],
            url=brut.get("url", ""),
            timestamp=brut["timestamp"],
            empreinte=empreinte,
            descriptif=descriptif,
        )
        self.file.pousser(item)
        self.stats["retenues"] += 1
        self.on_event("news_recue", item.to_dict())
        log.info("[%s]%s %s | %s", ticker,
                 " (descriptif)" if descriptif else "",
                 brut["source"], titre[:70])

    # ---------------- Boucle ----------------

    def _passage(self, tout: bool = False):
        """
        Un tour de collecte.

        Les fils generalistes sont relus a chaque cycle : ils publient
        souvent et leur fraicheur compte.

        Les requetes ciblees par societe sont bien plus nombreuses. Les
        interroger toutes a chaque cycle serait inutilement agressif :
        on en traite quelques lots par cycle, en rotation, ce qui couvre
        l'univers complet en quelques minutes.
        """
        maintenant = time.time()
        ciblees = [s for s in config.FLUX_RSS if s.get("cible")]

        # Fils generalistes : uniquement ceux dont la periode est echue.
        a_lire = []
        for s in config.FLUX_RSS:
            if s.get("cible"):
                continue
            periode = s.get("periode", config.RSS_INTERVALLE)
            derniere = self._derniere_lecture.get(s["nom"], 0)
            if tout or (maintenant - derniere) >= periode:
                a_lire.append(s)
                self._derniere_lecture[s["nom"]] = maintenant

        if ciblees:
            if tout:
                a_lire.extend(ciblees)
            else:
                n = config.LOTS_CIBLES_PAR_CYCLE
                debut = self._rotation % len(ciblees)
                for i in range(min(n, len(ciblees))):
                    a_lire.append(ciblees[(debut + i) % len(ciblees)])
                self._rotation += n

        for source in a_lire:
            if self._stop:
                return
            # Une source en echec est laissee tranquille : insister lui
            # fait fermer la porte (voir ETAT_SOURCES).
            if source_en_pause(source["nom"]):
                continue
            articles = lire_flux(source["url"], source["nom"])
            self.sante[source["nom"]] = len(articles)

            # Une source qui echoue trois fois de suite est hors service
            # pour un moment : le back-off l'a deja repoussee a 8 minutes.
            etat = ETAT_SOURCES.get(source["nom"], {})
            if etat.get("echecs", 0) == config.ECHECS_AVANT_ALERTE:
                self.on_event("source_bloquee", {
                    "source": source["nom"],
                    "raison": etat.get("raison", ""),
                    "echecs": etat["echecs"],
                })
            for a in articles:
                self._traiter(a)
            time.sleep(config.DELAI_ENTRE_FLUX)

    def demarrer(self):
        """Boucle principale. A lancer dans un thread."""
        n_gen = sum(1 for s in config.FLUX_RSS if not s.get("cible"))
        n_cib = sum(1 for s in config.FLUX_RSS if s.get("cible"))
        log.info("Collecte : %d fil(s) generaliste(s) + %d requete(s) ciblee(s) "
                 "(%d lots par cycle)",
                 n_gen, n_cib, config.LOTS_CIBLES_PAR_CYCLE)

        # Premier passage : on lit TOUT pour constituer la reference,
        # sinon les lots non encore interroges enverraient des archives
        # au premier cycle ou ils sont lus.
        self._passage(tout=True)
        vivantes = [n for n, c in self.sante.items() if c > 0]
        mortes = [n for n, c in self.sante.items() if c == 0]

        log.info("Amorcage : %d depeche(s) memorisee(s) sans traitement, "
                 "%d retenue(s) car publiee(s) il y a moins de %d min.",
                 self.stats["amorcage"], self.stats["retenues"],
                 config.AMORCAGE_AGE_TRAITE // 60)
        log.info("Filtrage : %d macro, %d hors univers, %d trop anciennes, "
                 "%d bruit de flux, %d sans evenement",
                 self.stats["macro"], self.stats["non_rattachees"],
                 self.stats["trop_anciennes"], self.stats["bruit"],
                 self.stats["sans_evenement"])
        log.info("Sources actives : %s", ", ".join(vivantes) if vivantes else "AUCUNE")
        if mortes:
            log.warning("Sources muettes : %s", ", ".join(mortes))
        if not vivantes:
            log.error("Aucune source ne repond — le bot ne recevra rien. "
                      "Lance 'python diag_rss.py' pour diagnostiquer.")

        self.on_event("rss_pret", {
            "sources_actives": vivantes,
            "sources_muettes": mortes,
            "memorisees": self.stats["amorcage"],
        })

        self._amorcage = False

        while not self._stop:
            debut = time.time()
            try:
                self._passage()
            except Exception as e:
                log.exception("Erreur pendant la collecte : %s", e)
            attente = max(5, config.RSS_INTERVALLE - (time.time() - debut))
            time.sleep(attente)

    def arreter(self):
        self._stop = True
