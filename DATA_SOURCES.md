# DATA_SOURCES — Sources de données

Cartographie des sources gratuites évaluées pour TERMINAL FINANCIER, avec ce qui est **réellement
intégré**, ce qui a été **testé en direct**, et les **limites** de chaque offre.

Date de l'audit : **27 novembre 2026**. Les endpoints marqués « ✅ testé » ont été appelés avec succès depuis
l'environnement de développement (tests `pytest -m live` et vérification visuelle de chaque panneau).

> Règles appliquées partout
> 1. Chaque réponse de l'API porte un bloc `provenance` : source, URL, date de collecte, date de la donnée,
>    caractère temps réel / différé / fin de journée / historique, unité, devise, fréquence, statut.
> 2. Une source indisponible renvoie une **erreur explicite** (HTTP 503 + message) — jamais de valeur de
>    remplacement. Si une copie antérieure existe en cache, elle est servie avec le statut `stale`.
> 3. Deux séries de définitions différentes ne sont jamais fusionnées silencieusement (ex. PIB US annualisé vs
>    PIB zone euro non annualisé ; futures vs spot ; P/E de filtrage vs P/E de cotation).
> 4. Aucune donnée de démonstration n'est livrée : l'application n'affiche que des données sourcées.

---

## 1. Sources intégrées

| Source | Clé ? | Quotas réels | Couverture | Fraîcheur | Utilisée par | Statut |
|---|---|---|---|---|---|---|
| **Yahoo Finance** (endpoints publics non officiels) | Non (cookie + *crumb* gérés automatiquement) | Non documenté ; limitation par IP (HTTP 429). Le client limite à 6 requêtes simultanées et met en cache | Actions, indices, ETF, FX, futures, crypto mondiaux ; fondamentaux ; screener ; calendriers résultats (attendu, publié, surprise) & macro (**sans consensus** : Yahoo n'en fournit pas aujourd'hui) | Intraday **différé** selon la place (champ `exchangeDataDelayedBy` relayé ; 0–20 min) ; historique quotidien illimité | Marchés, Actions, ETF, FX, Matières premières, Portefeuille, Calendrier, Alertes, Recherche | ✅ testé le 22/12/2026 depuis une connexion personnelle : cotations, profils, données d'ETF, screener et calendriers OK ; chiffre d'affaires et BPA des états financiers renvoyés vides. Refus possibles (HTTP 429), constatés dans un autre environnement de test : les cotations viennent alors de l'historique et le reste est indisponible |
| **FRED** (St. Louis Fed) | **Non** (téléchargement CSV `fredgraph.csv`) ; clé gratuite optionnelle pour les métadonnées | Pas de quota publié pour le CSV ; ~2 requêtes simultanées respectées (au-delà : timeouts) | 800 000+ séries : taux, inflation, emploi, monnaie, spreads de crédit ICE BofA, miroirs OCDE | Selon la série (J à A), décalage de publication 1 jour à plusieurs mois | Macro US/UK/JP/CN, Taux clés, Banques centrales, Spot énergie (EIA) | ✅ testé |
| **BCE — ECB Data Portal** (SDMX) | Non | Non publié | Courbes de taux AAA (Svensson), taux directeurs, M3, bilan de l'Eurosystème | Quotidien / mensuel | Courbe EA, Macro zone euro | ✅ testé |
| **Eurostat** (API de diffusion JSON-stat) | Non | Non publié | PIB, IPCH (nouveau jeu `prc_hicp_minr` COICOP 2018), chômage, production, commerce de détail, dette & déficit, confiance | Mensuel / trimestriel / annuel | Macro EA, FR, DE | ✅ testé |
| **FMI — DataMapper (WEO)** | Non | Non publié | ~190 pays, annuel, **avec projections** du FMI | Semestriel | Comparaison internationale | ✅ testé |
| **US Treasury** — Daily Par Yield Curve (archives annuelles depuis nov. 2026) | Non | — | Courbe des Treasuries 1M–30Y ; relais automatique : mêmes taux CMT via FRED (H.15) | Fin de journée | Courbe US | ✅ testé |
| **Bank of England** — IADB | Non | Réponses HTML ponctuelles sous charge (re-essai automatique) | Bank Rate, courbe gilts (points 5/10/20 ans), SONIA | Quotidien | Courbe UK, BoE | ✅ testé |
| **SEC EDGAR** (submissions + XBRL companyfacts) | Non, mais **User-Agent descriptif obligatoire** (`TF_SEC_USER_AGENT`) | ≤ 10 req/s (le client se limite à ~6/s) | Émetteurs cotés aux États-Unis : dépôts, faits comptables « tels que publiés » | Au fil des dépôts | Actions (FA › SEC XBRL, FIL) | ✅ testé |
| **CFTC — Commitments of Traders** (API officielle `publicreporting.cftc.gov`, jeux `gpe5-46if` et `72hh-3qpy`, futures seuls) | Non | Non publié ; lecture au plus toutes les 30 min | Positions des grands intervenants par catégorie sur les marchés à terme américains, historique complet. Données publiques de l'État américain (domaine public), la CFTC demande à être citée | 2 rapports par semaine depuis le 16 déc. 2026 : lundi → mercredi, mercredi → vendredi (avant : mardi → vendredi) ; décalage possible les jours fériés | Positions sur les futures (COT) | ✅ testé |
| **CoinGecko** (API publique) | Non | ~5–30 appels/min selon la charge ; le client espace les appels de 2,2 s et met en cache 2 min | 10 000+ cryptoactifs : prix, capitalisation, volumes, dominance | ~1–2 min | Crypto | ✅ testé |
| **Alternative.me** Fear & Greed | Non | — | Indice de sentiment crypto 0–100 (**estimation composite**, pas une donnée de marché) | Quotidien | Crypto | ✅ testé |
| **GDELT DOC 2.0** | Non | ~1 requête / 5 s (HTTP 429 au-delà) | Métadonnées d'articles mondiaux (titre, lien, domaine) | ~15 min | Actualités (recherche par mot-clé) | ✅ testé (429 fréquents → source secondaire) |
| **Flux RSS officiels** | Non | Interrogés au plus toutes les 5 min | Fed (communiqués, discours), BCE (presse, blog), BoE (news, discours, publications), SEC (communiqués), MarketWatch | Temps de publication | Actualités, Banques centrales, Alertes « news » | ✅ testé |
| **Sites des banques centrales** (Fed, BCE) | Non | 1 lecture / 24 h | Calendriers officiels des réunions (FOMC avec SEP, Conseil des gouverneurs) | — | Banques centrales, Calendrier | ✅ testé |
| **Données de référence curatées** (dans le dépôt) | — | — | Spécifications de contrats futures (CME/ICE), identifiants d'ETF (ISIN, réplication, distribution) avec lien émetteur | Revue manuelle (nov. 2026) | Matières premières, ETF | Vérifié manuellement |

