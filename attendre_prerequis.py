"""
Attend que Redis et IB Gateway soient joignables, puis rend la main.

    python attendre_prerequis.py          attente par defaut
    python attendre_prerequis.py 30       attendre au plus 30 minutes

Code de sortie 0 si tout repond, 1 sinon — c'est ce que lancer_bot.bat
teste avant de demarrer le bot.

Pourquoi attendre plutot qu'echouer. Le 25/08, la tache planifiee s'est
declenchee a 08h30 pile ; IB Gateway n'etait pas encore lance. Le
lanceur a refuse de demarrer et la seance a ete perdue jusqu'a une
intervention manuelle a 08h52.

Or l'ordre de demarrage n'est pas maitrisable : au reveil du PC, Gateway
met un moment a s'authentifier, et l'utilisateur peut ouvrir sa session
apres 08h30. Abandonner a la premiere tentative transforme un decalage
de deux minutes en journee blanche.

On attend donc, en signalant l'attente — et l'echec, s'il survient, part
en notification plutot que de rester dans un fichier que personne ne lit.
"""

import socket
import sys
import time
from datetime import datetime

import config

ATTENTE_MAX_MIN = 90        # 08h30 -> 10h00 : au-dela, la seance est entamee
INTERVALLE = 20             # secondes entre deux essais


def _journal(message: str):
    ligne = f"{datetime.now():%H:%M:%S}  {message}"
    print(ligne)
    try:
        with open(config.LOG_DIR / "lancement.log", "a", encoding="utf-8") as f:
            f.write(ligne + "\n")
    except OSError:
        pass


def redis_pret() -> bool:
    try:
        import redis
        redis.Redis(host=config.REDIS_HOST, port=config.REDIS_PORT,
                    socket_connect_timeout=3).ping()
        return True
    except Exception:      # noqa: BLE001
        return False


def gateway_pret() -> bool:
    s = socket.socket()
    s.settimeout(3)
    try:
        return s.connect_ex((config.IBKR_HOST, config.IBKR_PORT)) == 0
    except OSError:
        return False
    finally:
        s.close()


def attendre(nom: str, teste, limite: float) -> bool:
    if teste():
        _journal(f"{nom} : pret")
        return True

    _journal(f"{nom} : pas encore la, attente jusqu'a "
             f"{datetime.fromtimestamp(limite):%H:%M}")
    dernier_signalement = time.time()

    while time.time() < limite:
        time.sleep(INTERVALLE)
        if teste():
            _journal(f"{nom} : pret")
            return True
        # Une trace toutes les 10 minutes : assez pour suivre, pas assez
        # pour noyer le journal.
        if time.time() - dernier_signalement >= 600:
            restant = (limite - time.time()) / 60
            _journal(f"{nom} : toujours absent ({restant:.0f} min restantes)")
            dernier_signalement = time.time()

    _journal(f"{nom} : ABANDON apres attente")
    return False


def main() -> int:
    minutes = ATTENTE_MAX_MIN
    if len(sys.argv) > 1:
        try:
            minutes = float(sys.argv[1])
        except ValueError:
            pass

    limite = time.time() + minutes * 60
    _journal(f"Controle des prerequis (attente max {minutes:.0f} min)")

    if not attendre("Redis", redis_pret, limite):
        _prevenir("Redis injoignable",
                  "Le bot n'a pas pu demarrer : Redis ne repond pas.\n"
                  "Demarre Memurai ou le conteneur Docker.")
        return 1

    if not attendre("IB Gateway", gateway_pret, limite):
        _prevenir("IB Gateway injoignable",
                  f"Le bot n'a pas pu demarrer : rien n'ecoute sur "
                  f"{config.IBKR_HOST}:{config.IBKR_PORT}.\n"
                  f"Lance Gateway et connecte-toi — la seance est perdue "
                  f"sans cela.")
        return 1

    _journal("Prerequis OK")
    return 0


def _prevenir(titre: str, corps: str):
    """
    Signale l'echec par notification.

    Le journal de lancement ne se lit qu'apres coup. Une seance perdue
    faute de Gateway doit se savoir dans la minute, pas a midi.
    """
    try:
        from notifications import Notificateur, PRIORITE_URGENTE
        n = Notificateur()
        if not n.actif:
            return
        n.demarrer()
        n.envoyer(f"[!] {titre}", corps, tags="warning",
                  priorite=PRIORITE_URGENTE)
        n.arreter(delai=10)
    except Exception:      # noqa: BLE001
        pass


if __name__ == "__main__":
    sys.exit(main())
