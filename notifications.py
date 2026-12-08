"""
Notifications push via ntfy.

Le bot tourne sans surveillance, souvent sur une machine sans ecran. Sans
notification, on decouvre une prise de position ou un coupe-circuit en
consultant le dashboard — c'est-a-dire trop tard.

ntfy a ete retenu pour une raison simple : aucun compte, aucune cle. On
choisit un nom de sujet difficile a deviner, on s'y abonne depuis
l'application mobile, et une requete HTTP POST suffit a publier. Rien a
installer de plus : requests est deja une dependance.

    NTFY_TOPIC=bot-trading-7f3a9c21   dans le fichier .env

Le nom du sujet EST le secret : quiconque le connait peut lire tes
notifications et t'en envoyer. Prends-le long et aleatoire.

Deux garanties tenues par ce module :

  1. L'envoi n'est jamais bloquant. Les notifications partent depuis un
     thread dedie : une panne reseau ou un serveur lent ne doit jamais
     retarder un ordre. Le broker appelle on_event depuis le thread qui
     possede la connexion IBKR — y faire un POST HTTP synchrone
     immobiliserait toute la boucle d'evenements.

  2. Aucune exception ne remonte. Une notification perdue est un
     desagrement ; un bot arrete par une erreur de notification est un
     probleme.
"""

import logging
import queue
import threading
import time
from datetime import date

import requests

import config

log = logging.getLogger("notifs")


# Priorites ntfy : 1 = min, 3 = defaut, 4 = haute, 5 = urgente.
# Reservees a ce qui merite de faire vibrer un telephone.
PRIORITE_BASSE = 2
PRIORITE_NORMALE = 3
PRIORITE_HAUTE = 4
PRIORITE_URGENTE = 5


