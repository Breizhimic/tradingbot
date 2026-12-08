"""
Analyse de sentiment des actualites financieres, en francais.

Utilise bardsai/finance-sentiment-fr-base, un modele CamemBERT entraine
sur des textes financiers francais. Il tourne en local : aucun appel
reseau, aucune limite de requetes, environ 30 a 80 ms par depeche sur CPU.

Le modele produit trois probabilites (positive / negative / neutral).
On en derive un score continu entre -1 et +1, puis on le convertit
en cinq niveaux lisibles.
"""

import logging
import re
import threading
import time
from dataclasses import dataclass

import config
from journal import journal
from news_rss import FileNews, NewsItem

log = logging.getLogger("sentiment")


# ==========================================================================
# Resultat d'analyse
# ==========================================================================

NIVEAUX = ["tres_negatif", "negatif", "neutre", "positif", "tres_positif"]

LIBELLES = {
    "tres_positif": "Tres positif",
    "positif": "Positif",
    "neutre": "Neutre",
    "negatif": "Negatif",
    "tres_negatif": "Tres negatif",
}


@dataclass
class Analyse:
    news: NewsItem
    score: float         # -1.0 (tres negatif) a +1.0 (tres positif)
    niveau: str          # Un des NIVEAUX
    confiance: float     # 0.0 a 1.0
    duree_ms: float
    langue: str = "fr"   # modele effectivement utilise

    @property
    def libelle(self) -> str:
        return LIBELLES[self.niveau]

    def to_dict(self):
        return {
            "ticker": self.news.ticker,
            "titre": self.news.titre,
            "source": self.news.source,
            "url": self.news.url,
            "score": round(self.score, 3),
            "niveau": self.niveau,
            "libelle": self.libelle,
            "confiance": round(self.confiance, 3),
            "duree_ms": round(self.duree_ms, 1),
            "langue": self.langue,
            "timestamp": self.news.timestamp,
        }


# ==========================================================================
# Moteur FinBERT
# ==========================================================================

# ==========================================================================
# Detection de langue
# ==========================================================================

# Mots tres frequents et propres a chaque langue. Sur un titre de presse
# de quelques mots, compter ces marqueurs suffit largement : inutile de
# charger une bibliotheque de detection de langue pour ce besoin.
MARQUEURS_FR = {
    "le", "la", "les", "des", "du", "une", "un", "et", "est", "sont",
    "pour", "dans", "avec", "sur", "par", "au", "aux", "ses", "son", "sa",
    "plus", "apres", "selon", "vers", "chez", "cette", "ce", "qui", "que",
    "hausse", "baisse", "resultats", "objectif", "cours", "actions",
    "societe", "entreprise", "marche", "annonce", "millions", "milliards",
}

MARQUEURS_EN = {
    "the", "of", "to", "in", "for", "on", "at", "by", "with", "as", "is",
    "are", "was", "were", "from", "after", "over", "its", "their", "this",
    "that", "and", "but", "has", "have", "will", "says", "said",
    "shares", "stock", "earnings", "profit", "revenue", "results",
    "company", "market", "billion", "million", "quarter",
}


def detecter_langue(texte: str) -> str:
    """
    Retourne "fr", "en", ou "?" si indetermine.

    En cas de doute, mieux vaut repondre "?" : l'appelant utilisera
    alors le modele par defaut plutot qu'un modele inadapte.
    """
    mots = set(re.findall(r"\b[a-zA-ZaeiouAEIOUcC]+\b", texte.lower()))
    n_fr = len(mots & MARQUEURS_FR)
    n_en = len(mots & MARQUEURS_EN)

    if n_fr > n_en:
        return "fr"
    if n_en > n_fr:
        return "en"
    return "?"


# ==========================================================================
# Moteur
# ==========================================================================