### Flux intégrés mais non vérifiables depuis l'environnement de développement

| Flux | Raison | Comportement |
|---|---|---|
| CNBC (RSS) | HTTP 403 renvoyé par CNBC aux IP de datacenter | Marqué en erreur dans le panneau SRC ; devrait fonctionner depuis une connexion résidentielle |
| Yahoo Finance RSS, Les Echos (RSS) | Testés en local (nov. 2026) : Yahoo RSS HTTP 404 (flux supprimé), Les Echos HTTP 503 | **Retirés**. Les titres Yahoo restent disponibles via la recherche d'actualités ; Le Monde Économie remplace Les Echos pour l'actualité française (non vérifiable depuis l'environnement cloud) |

---

## 2. Choix par module

| Module | Source principale | Secours / complément | Remarques |
|---|---|---|---|
| A. Market Overview | Yahoo (cotations groupées + historique 2 ans pour 1S/1M/3M/YTD/1A) | — | **MSCI World** : niveau d'indice sous licence → affiché via l'ETF iShares URTH, **libellé comme proxy** |
| B. Equities | Yahoo (profil, ratios, actionnariat, consensus) | SEC EDGAR pour les sociétés US | ROIC, croissances, CAGR **calculés par le terminal** (formules documentées) |
| C. ETF & Funds | Yahoo / Morningstar (frais, encours, top 10, secteurs) | Référentiel curaté (ISIN, réplication, distribution) + lien émetteur | Répartition géographique et tracking difference : **aucune source gratuite exploitable** → affiché « indisponible » |
| D. Crypto | CoinGecko | Alternative.me (sentiment) | Données de marché / estimations clairement séparées. Pas de métriques on-chain dans la v1 (voir §4) |
| E. Fixed Income | US Treasury, BCE (courbe AAA), BoE | FRED (taux 10 ans OCDE mensuels, spreads, breakevens) | Courbes *par* (US) vs *spot* (EA, UK) explicitement distinguées |
| F. Forex & Commodities | Yahoo (paires, futures front-month) | FRED/EIA (prix **spot** physiques) | Futures et spot séparés, unités et contrats affichés |
| G. Economic Data | FRED (US + miroirs OCDE), Eurostat (EA/FR/DE), BCE, BoE | FMI WEO (annuel, 7 zones) | Fréquence, unité, définition, dernière observation et détection « STALE » |
| H. Central Banks | FRED/BCE/BoE (taux), sites Fed & BCE (calendriers), RSS (communiqués, discours) | FRED (bilans Fed, Eurosystème, BoJ) | Historique des décisions **dérivé** des séries officielles (dates d'effet) |
| I. News | RSS officiels & éditeurs | Recherche Yahoo par mot-clé, GDELT | Titre + extrait fourni par l'éditeur + lien ; paywalls respectés ; dé-duplication |
| J. Financial Statements | Yahoo (états standardisés, 4–5 ans annuels, 5–6 trimestres) | SEC XBRL (10+ ans, tels que publiés) | Concept US-GAAP utilisé affiché pour chaque ligne |
| K. Valuation | Données de J + B | — | Calculs côté client (TypeScript testé) |
| L. Portfolio | Saisie / import CSV (SQLite local) + Yahoo (prix, FX historiques) | — | Aucune connexion bancaire ou courtier |
| M. Economic Calendar | Yahoo (événements macro : publié et précédent ; résultats d'entreprises : bénéfice par action attendu, publié et surprise) | Calendriers Fed & BCE, dates des titres suivis | **Yahoo ne fournit pas de consensus économique aujourd'hui** (vérifié en décembre 2026 : 0 sur 1 427 annonces) ; la case reste vide, jamais inventée. Surprise masquée si elle ne correspond pas aux deux chiffres affichés ou si le bénéfice attendu est négatif ou proche de zéro (moins de 0,10). Au plus les 250 plus grandes entreprises de la période |

---

## 3. Sources étudiées et non retenues (ou réservées)

| Source | Évaluation | Décision |
|---|---|---|
| **Alpha Vantage** | Offre gratuite limitée à **25 requêtes/jour** ; nombreuses fonctions passées en premium | Insuffisant pour un terminal ; non intégré |
| **Financial Modeling Prep** | 250 req/jour, mais une grande partie des endpoints (non-US, historique long) réservée aux offres payantes depuis 2024 | Non intégré |
| **Twelve Data** | 800 req/jour, 8/min ; couverture européenne partielle en gratuit | Non intégré (quota trop bas pour ~70 instruments surveillés) |
| **Stooq** (CSV) | Gratuit, sans clé, bon historique EOD | Bon candidat de **secours** pour l'historique ; non joignable depuis l'environnement de développement → non intégré dans la v1 |
| **Nasdaq Data Link** | La plupart des jeux gratuits (WIKI, etc.) sont gelés ou payants | Non retenu |
| **CoinCap** | API v2 fermée en 2025 ; v3 nécessite une clé | Non retenu (CoinGecko suffit) |
| **World Bank API** | Gratuit, sans clé, annuel ; recouvre le FMI WEO sans les projections | Connecteur écrit (`providers/stats.py`) mais **non branché** : WEO préféré |
| **OCDE (SDMX)** | Gratuit, quotas stricts (requêtes/heure) | Les séries utiles sont accessibles via les miroirs FRED |
| **INSEE (BDM)** | Gratuit mais inscription sur le portail API | Eurostat couvre la France avec des définitions harmonisées ; candidat pour une v2 |
| **Banque de France — Webstat** | Gratuit avec clé | Non nécessaire en v1 (politique monétaire = BCE) ; liens officiels fournis |
| **Companies House (UK)** | Gratuit avec clé | Candidat v2 pour les dépôts des sociétés britanniques |
| **PMI S&P Global / ISM** | Propriétaires, non redistribuables gratuitement | **Indisponible** — affiché comme tel ; indicateurs de confiance CE / UMich proposés à la place |
| **Reuters, FT, Bloomberg News** | Pas de flux libre de droits exploitable | Non intégrés (pas de contournement de paywall) |
| **mempool.space / blockchain.com** (on-chain BTC) | Gratuits, sans clé | Candidats v2 pour des métriques on-chain (frais, hashrate) |

---

## 4. Limites connues (transparence)

- **Pas de temps réel streaming** : les cotations sont rafraîchies par interrogation (30–60 s) et restent
  **différées** selon les règles des places. Le badge de chaque panneau l'indique.
- Les endpoints Yahoo sont **non officiels** : ils peuvent changer ou être limités. Le cache SQLite sert alors la
  dernière copie valide, marquée `STALE`, et le panneau SRC signale l'erreur.
- Plusieurs séries OCDE miroir sur FRED ne sont plus mises à jour (ex. IPC Royaume-Uni, Chine, production
  industrielle Japon). Elles sont **automatiquement marquées STALE** (âge mesuré depuis la fin de la période).
- Banque du Japon : taux au jour le jour (moyenne mensuelle de marché), pas la cible officielle.
  PBoC : seul le taux d'escompte (FMI, décalé) est disponible gratuitement ; LPR et repo 7 jours non couverts.
- Les rendements souverains hors US/EA/UK sont des **moyennes mensuelles** OCDE.
- Les pairs (RV) proviennent de la liste de similarité comportementale de Yahoo, pas d'une classification GICS.
