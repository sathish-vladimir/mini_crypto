import json
import os
import time
from contextlib import contextmanager

import pymysql
from dotenv import load_dotenv
from pymysql.cursors import DictCursor

load_dotenv()

DB_HOST = os.environ["DB_HOST"]
DB_PORT = int(os.environ["DB_PORT"])
DB_USER = os.environ["DB_USER"]
DB_PASSWORD = os.environ["DB_PASSWORD"]
DB_NAME = os.environ["DB_NAME"]

SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS coins (
        id VARCHAR(100) PRIMARY KEY,
        symbol VARCHAR(50) NOT NULL,
        name VARCHAR(255) NOT NULL,
        image VARCHAR(500),
        current_price DOUBLE,
        market_cap DOUBLE,
        market_cap_rank INT,
        total_volume DOUBLE,
        high_24h DOUBLE,
        low_24h DOUBLE,
        price_change_pct_24h DOUBLE,
        price_change_pct_7d DOUBLE,
        circulating_supply DOUBLE,
        total_supply DOUBLE,
        max_supply DOUBLE,
        ath DOUBLE,
        sparkline MEDIUMTEXT,
        source VARCHAR(10) NOT NULL DEFAULT 'live',
        updated_at BIGINT NOT NULL,
        INDEX idx_coins_rank (market_cap_rank)
    ) CHARACTER SET utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS global_stats (
        id INT PRIMARY KEY,
        data MEDIUMTEXT NOT NULL,
        source VARCHAR(10) NOT NULL,
        updated_at BIGINT NOT NULL
    ) CHARACTER SET utf8mb4
    """,
]

COIN_COLUMNS = [
    "id", "symbol", "name", "image", "current_price", "market_cap",
    "market_cap_rank", "total_volume", "high_24h", "low_24h",
    "price_change_pct_24h", "price_change_pct_7d", "circulating_supply",
    "total_supply", "max_supply", "ath",
]

SORT_COLUMNS = {
    "market_cap": "market_cap",
    "rank": "market_cap_rank",
    "price": "current_price",
    "volume": "total_volume",
    "change_24h": "price_change_pct_24h",
    "change_7d": "price_change_pct_7d",
    "name": "name",
}

CAP_TIERS = {  # (min inclusive, max exclusive)
    "large": (10_000_000_000, None),
    "mid": (1_000_000_000, 10_000_000_000),
    "small": (None, 1_000_000_000),
}


@contextmanager
def connect():
    conn = pymysql.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME,
        charset="utf8mb4",
        cursorclass=DictCursor,
        connect_timeout=10,
    )
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _all(conn, sql: str, params=()) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return list(cur.fetchall())


def _one(conn, sql: str, params=()) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def _exec(conn, sql: str, params=()) -> None:
    with conn.cursor() as cur:
        cur.execute(sql, params)


def init_db() -> None:
    """Create the tables if they do not exist yet."""
    try:
        with connect() as conn:
            for stmt in SCHEMA:
                _exec(conn, stmt)
    except pymysql.err.OperationalError as exc:
        raise RuntimeError(
            f"Cannot connect to MySQL at {DB_HOST}:{DB_PORT} as '{DB_USER}' "
            f"(database '{DB_NAME}'): {exc}. Check your .env file and that "
            "MySQL is running."
        ) from exc



def upsert_coins(coins: list[dict]) -> None:
    """New coin -> insert a row. Coin already saved -> update the same row."""
    now = int(time.time())
    columns = COIN_COLUMNS + ["sparkline", "updated_at"]
    placeholders = ", ".join(["%s"] * len(columns))
    updates = ", ".join(f"{c}=VALUES({c})" for c in columns if c != "id")
    sql = (
        f"INSERT INTO coins ({', '.join(columns)}) VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {updates}"
    )
    rows = [
        [c.get(k) for k in COIN_COLUMNS] + [json.dumps(c.get("sparkline") or []), now]
        for c in coins
    ]
    with connect() as conn:
        with conn.cursor() as cur:
            cur.executemany(sql, rows)


def query_coins(
    search: str | None,
    sort: str,
    order: str,
    flt: str,
    cap_tier: str | None,
    min_price: float | None,
    max_price: float | None,
    page: int,
    per_page: int,
) -> tuple[list[dict], int]:
    where, params = [], []

    if search:
        like = f"%{search.strip().lower()}%"
        where.append("(LOWER(name) LIKE %s OR LOWER(symbol) LIKE %s)")
        params += [like, like]
    if flt == "gainers":
        where.append("price_change_pct_24h > 0")
    elif flt == "losers":
        where.append("price_change_pct_24h < 0")
    if cap_tier in CAP_TIERS:
        low, high = CAP_TIERS[cap_tier]
        if low is not None:
            where.append("market_cap >= %s")
            params.append(low)
        if high is not None:
            where.append("market_cap < %s")
            params.append(high)
    if min_price is not None:
        where.append("current_price >= %s")
        params.append(min_price)
    if max_price is not None:
        where.append("current_price <= %s")
        params.append(max_price)

    where_sql = f"WHERE {' AND '.join(where)}" if where else ""
    column = SORT_COLUMNS[sort]
    direction = "ASC" if order == "asc" else "DESC"

    with connect() as conn:
        total = _one(conn, f"SELECT COUNT(*) AS n FROM coins {where_sql}", params)["n"]
        rows = _all(
            conn,
            f"SELECT * FROM coins {where_sql} "
            f"ORDER BY {column} IS NULL, {column} {direction} LIMIT %s OFFSET %s",
            params + [per_page, (page - 1) * per_page],
        )

    coins = []
    for row in rows:
        row["sparkline"] = json.loads(row["sparkline"] or "[]")[::4]
        coins.append(row)
    return coins, total


def top_movers(limit: int = 5) -> tuple[list[dict], list[dict]]:
    """The coins that rose the most and fell the most in 24 hours."""
    base = (
        "SELECT id, symbol, name, image, current_price, price_change_pct_24h "
        "FROM coins WHERE price_change_pct_24h IS NOT NULL "
    )
    with connect() as conn:
        gainers = _all(conn, base + "ORDER BY price_change_pct_24h DESC LIMIT %s", (limit,))
        losers = _all(conn, base + "ORDER BY price_change_pct_24h ASC LIMIT %s", (limit,))
    return gainers, losers


def last_updated() -> int | None:
    """Time (seconds) when the coins were last refreshed."""
    with connect() as conn:
        row = _one(conn, "SELECT MAX(updated_at) AS t FROM coins")
    return int(row["t"]) if row["t"] else None



def save_global(data: dict) -> None:
    with connect() as conn:
        _exec(
            conn,
            "INSERT INTO global_stats (id, data, source, updated_at) "
            "VALUES (1, %s, 'live', %s) ON DUPLICATE KEY UPDATE "
            "data=VALUES(data), updated_at=VALUES(updated_at)",
            (json.dumps(data), int(time.time())),
        )


def get_global() -> dict | None:
    with connect() as conn:
        row = _one(conn, "SELECT * FROM global_stats WHERE id = 1")
    if not row:
        return None
    return {"data": json.loads(row["data"]), "updated_at": row["updated_at"]}