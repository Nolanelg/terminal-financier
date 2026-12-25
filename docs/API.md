# API — Référence

Base : `http://127.0.0.1:8000`. Documentation interactive générée par FastAPI : **`/docs`** (Swagger) et `/redoc`.

Toutes les routes de données renvoient une enveloppe :

```json
{ "data": …, "provenance": { "source": "Yahoo Finance", "source_id": "yahoo", "source_url": "…",
  "fetched_at": "2026-11-27T09:12:03Z", "as_of": "2026-11-26T21:00:00Z", "timeliness": "delayed",
  "delay_minutes": 15, "frequency": null, "unit": null, "currency": "USD", "status": "ok",
  "note": "…", "cached": true }, "errors": [] }
```

Erreurs : `400` paramètre invalide · `404` ressource inconnue / non couverte (ex. société non enregistrée à la SEC)
· `503` source en erreur sans copie en cache : `{"detail": {"status": "error", "source": "...", "message": "..."}}`.

## Système
| Méthode | Route | Description |
|---|---|---|
| GET | `/api/health` | État du serveur, statistiques de cache |
| GET | `/api/sources` | Registre des sources : couverture, quotas, conditions, santé (appels, échecs, latence, dernière erreur) |
| POST | `/api/cache/clear` | Vide le cache (`{"prefix": ""}`) |
| GET/PUT | `/api/settings/{key}` | Réglages clé/valeur (ex. `watchlist`) |
| GET | `/api/briefing` | Briefing automatique (faits / calculs / interprétations étiquetés) |

## Marchés
| GET | Route | Paramètres |
|---|---|---|
| | `/api/market/monitor/{group}` | `indices`, `fx`, `commodities`, `us_yields`, `crypto`, `sectors_us` |
| | `/api/market/heatmap/{universe}` | `world`, `sectors_us`, `us_megacaps`, `cac40` |
| | `/api/market/history/{symbol}` | `range` (1d…max), `interval` (1m…3mo) |
| | `/api/market/quotes` | `symbols=A,B,C` (≤ 100) |
| | `/api/market/compare` | `symbols` (≤ 12), `range`, `window` (30 ou 90, facultatif : ajoute `rolling`, volatilité et corrélation glissantes) — séries rebasées 100, stats, corrélations |
| | `/api/market/search` | `q` |
| | `/api/market/fx/matrix` | Matrice croisée des devises majeures |
| | `/api/market/commodities/spot` | Prix spot physiques (EIA via FRED) |

## Actions
| Méthode | Route | Description |
|---|---|---|
| GET | `/api/equity/{symbol}/profile` | Description, statistiques, valorisation, fondamentaux TTM, ratios calculés, dividendes, actionnariat, consensus |
| GET | `/api/equity/{symbol}/financials?freq=annual\|quarterly` | États financiers standardisés + ratios calculés par période |
| GET | `/api/equity/{symbol}/sec/facts?freq=` | Faits XBRL tels que publiés (US) |
| GET | `/api/equity/{symbol}/sec/filings` | Liste des dépôts EDGAR |
| GET | `/api/equity/{symbol}/peers` | Pairs et multiples |
| GET | `/api/equity/{symbol}/news` | Titres liés à la société |
| GET | `/api/equity/{symbol}/insights` | Profil technique + constats étiquetés |
| POST | `/api/equity/screener` | `{"regions":["fr"], "sectors":["Energy"], "ranges":{"pe":{"max":15}}, "sort":"market_cap", "order":"desc", "size":100}` |
| GET | `/api/equity/screener/meta` | Champs, régions, secteurs disponibles |
| GET/PUT/DELETE | `/api/equity/screens/saved[/{name}]` | Filtres sauvegardés |

## ETF · Crypto · Taux · Macro · Banques centrales
| GET | Route |
|---|---|
| | `/api/etf/universe` · `/api/etf/{symbol}` · `/api/etf/compare?symbols=` |
| | `/api/crypto/markets?vs=usd&n=100` · `/api/crypto/global` · `/api/crypto/sentiment` · `/api/crypto/chart/{coin_id}?days=` |
| | `/api/rates/curve/{US\|EA\|UK}` · `/api/rates/sovereigns` · `/api/rates/key` |
| | `/api/macro/catalog` · `/api/macro/series/{id}?start=` · `/api/macro/dashboard/{country}` · `/api/macro/compare/{imf_indicator}` |
| | `/api/centralbanks` |
| | `/api/cot` : positions nettes CFTC de 8 marchés à terme, une ligne par catégorie d'intervenants, avec 3 ans d'historique ; `last` = date des positions, `missing` = ce qui manque |

## Actualités & calendrier
| GET | Route | Paramètres |
|---|---|---|
| | `/api/news` | `q`, `asset` (equities, rates, fx, commodities, crypto, macro, central_banks), `country`, `sector`, `source`, `category`, `symbol`, `hours`, `limit`, `gdelt` |
| | `/api/calendar` | `start`, `end` (≤ 62 jours), `kinds=economic,earnings,central_banks,own`, `region` |

## Historique quotidien
| GET | Route | Réponse |
|---|---|---|
| | `/api/history` | Tous les jours depuis la première photo : `saved`, `missed` ou `waiting` (aujourd'hui), avec la raison de l'attente et l'heure du prochain essai |
| | `/api/history/{AAAA-MM-JJ}` | La photo telle qu'elle a été enregistrée ; `404` si le jour est manqué |
| | `/api/history/{AAAA-MM-JJ}/since` | Prix actuels des chiffres clés et des mouvements inhabituels de cette photo, écart en % ou en points de base |

## Portefeuille
| Méthode | Route |
|---|---|
| GET/POST | `/api/portfolios` (`{"name","base_currency","benchmark"}`) |
| PATCH/DELETE | `/api/portfolios/{id}` |
| GET/POST | `/api/portfolios/{id}/transactions` (une transaction ou `{"rows":[…]}`) |
| DELETE | `/api/portfolios/{id}/transactions/{tx_id}` |
| POST | `/api/portfolios/{id}/import` (multipart `file`, `?dry_run=true`) |
| GET | `/api/portfolios/{id}/export` (CSV) · `/valuation` · `/analytics` · `/var` (perte possible sur 1 jour) |

Format CSV : `date,symbol,type,quantity,price,fees,currency,note` — `type` ∈ BUY, SELL, DIVIDEND (montant total
dans `price`), DEPOSIT, WITHDRAWAL, FEE. Séparateur `,` `;` ou tabulation ; virgule décimale acceptée.

## Alertes & espaces de travail
| Méthode | Route |
|---|---|
| GET/POST | `/api/alerts` (`{"kind","symbol","params","label","repeat"}`) |
| PATCH/DELETE | `/api/alerts/{id}` |
| GET | `/api/alerts/events?unseen=true` · POST `/api/alerts/events/seen` · POST `/api/alerts/evaluate` |
| GET/PUT/DELETE | `/api/workspaces[/{id}]` |

Types d'alertes : `price_above`/`price_below` (`level`), `change_above`/`change_below` (`pct`),
`crypto_above`/`crypto_below` (`level`, `coin`), `macro_release` (`series_id`), `earnings` (`days`),
`news_keyword` (`keyword`).
