# Mini Crypto Backend (FastAPI + MySQL)

```
CoinGecko (keyless)  ->  this backend (+ MySQL)  ->  Flutter app
```

Flutter only talks to this backend. The backend talks to CoinGecko, stores the
data, and falls back to stored or mock data when CoinGecko fails.

## 1. Set up your MySQL connection (.env file)

The `.env` file holds your MySQL Workbench connection details. It lives in the
`crypto_backend` folder, next to `main.py`.

```bash
cp .env.example .env
open -e .env          # opens it in TextEdit (or use: nano .env)
```

Fill in the values you use in MySQL Workbench:

```
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_password
DB_NAME=your_database_name
```

- The tables are created automatically on first start. You write no SQL.
- If the database name does not exist yet, the backend tries to create it.
- `.env` starts with a dot, so Finder hides it (press Cmd + Shift + . to show hidden files).
- Never share or commit `.env` (it is in `.gitignore`).

## 2. Run

```bash
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

- Swagger docs: http://localhost:8000/docs
- On first start the DB is seeded with mock coins, so the app works immediately.
  Within a few seconds the first live refresh replaces them with real data.
- Then refresh the SCHEMAS in MySQL Workbench to see `coins`, `global_stats`,
  `chart_cache` and `coin_details`.

## Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /health` | status + whether data is live / stale / mock |
| `GET /coins` | coin list with search, filter, sort, pagination |
| `GET /coins/{id}` | coin details (+ description, links, categories) |
| `GET /coins/{id}/chart?days=1\|7\|30\|90\|365` | price chart points |
| `GET /market/stats` | global stats + top gainers / losers |

### `/coins` query params

| Param | Values |
|---|---|
| `search` | text, matches name or symbol |
| `sort` | `market_cap` (default), `rank`, `price`, `volume`, `change_24h`, `change_7d`, `name` |
| `order` | `desc` (default), `asc` |
| `filter` | `all`, `gainers`, `losers` |
| `cap_tier` | `large` (>= $10B), `mid` ($1B-$10B), `small` (< $1B) |
| `min_price`, `max_price` | numbers |
| `page`, `per_page` | default 1 and 50 (max 100) |

Examples:

```bash
curl "http://localhost:8000/coins?search=sol"
curl "http://localhost:8000/coins?filter=gainers&sort=change_24h&order=desc"
curl "http://localhost:8000/coins?cap_tier=mid&sort=volume"
curl "http://localhost:8000/coins/bitcoin"
curl "http://localhost:8000/coins/bitcoin/chart?days=7"
curl "http://localhost:8000/market/stats"
```

Every response has `source` (`live`, `stale`, or `mock`) and `updated_at`, so
the app can show "Last updated ..." or a "sample data" badge.

Chart `prices` is a list of `[timestamp_ms, price]`:

```json
{ "coin_id": "bitcoin", "days": 7,
  "prices": [[1765000000000, 97000.1], [1765003600000, 97150.8]],
  "stats": { "high": 99000, "low": 95000, "change_pct": 2.1 },
  "source": "live", "updated_at": "2026-12-15T05:00:00+00:00" }
```

## How data is stored

| Data | Refresh | What happens |
|---|---|---|
| Coin list (top 100) | every 5 min (background) | **upsert**: same coin id -> same row, values updated |
| Global stats | every 5 min (background) | single row **replaced** |
| Charts | on demand, cached 5 min (24h) / 15 min (others) | row **replaced** when stale |
| Coin details | on demand, cached 1 hour | row **replaced** when stale |

If CoinGecko fails: stored data is served (`stale`), and charts fall back to the
last cached chart, then to generated mock data.

## Connecting Flutter

| Where the app runs | Base URL |
|---|---|
| Android emulator | `http://10.0.2.2:8000` |
| iOS simulator | `http://localhost:8000` |
| Real phone (same Wi-Fi) | `http://<your-computer-ip>:8000` |

On Android release builds, plain `http` needs `android:usesCleartextTraffic="true"`
in `AndroidManifest.xml` (debug builds allow it already).

## Config (optional environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `DB_HOST` `DB_PORT` `DB_USER` `DB_PASSWORD` `DB_NAME` | see `.env.example` | MySQL connection |
| `REFRESH_SECONDS` | 300 | how often the coin list is refreshed |
| `COINGECKO_MIN_INTERVAL` | 3 | minimum seconds between CoinGecko calls |
| `COINGECKO_API_KEY` | none | free Demo key, if you ever get one |

## Limits

- Only the top 100 coins are stored, so search covers those only.
- The watchlist is not stored here. Keep it in Flutter (SharedPreferences / Hive).
- Keyless CoinGecko rate limits are low and vary. The cache and throttling keep
  the backend well under them.
