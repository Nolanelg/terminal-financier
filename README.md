# Terminal Financier · Financial Terminal

🇫🇷 [Français](#français) · 🇬🇧 [English](#english)

> ⚠️ **Projet expérimental, non maintenu. Aucun lien avec Bloomberg. Pas un conseil en investissement.**
> ⚠️ **Experimental, unmaintained project. Not affiliated with Bloomberg. Not investment advice.**

---

## Français

**Terminal Financier est un terminal financier personnel, qui tourne sur votre ordinateur et affiche marchés, actions,
macroéconomie, crypto et actualités à partir de sources de données gratuites.**

### À savoir avant de commencer

- **Cotations différées** : les cours affichés ont en général **environ 15 minutes de retard** (parfois plus, selon
  la place boursière). Ce n'est pas un outil de trading en temps réel.
- **Projet expérimental et non maintenu** : je l'ai construit pour mon usage personnel. Les *pull requests* sont les
  bienvenues, mais **sans garantie de réponse**.
- **Aucun lien avec Bloomberg** : ce projet n'est ni affilié, ni approuvé, ni soutenu par Bloomberg L.P. ou par
  l'un des fournisseurs de données cités.
- **Pas un conseil en investissement** : les chiffres peuvent être faux, incomplets ou en retard. Vérifiez toujours
  auprès d'une source officielle avant de prendre une décision.

### Limites connues

*Constaté en décembre 2026.* Yahoo refuse une partie des demandes du terminal (HTTP 429). Le terminal s'identifie
sous son vrai nom et ne contourne pas ce refus. Conséquences :

**Ne marche pas**
- le screener d'actions ;
- les calendriers Yahoo (résultats d'entreprises, statistiques économiques) et les alertes « résultats » ;
- les fiches détaillées des ETF (composition, frais, encours) ;
- sur les fiches actions : description, dirigeants, actionnaires, avis d'analystes, bêta, dividendes ;
- les capitalisations et multiples des sociétés comparables, et la répartition du portefeuille par secteur et pays.

**Marche, mais autrement**
- **Cours** : pris dans l'historique de prix de Yahoo, relus toutes les 5 minutes au plus. L'heure du cours est
  affichée ; Yahoo n'indique pas son retard.
- **Ratios des fiches actions** : calculés sur le dernier exercice annuel, pas sur les 12 derniers mois.
- **Chiffre d'affaires** : Yahoo le renvoie vide. Il est recalculé (coût des ventes + marge brute) ou pris à la SEC
  pour les sociétés américaines qui n'ont pas ces lignes, comme les banques. L'origine est indiquée par †.
- **Bénéfice par action** : vient de la SEC pour les sociétés américaines (parfois absent) ; indisponible pour les
  autres.
- **Actions étrangères cotées aux États-Unis (ADR)** : pas de capitalisation ni de valeur par action, car le nombre
  d'actions ordinaires ne correspond pas au cours de l'ADR.

D'autres sites peuvent aussi refuser l'accès (par exemple les flux CNBC). Le panneau `SRC` montre l'état de chaque
source. Yahoo peut changer ses règles à tout moment, dans un sens ou dans l'autre.

### Ce qu'il fait

Une seule interface, pilotée au clavier, avec des panneaux déplaçables : marchés mondiaux, fiches actions, états
financiers, valorisation (DCF), ETF, taux et courbes, devises, matières premières, macroéconomie, banques centrales,
crypto, actualités, calendrier, portefeuille et alertes. Chaque panneau indique d'où vient la donnée et de quand
elle date.

### Installer et lancer

Il vous faut **Python 3.11 ou plus récent**, **Node.js 18 ou plus récent** et une connexion Internet.

1. Téléchargez le projet (bouton vert **Code → Download ZIP** sur GitHub, puis décompressez), ou avec git :
   ```bash
   git clone https://github.com/Nolanelg/terminal-financier.git
   cd terminal-financier
   ```
2. Lancez-le :
   - **Windows** : double-cliquez sur `Lancer le terminal.bat`.
   - **macOS / Linux** :
     ```bash
     ./scripts/start.sh
     ```
3. Ouvrez **http://127.0.0.1:8000** dans votre navigateur.

Le premier lancement prend quelques minutes (installation des dépendances). Le script crée aussi un fichier `.env`
à partir de `.env.example`.

### Configuration (fichier `.env`)

Ouvrez `.env` avec un éditeur de texte. Une seule ligne est vraiment recommandée :

| Variable | À quoi elle sert |
|---|---|
| `TF_SEC_USER_AGENT` | La SEC (gendarme boursier américain) demande que chaque outil donne une adresse mail de contact. Mettez **la vôtre**, par exemple `TerminalFinancier/1.0 vous@exemple.fr`. Sans elle, les états financiers américains peuvent être refusés. |
| `TF_FRED_API_KEY` | Facultatif. Clé gratuite FRED : ajoute des informations sur les séries macro. Tout marche sans. |
| Les autres (`TF_PORT`, `TF_DATA_DIR`…) | Facultatifs, les valeurs par défaut conviennent. |

**Ne publiez jamais votre fichier `.env`** (il est déjà exclu par `.gitignore`).

### Sources de données

Le code ne contient aucune donnée : c'est **votre ordinateur** qui va chercher les données chez chaque fournisseur.
Vous êtes responsable du respect de leurs conditions d'utilisation, qui limitent souvent l'usage à un **usage
personnel et non commercial**.

| Source | Utilisée pour | Conditions principales |
|---|---|---|
| Yahoo Finance (accès non officiel) | Cours, historiques, fondamentaux | Usage personnel uniquement, pas de redistribution |
| FRED (Fed de St. Louis) | Macro US, spreads | Citer la source ; certaines séries appartiennent à des tiers |
| BCE, Eurostat | Macro zone euro | Réutilisation libre en citant la source |
| FMI, Banque mondiale | Macro mondiale | Citer la source (Banque mondiale : CC BY 4.0) |
| US Treasury, Bank of England | Courbes de taux | Domaine public US / Open Government Licence |
| SEC EDGAR | Dépôts et comptes des sociétés US | Adresse de contact obligatoire, 10 requêtes/s max |
| CoinGecko | Crypto | Mention « Data provided by CoinGecko » obligatoire |
| Alternative.me | Indice Fear & Greed crypto | Mention de la source à côté de la donnée |
| GDELT | Actualités mondiales | Libre, en citant GDELT |
| Flux RSS (MarketWatch, CNBC, Le Monde, Fed, BCE, BoE, SEC) | Titres d'actualité + liens | Lecture personnelle ; les articles restent chez l'éditeur |

Plus de détails : [DATA_SOURCES.md](DATA_SOURCES.md).

### Tests

```bash
make install
make test
```

### Licence

Code sous licence [MIT](LICENSE) © 2026 Nolan El Gaouzi. Les données restent la propriété de leurs fournisseurs.
Graphiques : [TradingView Lightweight Charts™](https://www.tradingview.com/) (Apache 2.0, logo d'attribution
conservé) et Apache ECharts (Apache 2.0).

---

## English

**Financial Terminal is a personal app that runs on your own computer and shows markets, stocks, macro,
crypto and news from free data sources.**

### Before you start

- **Delayed quotes**: prices are usually **delayed by about 15 minutes** (sometimes more, depending on the
  exchange). This is not a real-time trading tool.
- **Experimental and unmaintained**: I built it for my own use. Pull requests are welcome, but **there is no
  guarantee of a reply**.
- **Not affiliated with Bloomberg**: this project is not affiliated with, endorsed or sponsored by Bloomberg L.P.
  or by any of the data providers listed below.
- **Not investment advice**: numbers can be wrong, incomplete or late. Always check an official source before
  making any decision.

### Known limitations

*Observed in December 2026.* Yahoo refuses some of the terminal's requests (HTTP 429). The terminal identifies itself
under its real name and does not work around that refusal. As a result:

**Does not work**
- the stock screener;
- Yahoo calendars (company earnings, economic releases) and "earnings" alerts;
- detailed ETF pages (holdings, fees, assets);
- on stock pages: description, management, shareholders, analyst opinions, beta, dividends;
- market caps and multiples of peer companies, and the portfolio breakdown by sector and country.

**Works, but differently**
- **Prices** come from Yahoo's price history, re-read every 5 minutes at most. The time of each price is shown; Yahoo
  does not state its delay.
- **Ratios on stock pages** are computed on the last fiscal year, not the last 12 months.
- **Revenue**: Yahoo returns it empty. It is rebuilt (cost of revenue + gross profit), or taken from the SEC for US
  companies without those lines, such as banks. The origin is marked with †.
- **Earnings per share** come from the SEC for US companies (sometimes missing); unavailable for the others.
- **Foreign companies listed in the US (ADRs)**: no market cap or value per share, because the number of ordinary
  shares does not match the ADR price.

Other sites may refuse access too (CNBC feeds, for example). The `SRC` panel shows the state of each source. Yahoo can
change its rules at any time, either way.

### What it does

One keyboard-driven screen with movable panels: world markets, stock pages, financial statements, valuation (DCF),
ETFs, rates and curves, FX, commodities, macro, central banks, crypto, news, calendar, portfolio and alerts. Every
panel shows where its data comes from and how old it is.

### Install and run

You need **Python 3.11+**, **Node.js 18+** and an Internet connection.

1. Get the code (green **Code → Download ZIP** button on GitHub, then unzip), or with git:
   ```bash
   git clone https://github.com/Nolanelg/terminal-financier.git
   cd terminal-financier
   ```
2. Start it:
   - **Windows**: double-click `Lancer le terminal.bat`.
   - **macOS / Linux**:
     ```bash
     ./scripts/start.sh
     ```
3. Open **http://127.0.0.1:8000** in your browser.

The first start takes a few minutes (dependencies are installed). The script also creates a `.env` file from
`.env.example`.

### Configuration (`.env` file)

| Variable | What it is for |
|---|---|
| `TF_SEC_USER_AGENT` | The SEC asks every tool to give a contact e-mail. Put **your own**, e.g. `TerminalFinancier/1.0 you@example.org`. Without it, US filings may be refused. |
| `TF_FRED_API_KEY` | Optional free FRED key: adds metadata to macro series. Everything works without it. |
| Others (`TF_PORT`, `TF_DATA_DIR`…) | Optional, defaults are fine. |

**Never publish your `.env` file** (it is already excluded by `.gitignore`).

### Data sources

The code ships no data: **your computer** fetches it from each provider. You are responsible for following their
terms of use, which often limit use to **personal, non-commercial use**. See the table in the French section above
and [DATA_SOURCES.md](DATA_SOURCES.md). Notably: Yahoo Finance is accessed through unofficial endpoints for
personal use only; crypto data is *provided by CoinGecko*; news items are headlines and links to the publishers.

### Tests

```bash
make install
make test
```

### License

Code under the [MIT License](LICENSE) © 2026 Nolan El Gaouzi. Data remains the property of its providers.
Charts: [TradingView Lightweight Charts™](https://www.tradingview.com/) (Apache 2.0, attribution logo kept) and
Apache ECharts (Apache 2.0).
