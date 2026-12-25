# Modules — Guide fonctionnel

Chaque module est un **espace de travail** composé de panneaux réutilisables. Tous les panneaux peuvent être
ajoutés à n'importe quel espace (`+ PANEL` ou commande `NEW <PANNEAU>`).

| Module | Commande | Panneaux | Fonctionnalités |
|---|---|---|---|
| **A. Market Overview** | `MARKET` / `WEI` / F2 | WEI, IMAP, GP | 24 instruments indiciels (Amériques, EMEA, Asie, MSCI World via ETF proxy, VIX), taux US, FX, matières premières, crypto ; niveau, variation, 1S/1M/YTD/1A, sparkline 3 mois, heure et délai ; heatmaps monde / secteurs US / méga-caps US / CAC 40 sur 1J–1A |
| **Daily Briefing** | `HOME` / F1 | BRIEF, WEI, N, EVTS, ALRT | Synthèse automatique étiquetée **FAIT / CALC / INTERP**, plus fortes variations, mouvements inhabituels (z-score ≥ 2σ) |
| **B. Equities** | `EQUITY` / `<TICKER>` / F3 | DES, GP, N, FA, RV, EQS, FIL | Fiche complète (présentation, données boursières, ratios, actionnariat, consensus, signaux techniques), états financiers, pairs, screener multicritère (pays, secteur, capitalisation, P/E, EV/EBITDA, croissances, ROE, ROIC, dette, marges, dividende) avec filtres sauvegardés |
| **C. ETF & Funds** | `ETF` / F7 | ETF, COMP | Univers curaté (S&P 500, MSCI World, STOXX 600, EM, Nasdaq 100, obligataires), recherche de n'importe quel ETF, frais, encours, top 10, secteurs, allocation, performances calculées, comparaison |
| **D. Crypto Markets** | `CRYPTO` / F8 | CRYPTO, GP, N, COMP | Top 100, capitalisation, volumes, 1h→1a, distance à l'ATH, offre, dominance, Fear & Greed (estimation), comparaison avec Nasdaq / or |
| **E. Fixed Income** | `FI` / `GOVT` / F6 | GC (US/EA/UK), IRSB, GOVT | Courbes vs 1S/1M/3M/1A, pente 10A-2A, taux directeurs et monétaires, spreads, points morts d'inflation, taux réels, spreads de crédit, 10 ans souverains et écarts vs Bund |
| **F. Forex & Commodities** | `FX` / `CMDTY` / F9 | FXC, WEI, GLCO, GP | Matrice croisée (niveau / variation), paires majeures, 17 futures avec place, unité et contrat, prix spot EIA séparés |
| **G. Economic Data** | `ECON` / `ECO` / F5 | ECO, ECST, WEO | 7 zones (US, EA, FR, DE, UK, JP, CN), 69 séries catégorisées (croissance, prix, emploi, activité, commerce, finances publiques, monnaie, confiance) + 42 séries FMI, filtres de fréquence, graphiques multi-séries / multi-pays, vue tableau, détection des séries obsolètes |
| **H. Central Banks** | `CB` / F10 | CB, N, ECST | Fed, BCE, BdF, BoE, BoJ, PBoC : taux, historique des décisions, prochaines réunions (FOMC + SEP, BCE), bilans, communiqués et discours, liens officiels |
| **I. News & Research** | `NEWS` / `N` / F4 | N | Flux agrégé dédupliqué, recherche par mot-clé (RSS + Yahoo + GDELT), filtres classe d'actifs / pays / secteur / source, lecture avec extrait éditeur et lien d'origine |
| **J. Financial Statements** | `<TICKER> FA` | FA, FIL | Compte de résultat, bilan, flux de trésorerie (annuel / trimestriel), ratios et croissances, graphique, faits SEC XBRL sur 10 ans |
| **K. Valuation** | `VAL` / `<TICKER> DCF` | DCF, DES, RV | DCF FCFF (horizon, croissance & marge avec trajectoire, impôt, D&A, capex, BFR, WACC, Gordon ou multiple de sortie, convention mi-année), constructeur WACC (CAPM ; taux sans risque = taux d'État à 10 ans dans la devise des comptes : Trésor américain, courbe AAA de la zone euro ou Royaume-Uni, sinon 4,2 % avec un avertissement ; coût de la dette = taux sans risque + 1,5 point, une hypothèse à augmenter pour une entreprise très endettée ; taux réellement payé, charges d'intérêts / dette totale, affiché pour information s'il est entre 0,1 % et 20 %), sensibilité WACC × g, scénarios, multiples de pairs, DDM Gordon et deux étapes. Pas de DCF pour les banques et les assurances ; une marge ou un dividende manquant est signalé et peut être saisi |
| **L. Portfolio Manager** | `PORT` / F11 | PORT, W, GP | Portefeuilles multiples, saisie et import/export CSV, positions (coût moyen, P&L latent/réalisé, dividendes), allocations (classe, secteur, pays, devise), performance TWR vs indice, drawdown, volatilité, Sharpe, bêta, corrélations, concentration (HHI), contributions. Onglet Risk : perte possible sur 1 jour (VaR historique) à 95 % et 99 %, en montant et en %, avec les poids actuels et les rendements quotidiens des 2 dernières années convertis dans la devise du portefeuille ; perte moyenne des séances pires que la VaR ; nombre de séances. Ce n'est pas la perte maximale. Aucun chiffre sous 250 rendements communs, ou si plus de 5 % du portefeuille n'a pas de prix, de taux de change ou un historique assez long ; hors liquidités et dividendes |
| **M. Economic Calendar** | `CAL` / F12 | EVTS, CB | Vues jour / semaine / mois, fuseau horaire local, publications macro (réel / précédent ; Yahoo ne fournit pas de consensus économique aujourd'hui, la case reste vide), résultats d'entreprises (BMO/AMC, bénéfice par action attendu et publié, surprise en %), réunions des banques centrales, dates de vos titres (résultats, détachement) |
| **Comparaison** | `COMP a b c` | COMP | Performance base 100, volatilité, perte maximale, Sharpe et corrélations de 8 actifs au plus. Vue « Rolling » : volatilité annualisée glissante de chaque actif et corrélation glissante avec le premier de la liste, sur 30 ou 90 séances ; seules les dates communes à tous les actifs comptent (date de chaque bourse) et rien n'est tracé tant que la fenêtre n'est pas complète. Base annuelle : 252 jours, ou 365 si tous les actifs sont des cryptos |
| **Historique quotidien** | `HIST` | HIST, BRIEF | Une photo par jour de ce que le terminal affichait : prix avec l'heure de chaque cotation, briefing, chiffres macro (US, zone euro, France), 3 événements et 3 titres choisis. Choix de la date, prix de la photo, prix actuel et écart depuis (points de base pour les taux), jours manqués visibles. Ni portefeuille, ni watchlist ; pas de taux de réussite des signaux |
| **Alertes** | `ALRT` / `<TICKER> ALRT` | ALRT, SRC | Prix, variation, crypto, publication macro, résultats, mot-clé d'actualité ; ponctuelles ou réarmables ; notification dans la barre supérieure |
| **Qualité des données** | `SRC` | SRC | Santé de chaque source, quotas, conditions d'utilisation, dernière erreur, vidage du cache |

## Fonctions sur un titre

`<TICKER> DES` description · `GP` graphique · `FA` états financiers · `DCF` valorisation · `N` actualités ·
`ANR` consensus · `HDS` actionnaires · `RV` pairs · `FIL` dépôts SEC · `ALRT` créer une alerte.

## Lecture des badges de provenance

● vert : à jour · ● jaune : différé · ● bleu : historique / fin de journée · ● orange : obsolète (`STALE`) ·
● rouge : source en erreur. Le survol affiche source, URL, date de la donnée, date de collecte, unité, fréquence,
devise et réserves.
