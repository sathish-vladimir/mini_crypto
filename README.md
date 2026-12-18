# Mini Crypto Backend (FastAPI + MySQL)

```
CoinGecko (free, no key)  ->  this backend  ->  MySQL  ->  Flutter app
```

The backend fetches crypto data from CoinGecko every 5 minutes, saves it in
MySQL, and gives it to the Flutter app through a small REST API. The app never
calls CoinGecko directly.

## Files

| File | What it does |
|---|---|
| `.env` | MySQL connection details (host, port, user, password, database name) |
| `main.py` | Starts the server, fetches data every 5 minutes, defines the 3 endpoints |
| `coingecko.py` | Gets the top 100 coins and the global market numbers from CoinGecko |
| `db.py` | Connects to MySQL, creates the tables, saves and reads the data |
| `requirements.txt` | Python packages to install |

## 1. Set up the MySQL connection

Create the `.env` file in this folder (next to `main.py`):

```bash
cp .env.example .env
open -e .env
```

Fill in the same values you use in MySQL Workbench:

```
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_password
DB_NAME=your_database_name
```

- The database must already exist in MySQL Workbench. The tables are created automatically.
- `.env` starts with a dot, so Finder hides it. Press Cmd + Shift + . to show it.
- Do not share or commit `.env`.

## 2. Run

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

If `pip install` fails building `cryptography`, run `python -m pip install --upgrade pip` and try again.

When it starts, the log shows:

```
saved 100 coins from CoinGecko
saved global market stats
```

Open http://localhost:8000/docs to try the endpoints.

## How it works

1. On start, `main.py` creates the tables (`db.py`) and fetches data once (`coingecko.py`), so data is ready.
2. Every 5 minutes it fetches again and saves. A new coin adds a row, and an existing coin updates its row, so there are no duplicates.
3. The app calls the endpoints, which read from MySQL, so responses are fast.
4. If CoinGecko fails or is rate limited, the error is logged and the app keeps getting the last saved data.

## Tables (created automatically)

| Table | Content |
|---|---|
| `coins` | One row per coin (top 100), updated every 5 minutes |
| `global_stats` | One row with the market statistics |

## Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /health` | Check that the server is running |
| `GET /coins` | Coin list with search, filter, sort and paging |
| `GET /market/stats` | Total market cap, volume, BTC and ETH dominance, top gainers and losers |

### `/coins` options

| Option | Values |
|---|---|
| `search` | text, matches name or symbol |
| `sort` | `market_cap` (default), `rank`, `price`, `volume`, `change_24h`, `change_7d`, `name` |
| `order` | `desc` (default) or `asc` |
| `filter` | `all`, `gainers`, `losers` |
| `cap_tier` | `large` (over $10B), `mid` ($1B to $10B), `small` (under $1B) |
| `min_price`, `max_price` | numbers |
| `page`, `per_page` | default 1 and 50 (max 100) |

Examples:

```bash
curl "http://localhost:8000/coins"
curl "http://localhost:8000/coins?search=sol"
curl "http://localhost:8000/coins?filter=gainers&sort=change_24h"
curl "http://localhost:8000/market/stats"
```

Each coin includes price, market cap, rank, volume, 24h high and low, 24h and 7d change,
supply (circulating, total, max), all-time high, and a short 7-day price list (`sparkline`)
that the app uses for the chart.

## Connecting Flutter

| Where the app runs | Base URL |
|---|---|
| Android emulator | `http://10.0.2.2:8000/` |
| iOS simulator | `http://127.0.0.1:8000/` |
| Real phone (same Wi-Fi) | `http://<your-computer-ip>:8000/` |

## Optional setting

| Variable | Default | Meaning |
|---|---|---|
| `REFRESH_SECONDS` | 300 | How often data is fetched from CoinGecko |

## Limits

- Only the top 100 coins are stored, so search covers those only.
- The watchlist is saved in the Flutter app, not in the backend.
- CoinGecko's free API has a low rate limit, so the backend fetches only every 5 minutes.
