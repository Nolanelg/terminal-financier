# Maintenance

## Tests
```bash
make test          # backend (pytest, hors-ligne) + frontend (vitest)
make test-live     # appels réels à chaque source : à lancer régulièrement, les API gratuites évoluent
make dev & make e2e   # parcours de navigation dans un vrai navigateur (Playwright)
make lint          # ruff + vérification TypeScript
```

## Ajouter une source de données
1. Créer les fonctions de collecte dans `backend/app/providers/<source>.py` en passant par
   `get_http().get(url, "<provider_id>", …)` (quotas et santé gérés automatiquement).
2. Déclarer la source dans `core/registry.py` (couverture, limites, conditions, clé éventuelle).
3. Si une politique de débit est nécessaire, l'ajouter à `HOST_POLICIES` dans `core/http.py`.
4. L'utiliser depuis un service avec `cached(clé, ttl, fonction)` et renvoyer `envelope(data, Provenance(...))`.
5. Ajouter un test de parseur (fixture) et un test `live`.

## Ajouter une série macroéconomique
Ajouter une entrée `Series` dans `services/macro_catalog.py` (fournisseur, requête, unité, fréquence,
définition), puis vérifier avec `pytest -m live` ou `GET /api/macro/series/<id>`. Une série qui cesse d'être
mise à jour apparaîtra automatiquement comme `STALE`.

## Ajouter un panneau
1. Créer `frontend/src/widgets/MonPanneau.tsx` (props `{ panel }`, appeler `useReportProv(query.data)`).
2. Le déclarer dans `widgets/registry.ts` (titre, mnémonique, taille, `linkable`).
3. Optionnel : alias dans `WIDGET_ALIASES` (`lib/commands.ts`) et place dans un préréglage (`workspace/presets.ts`).

## Données curatées à revoir périodiquement
- `services/instruments.py` : univers d'indices, contrats futures (unités / tailles), référentiel ETF (ISIN,
  réplication, distribution). Vérifier sur les pages émetteurs (liens fournis) au moins une fois par an —
  exemple : l'ETF « IEAG » a changé d'indice et a été retiré en novembre 2026.
- `services/centralbanks.py` : liens officiels.
- `providers/news.py` : URL des flux RSS (le panneau SRC signale ceux en erreur).

## Accès refusé par un site
Le terminal s'identifie honnêtement : sous son propre nom, ou sous celui de la bibliothèque HTTP qu'il utilise
(`UA_PROFILES` et `HOST_PROFILE` dans `core/http.py`). Il ne se fait jamais passer pour un navigateur ou un autre
logiciel. Si un site refuse l'accès (HTTP 403), le terminal n'insiste pas : la source apparaît « UNAVAILABLE »
dans le panneau SRC, et la dernière copie en cache est servie si elle existe.

Cas de Yahoo Finance (constaté en décembre 2026) : les historiques de cours, la recherche et les états financiers
répondent, mais l'ouverture de session (`getcrumb`) est refusée (HTTP 429) ; une nouvelle demande n'est faite que
toutes les 5 minutes. Pendant ce temps :
- `get_quotes` (`services/market.py`) reconstruit chaque cotation depuis l'historique (`price_source: "history"`) ;
- `profile` (`services/equity.py`) renvoie une fiche partielle (`partial: true`, liste `unavailable`) ;
- ETF, screener et calendriers Yahoo restent indisponibles.

Yahoo renvoie aussi `TotalRevenue` et `DilutedEPS` vides. Le chiffre d'affaires est reconstruit (`CostOfRevenue` +
`GrossProfit`) ; à défaut, il vient de la SEC, comme le BPA, pour les sociétés cotées aux États-Unis. `line_sources`
donne l'origine de chaque ligne concernée.

## Historique quotidien
`services/history.py` enregistre une photo par jour, en heure locale du PC, dans la table `daily_snapshots` de
`data/terminal.db` (environ 33 Ko par photo, soit 12 Mo par an).
- **Quand** : quelques secondes après le démarrage, même sans page ouverte, puis après minuit si le terminal reste
  ouvert. La photo de minuit contient les derniers cours connus à cette heure-là ; l'heure de chaque cotation est notée.
- Si Yahoo refuse les cours, rien n'est enregistré, même si l'écran affiche alors des prix tirés de l'historique : nouvel
  essai toutes les 15 minutes.
- Si une partie secondaire manque (macro, calendrier, un flux d'actualités, un instrument), le reste est enregistré et
  la liste `missing` dit ce qui manque.
- **Définitif** : la base refuse toute modification d'une photo, et `Clear cache` n'y touche pas. Un jour manqué reste
  vide, il n'est jamais reconstitué.
- **Privé** : `data/` et `*.db` sont ignorés par git, et une mise à jour (`git pull`) n'y touche pas. Le portefeuille et la
  watchlist ne figurent pas dans les photos.
- **Docker** : l'heure du conteneur est UTC ; ajouter `TZ=Europe/Paris` dans `.env` pour avoir l'heure de Paris.

## Dépannage
| Symptôme | Cause probable | Action |
|---|---|---|
| Panneaux Yahoo en erreur, HTTP 429 | Limitation par IP | Attendre quelques minutes ; le cache sert la dernière copie (`STALE`) |
| « could not obtain crumb » | Changement côté Yahoo | Vider le cache (`SRC › Clear cache`) ; si persistant, mettre à jour `providers/yahoo.py` |
| Séries FRED en timeout | Trop de requêtes simultanées | Déjà limité à 2 ; relancer |
| SEC 403 | User-Agent non descriptif | Renseigner `TF_SEC_USER_AGENT` avec votre contact |
| Flux RSS en erreur | URL modifiée ou blocage | Mettre à jour `providers/news.py` |

## Sauvegarde
Toutes les données personnelles (portefeuilles, alertes, espaces de travail, réglages, historique quotidien) sont dans
`data/terminal.db`. Copier ce fichier suffit (serveur arrêté, ou via `sqlite3 data/terminal.db ".backup x.db"`).
