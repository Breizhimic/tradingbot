"""
Rentabilite d'un trade apres frais de courtage.

    python diag_frais.py

Repond a la question qui conditionne tout le reste : avec cette
enveloppe et cette taille de position, un trade gagnant rapporte-t-il
plus que ce qu'il coute ?

Sur de petites positions, la reponse est souvent non — et rien dans les
logs ne le signale : le bot atteint son take profit, affiche un gain,
et le compte perd de l'argent.
"""

import config


def titre(t):
    print(f"\n{t}")
    print("-" * 76)


def tableau_positions():
    titre("1. Rentabilite selon la taille de position")
    print(f"  Objectif de gain : +{config.TAKE_PROFIT_PCT:.0%}"
          f"    Frais : {config.COMMISSION_MIN:.2f} EUR mini "
          f"+ {config.COMMISSION_PCT:.2%}\n")
    print(f"  {'Position':>10}{'Gain brut':>12}{'Frais A/R':>12}"
          f"{'Net':>11}{'Frais/gain':>12}")
    print("  " + "-" * 60)

    for p in [10, 25, 50, 83, 100, 125, 200, 250, 500, 1000]:
        brut = p * config.TAKE_PROFIT_PCT
        frais = config.frais_aller_retour(p)
        net = brut - frais
        part = frais / brut if brut else 0
        marque = "  <-- seuil" if abs(p - config.MIN_ORDER_VALUE) < 5 else ""
        print(f"  {p:>9.0f}€{brut:>11.2f}€{frais:>11.2f}€{net:>10.2f}€"
              f"{part:>11.0%}{marque}")

    print(f"\n  Point mort : {config.POINT_MORT:.0f} EUR")
    print(f"  Seuil applique par le bot : {config.MIN_ORDER_VALUE:.0f} EUR"
          f"  (marge x{config.MARGE_RENTABILITE})")


def tableau_enveloppes():
    titre("2. Combinaisons enveloppe / nombre de positions")
    print("  Combien de positions simultanees restent viables selon")
    print("  le capital engage.\n")
    print(f"  {'Enveloppe':>11}{'Positions':>11}{'Taille':>10}"
          f"{'Net/trade':>12}   Verdict")
    print("  " + "-" * 62)

    for env in [500, 1000, 2000, 5000, 10000]:
        for n in [2, 5, 10, 15]:
            taille = env / n
            brut = taille * config.TAKE_PROFIT_PCT
            net = brut - config.frais_aller_retour(taille)
            if net < 0:
                verdict = "perte"
            elif net < brut * 0.5:
                verdict = "marginal"
            else:
                verdict = "viable"
            marque = ""
            if env == (config.CAPITAL_PLAFOND or config.CAPITAL_INITIAL) \
                    and n == config.MAX_POSITIONS:
                marque = "  <-- ta config"
            print(f"  {env:>10.0f}€{n:>11}{taille:>9.0f}€{net:>11.2f}€"
                  f"   {verdict}{marque}")
        print()


def tableau_objectifs():
    titre("3. Influence de l'objectif de gain")
    enveloppe = config.CAPITAL_PLAFOND or config.CAPITAL_INITIAL
    taille = enveloppe * config.POSITION_SIZE_PCT
    print(f"  Position actuelle : {taille:.2f} EUR "
          f"({config.POSITION_SIZE_PCT:.0%} de {enveloppe:.0f} EUR)\n")
    print(f"  {'Take profit':>13}{'Gain brut':>12}{'Net':>11}   Verdict")
    print("  " + "-" * 50)
    for obj in [0.03, 0.05, 0.08, 0.10, 0.15, 0.20]:
        brut = taille * obj
        net = brut - config.frais_aller_retour(taille)
        verdict = "perte" if net < 0 else (
            "marginal" if net < brut * 0.5 else "viable")
        print(f"  {obj:>12.0%}{brut:>11.2f}€{net:>10.2f}€   {verdict}")
    print("\n  Un objectif plus eleve rend les petites positions viables,")
    print("  mais il est atteint moins souvent : moins de trades gagnants.")


def recommandation():
    titre("RECOMMANDATION")
    enveloppe = config.CAPITAL_PLAFOND or config.CAPITAL_INITIAL
    taille = enveloppe * config.POSITION_SIZE_PCT

    if taille >= config.MIN_ORDER_VALUE:
        brut = taille * config.TAKE_PROFIT_PCT
        net = brut - config.frais_aller_retour(taille)
        print(f"  Ta configuration est viable :")
        print(f"    position {taille:.0f} EUR, "
              f"gain net {net:+.2f} EUR par trade gagnant")
        return

    print(f"  Ta configuration actuelle passerait des ordres perdants :")
    print(f"    position {taille:.2f} EUR -> "
          f"{taille * config.TAKE_PROFIT_PCT - config.frais_aller_retour(taille):+.2f} EUR "
          f"par trade GAGNANT\n")

    n_viable = int(enveloppe / config.MIN_ORDER_VALUE)
    print(f"  Avec {enveloppe:.0f} EUR, deux voies :\n")

    if n_viable >= 2:
        pct = 1 / n_viable
        print(f"  A. Concentrer — {n_viable} positions de "
              f"{enveloppe/n_viable:.0f} EUR")
        print(f"     config.py :  POSITION_SIZE_PCT = {pct:.2f}")
        print(f"                  MAX_POSITIONS = {n_viable}")
        print(f"     Rentable, mais tres concentre : une seule valeur")
        print(f"     represente {pct:.0%} du capital.\n")
    else:
        print(f"  A. Concentrer n'est pas possible : meme en une seule")
        print(f"     position, {enveloppe:.0f} EUR reste sous le seuil de")
        print(f"     {config.MIN_ORDER_VALUE:.0f} EUR.\n")

    requis = config.MIN_ORDER_VALUE * config.MAX_POSITIONS
    print(f"  B. Augmenter le capital — {requis:.0f} EUR permettraient")
    print(f"     {config.MAX_POSITIONS} positions de "
          f"{config.MIN_ORDER_VALUE:.0f} EUR, comme prevu initialement.\n")

    print(f"  En attendant, le paper trading reste pleinement utile :")
    print(f"  les frais y sont fictifs, et c'est la qualite des signaux")
    print(f"  que tu cherches a evaluer, pas la rentabilite nette.")
    print(f"\n  Pense aussi a verifier ton plan tarifaire IBKR :")
    print(f"  le plan Fixed (3 EUR mini) est actif par defaut, le plan")
    print(f"  Tiered (1,25 EUR mini) divise les frais par 2,4.")


if __name__ == "__main__":
    print("\n" + "=" * 76)
    print("  RENTABILITE APRES FRAIS")
    print("=" * 76)
    tableau_positions()
    tableau_enveloppes()
    tableau_objectifs()
    recommandation()
    print("\n" + "=" * 76 + "\n")