class MoteurSentiment:
    """
    Encapsule les modeles de sentiment, un par langue.

    Chaque chargement telecharge ~440 Mo depuis HuggingFace, une seule
    fois, puis le modele est mis en cache localement.
    """

    def __init__(self):
        self.pipelines = {}          # "fr" / "en" -> pipeline
        self._lock = threading.Lock()

    def _charger_un(self, nom_modele: str, langue: str):
        from transformers import (
            AutoTokenizer,
            AutoModelForSequenceClassification,
            pipeline,
        )
        log.info("Chargement du modele %s (%s) ...", langue, nom_modele)
        t0 = time.time()
        tokenizer = AutoTokenizer.from_pretrained(nom_modele)
        modele = AutoModelForSequenceClassification.from_pretrained(nom_modele)
        self.pipelines[langue] = pipeline(
            "sentiment-analysis",
            model=modele,
            tokenizer=tokenizer,
            device=-1 if config.DEVICE == "cpu" else 0,
            truncation=True,
            max_length=512,
            top_k=None,           # renvoie les scores des trois classes
        )
        log.info("Modele %s pret en %.1fs", langue, time.time() - t0)

    def charger(self):
        """Charge les modeles en memoire. Appeler une fois au demarrage."""
        self._charger_un(config.SENTIMENT_MODEL_FR, "fr")
        if config.CHARGER_MODELE_EN:
            self._charger_un(config.SENTIMENT_MODEL_EN, "en")
        else:
            log.warning("Modele anglais desactive — les depeches en anglais "
                        "seront analysees avec le modele francais, ce qui "
                        "fausse les scores.")

    def _pipeline_pour(self, langue: str):
        if langue in self.pipelines:
            return self.pipelines[langue], langue
        # Repli sur le francais, seul modele toujours present
        return self.pipelines["fr"], "fr"

    # Conserve pour compatibilite
    @property
    def pipeline(self):
        return self.pipelines.get("fr")

    def analyser(self, news: NewsItem) -> Analyse:
        """Analyse une news et retourne son sentiment."""
        t0 = time.time()

        # Le titre porte l'essentiel du signal ; le resume affine le contexte.
        texte = news.titre
        if news.resume:
            texte = f"{news.titre}. {news.resume[:400]}"

        langue = detecter_langue(texte)
        pipe, langue_utilisee = self._pipeline_pour(langue)

        with self._lock:
            resultats = pipe(texte)[0]

        # Les libelles varient selon les modeles : positive/positif/LABEL_2...
        # On normalise pour rester independant du modele choisi.
        probas = {}
        for r in resultats:
            lab = r["label"].lower()
            if lab.startswith("pos") or lab == "label_2":
                probas["positive"] = r["score"]
            elif lab.startswith("neg") or lab == "label_0":
                probas["negative"] = r["score"]
            else:
                probas["neutral"] = r["score"]

        p_pos = probas.get("positive", 0.0)
        p_neg = probas.get("negative", 0.0)
        p_neu = probas.get("neutral", 0.0)

        # Score continu : positif moins negatif
        score = p_pos - p_neg
        # Confiance : probabilite de la classe dominante
        confiance = max(p_pos, p_neg, p_neu)

        niveau = self._vers_niveau(score)
        duree = (time.time() - t0) * 1000

        return Analyse(
            news=news,
            score=score,
            niveau=niveau,
            confiance=confiance,
            duree_ms=duree,
            langue=langue_utilisee,
        )

    @staticmethod
    def _vers_niveau(score: float) -> str:
        """Convertit un score continu en un des cinq niveaux."""
        s = config.SENTIMENT_THRESHOLDS
        if score >= s["tres_positif"]:
            return "tres_positif"
        if score >= s["positif"]:
            return "positif"
        if score <= s["tres_negatif"]:
            return "tres_negatif"
        if score <= s["negatif"]:
            return "negatif"
        return "neutre"


# ==========================================================================
# Workers d'analyse
# ==========================================================================

class PoolAnalyse:
    """
    Fait tourner plusieurs threads qui pompent la file de news
    et transmettent les analyses au moteur de decision.

    Cette architecture absorbe les pics de volume : si beaucoup de news
    arrivent d'un coup, elles s'empilent dans la file et sont traitees
    au rythme des workers, sans rien perdre.
    """

    def __init__(self, file: FileNews, moteur: MoteurSentiment,
                 on_analyse, on_event=None):
        self.file = file
        self.moteur = moteur
        self.on_analyse = on_analyse
        self.on_event = on_event or (lambda *a, **k: None)
        self.threads = []
        self._stop = False
        self.stats = {"analysees": 0, "ignorees_confiance": 0, "duree_totale_ms": 0.0}

    def _boucle(self, num: int):
        log.info("Worker sentiment #%d demarre", num)
        while not self._stop:
            try:
                news = self.file.tirer(timeout=1)
                if news is None:
                    continue

                analyse = self.moteur.analyser(news)
                self.stats["analysees"] += 1
                self.stats["duree_totale_ms"] += analyse.duree_ms

                self.on_event("sentiment", analyse.to_dict())

                # Un modele hesitant ne doit pas declencher d'ordre.
                # Le signal est tout de meme consigne : c'est en comparant
                # le rendement a terme des depeches retenues et des
                # depeches ecartees qu'on saura si ce seuil sert a quelque
                # chose (voir journal.py).
                if analyse.confiance < config.MIN_CONFIDENCE:
                    self.stats["ignorees_confiance"] += 1
                    journal.consigner(
                        analyse, "ignore",
                        f"confiance {analyse.confiance:.2f} < "
                        f"{config.MIN_CONFIDENCE:.2f}")
                    log.debug("Confiance trop faible (%.2f) sur %s",
                              analyse.confiance, news.ticker)
                    continue

                self.on_analyse(analyse)

            except Exception as e:
                log.exception("Erreur worker sentiment : %s", e)

    def demarrer(self):
        for i in range(config.SENTIMENT_WORKERS):
            t = threading.Thread(target=self._boucle, args=(i,), daemon=True)
            t.start()
            self.threads.append(t)

    def arreter(self):
        self._stop = True

    @property
    def duree_moyenne_ms(self) -> float:
        n = self.stats["analysees"]
        return self.stats["duree_totale_ms"] / n if n else 0.0
