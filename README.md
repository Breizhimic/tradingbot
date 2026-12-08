# TradingBot

Bot de trading sur les 120 valeurs du SBF 120 piloté par l'actualité. Il lit
les dépêches en continu, en mesure le sentiment avec un modèle de langue et
passe des ordres chez Interactive Brokers quand un signal est confirmé par
plusieurs sources. Il fonctionne par défaut sur un compte de simulation.

![Tableau de bord : rejeu de la séance du 26 août 2026, compte de simulation](docs/apercu.png)

## Fonctionnement

```
dépêche RSS (relue toutes les 60 s)
   │  rattachement à une valeur du SBF 120 (alias, accents, sigles)
   │  dépêche trop ancienne, macro ou déjà vue ─► ignorée
   ▼
file Redis ─► modèle de sentiment (FR ou EN selon la langue) ─► 5 niveaux
   │  confiance < 65 % ou sentiment neutre ─► ignorée
   ▼
confirmation : 2e dépêche concordante dans les 2 heures
   │  (ou dépêche unique très nette : position réduite)
   │  marché ouvert, moins de 20 positions (4 par secteur), capital suffisant
   ▼
ordre au marché chez IBKR (achat ou vente à découvert)
   │  surveillance toutes les 5 s : +3 % on encaisse, -3 % on coupe,
   │  sentiment inversé on sort
   ▼
clôture de toutes les positions à 17 h 25
```

## Fonctionnalités

- Tableau de bord web en direct : capital, P&L, flux d'actualités notées,
  décisions et refus avec leur raison, positions, historique.
- Deux modèles de sentiment, choisis selon la langue de la dépêche.
- Reprise des positions après un redémarrage.
- Garde-fous de risque et prise en compte des frais de courtage.
- Notifications sur téléphone.

## Sécurité

- `PAPER_TRADING = True` par défaut : argent fictif.
- Les clés sont lues dans les variables d'environnement, jamais dans le code
  (modèle fourni : `.env.example`).

## Stack

Python, ib_insync (Interactive Brokers), Transformers (FinBERT), PyTorch,
Redis, FastAPI, Jinja2, pandas.

## Installation

Python 3.11, Redis (Memurai sous Windows), IB Gateway connecté à un compte paper.

```powershell
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python check_setup.py
python main.py
```

Le tableau de bord est ensuite sur http://localhost:8080.

## Documentation

- [docs/GUIDE.md](docs/GUIDE.md) : installation pas à pas, réglages, risques, maintenance
- [PROJET.md](PROJET.md) : décisions et raisonnements

## Avertissement

Projet d'apprentissage. Rien ici n'est un conseil en investissement.
