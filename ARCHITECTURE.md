# ARCHITECTURE

## 1. Vue d'ensemble

```
┌──────────────────────────── Navigateur (http://127.0.0.1:8000) ────────────────────────────┐
│  React 18 + TypeScript (Vite)                                                              │
│  ┌ TopBar ─ horloges, alertes ┐ ┌ TickerTape ┐ ┌ CommandBar (parseur + autocomplétion) ┐    │
│  ┌ NavBar ┐ ┌ WorkspaceTabs ┐ ┌ WorkspaceGrid (react-grid-layout, 24 colonnes) ┐ StatusBar  │
│               Panel ─► Widget (lazy) ─► useEnv() ─► TanStack Query ─► /api/...             │
│  Zustand : espaces de travail, groupes de liaison A–D, historique ─► localStorage + /api    │
└──────────────────────────────────────────┬─────────────────────────────────────────────────┘
                                           │ JSON (enveloppe data + provenance + errors)
┌──────────────────────────────────────────▼─────────────────────────────────────────────────┐
│  FastAPI (Python 3.11+)                                                                     │
│  api/*      routeurs fins (validation des paramètres)                                       │
│  services/* logique métier : marchés, actions, ETF, crypto, taux, macro, BC, news,          │
│             calendrier, portefeuille, alertes, insights                                     │
│  analytics/ fonctions pures testées (performance, risque, comptabilité de portefeuille)     │
│  providers/ connecteurs indépendants : yahoo, stats (FRED/BCE/Eurostat/FMI/Trésor/BoE),     │
│             sec, crypto, news (RSS/GDELT), cbsites                                          │
│  core/      HttpClient (quotas par hôte, retries) · Cache (mémoire + SQLite, stale)         │
│             Provenance · Registry (santé des sources) · Database (SQLite WAL)               │
│  Tâche de fond : moteur d'alertes (asyncio, toutes les 60 s)                                │
└──────────────────────────────────────────┬─────────────────────────────────────────────────┘
                                           │ HTTPS (proxy système respecté)
                         Sources publiques gratuites (voir DATA_SOURCES.md)
```

Un seul processus sert l'API **et** l'interface compilée (`frontend/dist`). En développement, Vite (port 5173)
relaie `/api` vers FastAPI (port 8000).

## 2. Choix technologiques

