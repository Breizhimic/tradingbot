"""
Validation de la plomberie IBKR, sans passer d'ordre.

    python diag_broker.py

La correction la plus risquee de l'audit porte sur la boucle d'evenements
d'ib_insync : elle appartient desormais a un seul thread, les autres
deposent leurs appels dans une file. Or cette correction ne se verifie
qu'avec une connexion vivante, et attendre qu'un signal reel arrive peut
prendre des jours — le 24/08, une seule depeche exploitable en vingt
minutes de collecte.

Ce script exerce donc le chemin critique a la demande :

    thread secondaire  ->  file d'appels  ->  thread proprietaire
                       ->  IBKR  ->  cours reel  ->  retour a l'appelant

C'est exactement le trajet que suit ouvrir_position(). S'il aboutit, la
seule inconnue restante est placeOrder lui-meme.

AUCUN ORDRE N'EST ENVOYE. Le script ne fait que lire des cours.
"""

import logging
import sys
import threading
import time

import config
from broker import ConnecteurIBKR

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s | %(levelname)-7s | %(name)-8s | %(message)s",
                    datefmt="%H:%M:%S")
for nom in ("ib_insync",):
    logging.getLogger(nom).setLevel(logging.WARNING)

# Valeurs liquides, sur trois places differentes : si une place n'est pas
# souscrite, on le voit tout de suite.
ECHANTILLON = ["AIR", "BNP", "SAN", "ASML", "SAP", "ENEL"]


def main():
    print("\n" + "=" * 68)
    print("  VALIDATION DE LA PLOMBERIE IBKR — aucun ordre ne sera envoye")
    print("=" * 68)

    broker = ConnecteurIBKR()
    try:
        broker.connecter()
    except Exception as e:
        print(f"\n  Connexion impossible : {e}")
        print(f"  IB Gateway doit ecouter sur le port {config.IBKR_PORT},")
        print("  API activee et 'Read-Only API' decochee.\n")
        sys.exit(1)

    resultats = {}
    fini = threading.Event()

    def worker():
        """Rejoue exactement ce que fait un worker de sentiment."""
        for ticker in ECHANTILLON:
            t0 = time.time()
            try:
                prix = broker.prix(ticker)
            except Exception as e:
                prix = f"ERREUR {type(e).__name__}"
            resultats[ticker] = (prix, time.time() - t0)
        fini.set()

    t = threading.Thread(target=worker, name="faux-worker-sentiment")
    t.start()

    # Le thread principal pompe, comme le fait main.py
    debut = time.time()
    while not fini.is_set() and (time.time() - debut) < 120:
        broker.pomper(config.PAS_BOUCLE_IBKR)
    t.join(timeout=5)

    print("\n" + "-" * 68)
    print(f"  {'Valeur':<9}{'Cours':>12}{'Delai':>9}   Etat")
    print("-" * 68)
    ok = 0
    for ticker in ECHANTILLON:
        prix, duree = resultats.get(ticker, (None, 0.0))
        if isinstance(prix, float):
            ok += 1
            print(f"  {ticker:<9}{prix:>12.2f}{duree:>8.1f}s   cours obtenu")
        else:
            print(f"  {ticker:<9}{'--':>12}{duree:>8.1f}s   {prix or 'aucun cours'}")

    print("-" * 68)
    print(f"\n  {ok}/{len(ECHANTILLON)} cours obtenus depuis un thread secondaire.")

    if ok == len(ECHANTILLON):
        print("\n  La file d'appels fonctionne sous connexion reelle.")
        print("  Le chemin thread secondaire -> IBKR -> cours est valide :")
        print("  c'est celui qu'emprunte ouvrir_position(). Seul placeOrder")
        print("  reste a verifier, ce que fera le premier signal en seance.")
    elif ok:
        print("\n  Partiellement concluant. Les valeurs sans cours relevent")
        print("  probablement d'un abonnement de donnees manquant sur leur")
        print("  place — pas de la file d'appels, qui a bien fonctionne")
        print("  pour les autres.")
    else:
        print("\n  Aucun cours. Deux causes possibles, a distinguer :")
        print("    - la boucle d'evenements ne tourne pas (regression) ;")
        print("    - aucune donnee de marche n'est disponible du tout.")
        print(f"  TYPE_DONNEES_MARCHE vaut {config.TYPE_DONNEES_MARCHE} "
              f"({config.LIBELLE_DONNEES_MARCHE[config.TYPE_DONNEES_MARCHE]}).")
        print("  Verifie dans TWS qu'un cours s'affiche a la main sur AIR.")

    print("\n  Contrats introuvables :",
          ", ".join(sorted(broker._contrats_absents)) or "aucun")
    print()
    broker.deconnecter()


if __name__ == "__main__":
    main()