class Notificateur:
    """
    File d'envoi vers ntfy, servie par un thread unique.

    Les appelants deposent et repartent immediatement.
    """

    def __init__(self):
        self.actif = bool(config.NOTIFICATIONS and config.NTFY_TOPIC)
        self.file: queue.Queue = queue.Queue(maxsize=200)
        self._stop = False
        self._thread = None
        self._derniers: dict[str, float] = {}   # anti-repetition
        self._publication_en_cours = False
        self.envoyees = 0
        self.echecs = 0

        if not config.NOTIFICATIONS:
            log.info("Notifications desactivees (NOTIFICATIONS = False)")
        elif not config.NTFY_TOPIC:
            log.warning("Notifications inactives : NTFY_TOPIC absent du .env. "
                        "Choisis un nom de sujet long et aleatoire, abonne-toi "
                        "dessus depuis l'application ntfy.")

    # ---------------- Cycle de vie ----------------

    def demarrer(self):
        if not self.actif or self._thread:
            return
        self._thread = threading.Thread(target=self._boucle, daemon=True,
                                        name="notifications")
        self._thread.start()

    def arreter(self, delai: float = 15.0):
        """
        Laisse partir les notifications en attente, puis arrete le thread.

        L'attente porte sur la fin de PUBLICATION, pas sur le vidage de la
        file : celle-ci se vide des que le thread retire un message, donc
        bien avant que la requete HTTP aboutisse. La version precedente
        rendait la main pendant l'envoi, et le processus se terminait en
        emportant le thread — les notifications les plus importantes,
        "bot arrete" et l'echec des prerequis, etaient perdues sans trace.
        """
        if not self.actif:
            return
        fin = time.time() + delai
        while (not self.file.empty() or self._publication_en_cours) \
                and time.time() < fin:
            time.sleep(0.1)
        if self.file.qsize() or self._publication_en_cours:
            log.debug("Arret des notifications avec %d message(s) non partis",
                      self.file.qsize())
        self._stop = True

    def _boucle(self):
        while not self._stop:
            try:
                message = self.file.get(timeout=0.5)
            except queue.Empty:
                continue
            self._publication_en_cours = True
            try:
                self._publier(message)
            finally:
                self._publication_en_cours = False

    def _publier(self, m: dict):
        try:
            entetes = {
                "Title": m["titre"].encode("utf-8"),
                "Priority": str(m["priorite"]),
                "Tags": m["tags"],
            }
            r = requests.post(f"{config.NTFY_SERVEUR}/{config.NTFY_TOPIC}",
                              data=m["corps"].encode("utf-8"),
                              headers=entetes, timeout=10)
            if r.status_code == 200:
                self.envoyees += 1
            else:
                self.echecs += 1
                log.debug("ntfy : code %d", r.status_code)
        except Exception as e:          # noqa: BLE001
            self.echecs += 1
            log.debug("ntfy injoignable : %s", e)

    # ---------------- Emission ----------------

    def envoyer(self, titre: str, corps: str, tags: str = "chart_with_upwards_trend",
                priorite: int = PRIORITE_NORMALE, cle: str = None,
                pas_avant: float = 0.0):
        """
        Depose une notification.

        `cle` + `pas_avant` evitent la repetition : un coupe-circuit
        atteint est reevalue a chaque signal, et sans garde il enverrait
        une notification toutes les quelques secondes.
        """
        if not self.actif:
            return
        if cle and pas_avant:
            dernier = self._derniers.get(cle, 0.0)
            if time.time() - dernier < pas_avant:
                return
            self._derniers[cle] = time.time()
        try:
            self.file.put_nowait({"titre": titre, "corps": corps,
                                  "tags": tags, "priorite": priorite})
        except queue.Full:
            log.debug("File de notifications pleine — message abandonne")

    # ---------------- Evenements du bot ----------------

    def demarrage(self, enveloppe: float, univers: int, mode: str):
        self.envoyer(
            "Bot demarre",
            f"{mode}\n"
            f"Enveloppe {enveloppe:,.0f} EUR sur {config.MAX_POSITIONS} lignes\n"
            f"Ligne pleine {enveloppe * config.POSITION_SIZE_PCT:,.0f} EUR, "
            f"signal unique {enveloppe * config.POSITION_SIZE_PCT * config.SIGNAL_UNIQUE_TAILLE:,.0f} EUR\n"
            f"{univers} valeurs, {len(config.FLUX_RSS)} sources",
            tags="green_circle", priorite=PRIORITE_BASSE)

    def arret(self, synthese: dict, positions_restantes: int = 0):
        corps = (f"P&L realise net : {synthese['pnl_realise']:+.2f} EUR\n"
                 f"Frais payes     : {synthese['frais_payes']:.2f} EUR\n"
                 f"Trades clotures : {synthese['trades_clotures']}")
        if synthese["trades_clotures"]:
            corps += f"\nTaux de reussite : {synthese['taux_reussite']:.0f}% net"
        if positions_restantes:
            corps += (f"\n\nATTENTION : {positions_restantes} position(s) "
                      f"laissee(s) ouverte(s), sans surveillance.")
        self.envoyer("Bot arrete", corps,
                     tags="red_circle",
                     priorite=PRIORITE_HAUTE if positions_restantes else PRIORITE_BASSE)

    def position_ouverte(self, d: dict):
        self.envoyer(
            f"Achat {d['ticker']}" if d["sens"] == "LONG" else f"Vente {d['ticker']}",
            f"{d.get('nom', d['ticker'])}\n"
            f"{d['quantite']} x {d['prix_entree']:.2f} = {d['montant']:,.2f} EUR\n"
            f"{d.get('motif', '')}",
            tags="inbox_tray", priorite=PRIORITE_NORMALE)

    def position_fermee(self, d: dict):
        pnl = d.get("pnl_eur", 0.0)
        gagnant = pnl > 0
        self.envoyer(
            f"{'+' if gagnant else ''}{pnl:.2f} EUR — {d['ticker']}",
            f"{d.get('nom', d['ticker'])}\n"
            f"{d['prix_entree']:.2f} -> {d.get('prix_sortie', 0):.2f} "
            f"({d.get('pnl_pct', 0):+.2f}%)\n"
            f"brut {d.get('pnl_brut', pnl):+.2f} EUR, frais {d.get('frais', 0):.2f} EUR\n"
            f"Sortie : {d.get('motif_sortie', '')}",
            tags="chart_with_upwards_trend" if gagnant else "chart_with_downwards_trend",
            priorite=PRIORITE_NORMALE)

    def bilan_seance(self, synthese: dict, pnl_jour: float, trades_jour: int,
                     frais_jour: float):
        if trades_jour == 0:
            corps = "Aucune position prise aujourd'hui."
        else:
            corps = (f"{trades_jour} trade(s) cloture(s)\n"
                     f"P&L du jour net : {pnl_jour:+.2f} EUR\n"
                     f"dont frais      : {frais_jour:.2f} EUR\n"
                     f"Cumul realise   : {synthese['pnl_realise']:+.2f} EUR")
        self.envoyer("Fin de seance", corps, tags="bell",
                     priorite=PRIORITE_BASSE,
                     cle="bilan", pas_avant=3600)

    # ---------------- Incidents ----------------

    def incident(self, titre: str, corps: str, cle: str,
                 pas_avant: float = 3600, urgent: bool = False):
        self.envoyer(f"[!] {titre}", corps, tags="warning",
                     priorite=PRIORITE_URGENTE if urgent else PRIORITE_HAUTE,
                     cle=cle, pas_avant=pas_avant)


# Instance partagee
notifs = Notificateur()


# ==========================================================================
# Pont avec le bus d'evenements
#
# Le bot emet deja des evenements vers le dashboard. Plutot que de
# parsemer le code d'appels aux notifications, on branche un observateur
# sur ce flux : un seul point d'integration, et aucun risque d'oublier un
# chemin de sortie.
# ==========================================================================

_bilan_du_jour = {"date": None}