| Besoin | Choix | Pourquoi |
|---|---|---|
| UI | **React 18 + TypeScript + Vite** | Application locale mono-utilisateur : pas besoin du rendu serveur de Next.js ; Vite = démarrage instantané, build statique servi par l'API |
| Style | **Tailwind CSS** + variables CSS (`styles.css`) | Système de design dense et cohérent, aucun composant SaaS générique |
| Graphiques de cours | **TradingView Lightweight Charts** 4.2 | Chandeliers, volumes, moyennes mobiles, superpositions en %, très performant |
| Autres graphiques | **Apache ECharts** 5 | Heatmaps (treemap), courbes de taux, macro multi-axes, camemberts, corrélations |
| Espaces de travail | **react-grid-layout** | Panneaux déplaçables / redimensionnables, compaction verticale |
| État | **Zustand** (+ persist) | Store minimal ; persistance localStorage + synchronisation SQLite |
| Données | **TanStack Query** | Cache client, rafraîchissement périodique, conservation des données pendant le rechargement |
| API | **FastAPI** + httpx async | Asynchrone (dizaines d'appels concurrents), validation, OpenAPI auto (`/docs`) |
| Stockage | **SQLite** (WAL) | Zéro administration, transactionnel, sauvegarde = copier `data/terminal.db`. PostgreSQL inutile pour un usage personnel |
| Cache | Mémoire + table SQLite | Pas de Redis : un seul processus ; la copie SQLite sert de secours « stale » après redémarrage |
| Temps réel | Interrogation périodique (15–60 s) | Les sources gratuites sont différées : un WebSocket n'apporterait pas de fraîcheur réelle |
| Calculs | numpy (serveur) ; TypeScript pur (valorisation, client) | Valorisation recalculée instantanément à chaque saisie |

## 3. Structure des dossiers

```
backend/
  app/
    main.py              app FastAPI, routeurs, service du frontend compilé, cycle de vie (alertes, photo quotidienne)
    config.py            paramètres (variables d'environnement TF_*)
    core/                http.py · cache.py · db.py · provenance.py · registry.py · context.py
    providers/           yahoo.py · stats.py · sec.py · crypto.py · news.py · cbsites.py · cftc.py
    services/            market · equity · etf · crypto · rates · macro(+catalog) · centralbanks · news ·
                         calendar · portfolio · alerts · insights · history · cot · instruments (univers curatés)
    analytics/           perf.py (rendements, vol, drawdown, RSI, z-score, corrélation, bêta, HHI)
                         portfolio.py (coût moyen, P&L réalisé, TWR, import CSV)
    api/                 un routeur par module
  tests/                 pytest : unitaires, parseurs (fixtures), API hors-ligne, live (-m live)
frontend/
  src/
    lib/                 api.ts · hooks.ts · format.ts · commands.ts · navigate.ts · valuation.ts (+ tests)
    state/store.ts       Zustand
    workspace/           presets.ts · WorkspaceGrid.tsx · sync.ts
    components/          shell/ (TopBar, TickerTape, CommandBar, NavBar, WorkspaceTabs, StatusBar, Help, Panel)
                         ui/ (DataTable, SourceBadge, Spark, Tabs, Num, States) · charts/ (PriceChart, EChart)
    widgets/             30 panneaux + registry.ts
  e2e/                   test de navigation dans un vrai navigateur
scripts/                 start.sh · start.ps1 · dev.sh
docs/                    API.md · MODULES.md · MAINTENANCE.md
```

## 4. Couche de données

### Fournisseurs (`providers/`)
Chaque connecteur est une collection de fonctions asynchrones **sans état** qui renvoient des structures
normalisées (séries `[{date, value}]`, barres `[{t,o,h,l,c,v}]`…). Ils ne connaissent ni le cache ni l'UI : on
peut en remplacer un sans toucher au reste.

### Client HTTP (`core/http.py`)
- politique par hôte : concurrence maximale + espacement minimal (CoinGecko 2,2 s, GDELT 5,5 s, SEC 0,15 s…) ;
- re-essais avec temporisation sur 429/5xx ; enregistrement de chaque appel dans le **registre** (succès,
  échecs, latence, dernière erreur) exposé par `/api/sources` ;
- mode `TF_OFFLINE=true` : aucun appel réseau (tests).

### Cache (`core/cache.py`)
`get_or_fetch(clé, ttl, fetcher)` : valeur fraîche en mémoire → sinon un seul appel partagé entre requêtes
concurrentes → stockage mémoire + SQLite. En cas d'échec, la dernière copie est renvoyée avec `stale=True` ;
sans copie, l'erreur remonte (HTTP 503 explicite). TTL typiques : cotations 30 s, historiques 30 min,
fondamentaux 6 h, macro 3–24 h selon la fréquence.

### Provenance (`core/provenance.py`)
Toute réponse = `{data, provenance, errors}`. `provenance` contient `source`, `source_url`, `fetched_at`,
`as_of`, `timeliness` (realtime / delayed / eod / historical / reference), `delay_minutes`, `frequency`, `unit`,
`currency`, `status` (ok, delayed, historical, stale, partial, unavailable, error, not_configured), `note`.
Le composant `SourceBadge` l'affiche dans l'en-tête de chaque panneau (survol = détail complet).

### Base SQLite (`core/db.py`)
Tables : `cache`, `kv` (réglages, watchlist, filtres sauvegardés), `portfolios`, `transactions`, `alerts`,
`alert_events`, `workspaces`, `daily_snapshots` (une photo par jour, jamais modifiée). Fichier : `data/terminal.db` (ignoré par git).

## 5. Système de commandes

`lib/commands.ts` (pur, testé) transforme une saisie en action :
`MODULE` · `<TICKER> [<PLACE>] [<FONCTION>]` (codes de place à deux lettres : `MC FP` → `MC.PA`) · `COMP a b c` ·
`NEW <PANNEAU>` · `WS <n|nom>` · `HELP`. `lib/navigate.ts` exécute l'action sur le store (changement d'espace,
groupe de liaison A, maximisation du panneau ciblé). L'autocomplétion combine modules, fonctions, historique et la
recherche de titres (`/api/market/search`, débouncée, mise en cache 1 h).

## 6. Espaces de travail

- Grille de 24 colonnes, lignes de 22 px ; panneaux déplaçables par leur barre de titre, redimensionnables.
- 16 préréglages (Daily Briefing, Global Markets, Equity Research, Macro Research, Fixed Income, Crypto, Portfolio,
  ETF, FX & Commodities, News, Calendar, Central Banks, Valuation, Alerts & Sources, History,
  Positioning) ; « Save as » crée une copie
  personnelle ; « Reset » restaure un préréglage.
- **Groupes de liaison** A (orange), B (bleu), C (vert), D (violet) : les panneaux d'une même couleur partagent
  le titre sélectionné (cliquer le carré coloré pour changer de groupe).
- Persistance : `localStorage` immédiat + copie dans SQLite (`/api/workspaces`, débouncée) → configuration
  retrouvée après fermeture, même si le navigateur est réinitialisé.

## 7. Sécurité

- Aucune clé ni secret dans le dépôt ; toutes les options via `TF_*` (`.env`, ignoré par git ; `.env.example`
  fourni). Aucune clé n'est requise pour faire fonctionner l'application.
- Le serveur écoute sur `127.0.0.1` par défaut (le portefeuille est une donnée personnelle) ; Docker publie aussi
  uniquement sur localhost.
- CORS limité au serveur de développement ; liens externes ouverts avec `rel="noreferrer"`.
- Import CSV : taille limitée (5 Mo), validation ligne par ligne, rien n'est importé en cas d'erreur.
- Le frontend statique n'est servi que depuis `frontend/dist` (protection contre la traversée de chemin).

## 8. Déploiement ultérieur

Le `Dockerfile` construit une image unique (build Node → image Python). Pour un hébergement distant il faudrait
ajouter une authentification (le terminal est conçu mono-utilisateur, sans comptes) et, en cas de forte charge,
remplacer SQLite par PostgreSQL dans `core/db.py` (seul module qui accède à la base).
