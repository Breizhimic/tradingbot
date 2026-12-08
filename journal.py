"""
Journal des signaux candidats.

Le bot ne peut pas etre backteste : les archives des flux RSS n'existent
pas, on ne peut pas rejouer ce que Google Actualites renvoyait un mardi a
10h14. Mais on n'a pas besoin de trader pour mesurer un edge — il suffit
d'enregistrer chaque signal candidat, puis de regarder ce que la valeur a
fait ensuite.

D'ou ce journal. Il consigne TOUS les signaux, y compris ceux qui n'ont
donne lieu a aucun ordre :

  - les depeches dont la confiance est trop faible,
  - celles jugees neutres,
  - celles refusees par un garde-fou (plafond, secteur, horaire...),
  - et celles qui ont effectivement declenche un ordre.

Sans les refuses, on ne mesurerait que les signaux retenus : impossible
de savoir si un filtre ecarte du bruit ou de l'information. C'est
precisement la comparaison qui permettra de trancher sur les seuils.

Le journal n'a aucun effet sur le comportement du bot. Il ecrit, c'est
tout — une panne d'ecriture ne doit jamais empecher un ordre de passer.
"""

import csv
import logging
import threading
from datetime import datetime

import config

log = logging.getLogger("journal")


COLONNES = [
    "horodatage",       # ISO, heure locale
    "epoch",            # pour le calcul du rendement a terme
    "ticker",
    "sens",             # LONG / SHORT / -
    "niveau",           # tres_positif ... tres_negatif
    "score",            # -1.0 a +1.0
    "confiance",        # 0.0 a 1.0
    "langue",           # modele reellement utilise
    "descriptif",       # 1 si la depeche decrit un mouvement deja survenu
    "issue",            # ordre / refus / ignore
    "motif",            # raison detaillee
    "montant",          # EUR engages, 0 si aucun ordre
    "source",
    "titre",
    "url",
]


class JournalSignaux:
    """
    Ecrit une ligne par signal candidat dans logs/signaux.csv.

    Volontairement minimal : un verrou, un fichier ouvert en ajout, et
    aucune exception qui remonte. Le journal est un observateur, il ne
    doit jamais influer sur ce qu'il observe.
    """

    def __init__(self, chemin=None):
        self.chemin = chemin or config.SIGNAUX_CSV
        self._lock = threading.Lock()
        self.compte = 0
        self._preparer()

    def _preparer(self):
        try:
            if self.chemin.exists():
                with open(self.chemin, newline="", encoding="utf-8") as f:
                    premiere = next(csv.reader(f), None)
                if premiere == COLONNES:
                    return
                if premiere is not None:
                    ancien = self.chemin.with_name("signaux_ancien_format.csv")
                    self.chemin.replace(ancien)
                    log.warning("Format du journal des signaux modifie — "
                                "ancien fichier conserve sous %s", ancien.name)
            with open(self.chemin, "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(COLONNES)
        except Exception as e:          # noqa: BLE001
            log.warning("Journal des signaux indisponible : %s", e)

    def consigner(self, analyse, issue: str, motif: str = "",
                  sens: str = "-", montant: float = 0.0):
        """
        Enregistre un signal.

        issue vaut "ordre", "refus" ou "ignore". Le motif precise laquelle
        des regles a decide — c'est lui qui rendra l'analyse exploitable.
        """
        if not config.JOURNAL_SIGNAUX:
            return
        try:
            n = analyse.news
            ligne = [
                datetime.now().isoformat(timespec="seconds"),
                round(n.timestamp, 3),
                n.ticker,
                sens,
                analyse.niveau,
                round(analyse.score, 4),
                round(analyse.confiance, 4),
                analyse.langue,
                1 if n.descriptif else 0,
                issue,
                motif,
                round(montant, 2),
                n.source,
                n.titre,
                n.url,
            ]
            with self._lock:
                with open(self.chemin, "a", newline="", encoding="utf-8") as f:
                    csv.writer(f).writerow(ligne)
                self.compte += 1
        except Exception as e:          # noqa: BLE001
            log.debug("Ecriture du journal des signaux impossible : %s", e)


# Instance partagee : le pool de sentiment et le moteur de decision
# ecrivent tous deux dedans, a des etapes differentes de la chaine.
journal = JournalSignaux()