def observer(type_evenement: str, donnees: dict):
    """A brancher sur le bus d'evenements (voir main.py)."""
    if not notifs.actif:
        return
    try:
        if type_evenement == "position_ouverte":
            notifs.position_ouverte(donnees)

        elif type_evenement == "position_fermee":
            notifs.position_fermee(donnees)

        elif type_evenement == "ordre_echec":
            notifs.incident(
                f"Ordre {donnees.get('ticker')} non execute",
                f"Statut IBKR : {donnees.get('statut')}",
                cle=f"echec:{donnees.get('ticker')}", pas_avant=900)

        elif type_evenement == "refus":
            raison = donnees.get("raison", "")
            # Le coupe-circuit est reevalue a chaque signal : sans garde,
            # il notifierait en boucle. Une fois par seance suffit.
            if raison.startswith("coupe-circuit"):
                notifs.incident("Coupe-circuit journalier atteint",
                                f"{raison}\nPlus aucune ouverture aujourd'hui. "
                                f"Les positions en cours restent surveillees.",
                                cle="coupe-circuit", pas_avant=86400, urgent=True)

        elif type_evenement == "broker_deconnecte":
            notifs.incident("Connexion IBKR perdue",
                            "Le bot ne peut plus ni coter ni passer d'ordre. "
                            "Les positions ouvertes ne sont plus surveillees.",
                            cle="deconnexion", pas_avant=600, urgent=True)

        elif type_evenement == "source_bloquee":
            notifs.incident(f"Source muette : {donnees.get('source')}",
                            f"{donnees.get('raison')}\n"
                            f"{donnees.get('echecs')} echecs consecutifs.",
                            cle=f"source:{donnees.get('source')}", pas_avant=21600)
    except Exception as e:          # noqa: BLE001
        log.debug("Notification ignoree (%s) : %s", type_evenement, e)


def bilan_si_fin_de_seance(broker):
    """
    Envoie le recapitulatif du jour, une seule fois par seance.

    Appele depuis la boucle de surveillance, apres la cloture generale.
    """
    if not notifs.actif:
        return
    aujourdhui = date.today().isoformat()
    if _bilan_du_jour["date"] == aujourdhui:
        return
    _bilan_du_jour["date"] = aujourdhui

    du_jour = [h for h in broker.historique if h.get("jour") == aujourdhui]
    notifs.bilan_seance(
        broker.synthese(),
        pnl_jour=sum(h["pnl_eur"] for h in du_jour),
        trades_jour=len(du_jour),
        frais_jour=sum(h.get("frais", 0.0) for h in du_jour),
    )


# ==========================================================================
# Auto-test
#
#     python notifications.py
#
# Envoie une notification de controle et verifie qu'elle est bien arrivee
# sur le serveur. A lancer apres avoir renseigne NTFY_TOPIC et s'etre
# abonne depuis l'application.
# ==========================================================================

if __name__ == "__main__":
    import json
    import sys

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    print()
    if not config.NTFY_TOPIC:
        import secrets
        print("  NTFY_TOPIC n'est pas defini.\n")
        print("  1. Ajoute cette ligne au fichier .env :\n")
        print(f"       NTFY_TOPIC=bot-trading-{secrets.token_hex(8)}\n")
        print("  2. Installe l'application ntfy (Android / iOS).")
        print("  3. Abonne-toi a ce meme nom de sujet.")
        print("  4. Relance : python notifications.py\n")
        print("  Le nom du sujet EST le secret : qui le connait lit tes")
        print("  notifications et peut t'en envoyer. Ne le partage pas.\n")
        sys.exit(1)

    masque = config.NTFY_TOPIC[:12] + "..." if len(config.NTFY_TOPIC) > 12 \
        else config.NTFY_TOPIC
    print(f"  Serveur : {config.NTFY_SERVEUR}")
    print(f"  Sujet   : {masque}")

    n = Notificateur()
    n.demarrer()
    n.envoyer("Test du robot de trading",
              "Si tu lis ceci sur ton telephone, les notifications sont "
              "operationnelles.\nTu recevras : demarrage, chaque ordre avec "
              "son P&L, le bilan de seance, et les incidents.",
              tags="white_check_mark", priorite=PRIORITE_NORMALE)
    n.arreter(delai=15)
    time.sleep(1)

    if n.echecs:
        print(f"\n  ECHEC : le serveur n'a pas accepte la notification.")
        print("  Verifie ta connexion et la valeur de NTFY_SERVEUR.\n")
        sys.exit(1)

    # Relecture cote serveur : confirme que le message est bien publie,
    # et pas seulement parti.
    try:
        r = requests.get(f"{config.NTFY_SERVEUR}/{config.NTFY_TOPIC}"
                         f"/json?poll=1&since=10s", timeout=15)
        recus = [json.loads(l) for l in r.text.strip().split("\n") if l]
        recus = [m for m in recus if m.get("event") == "message"]
        print(f"\n  Envoyee et confirmee cote serveur "
              f"({len(recus)} message(s) dans les 10 dernieres secondes).")
    except Exception:
        print("\n  Envoyee (relecture impossible, sans consequence).")

    print("  Regarde ton telephone. Si rien n'arrive alors que le serveur")
    print("  a bien recu, c'est l'abonnement dans l'application qui manque.\n")
