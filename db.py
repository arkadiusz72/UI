from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

DB_PATH = Path(__file__).resolve().parent / "magazyn_saas.db"

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS items (
    sku TEXT PRIMARY KEY,
    nazwa TEXT NOT NULL,
    kategoria TEXT NOT NULL,
    jednostka TEXT NOT NULL CHECK (jednostka IN ('szt.', 'l', 'kpl.')),
    pozwala_ulamki INTEGER NOT NULL DEFAULT 0 CHECK (pozwala_ulamki IN (0, 1)),
    stan_aktualny REAL NOT NULL CHECK (stan_aktualny >= 0),
    min_stan REAL NOT NULL CHECK (min_stan >= 0),
    aktywny INTEGER NOT NULL DEFAULT 1 CHECK (aktywny IN (0, 1)),
    utworzono_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now'))
);

CREATE TABLE IF NOT EXISTS movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now')),
    nr_dokumentu TEXT NOT NULL,
    sku TEXT NOT NULL REFERENCES items(sku) ON UPDATE CASCADE,
    typ_operacji TEXT NOT NULL CHECK (typ_operacji IN ('PZ', 'WZ', 'KOREKTA', 'COFNIĘCIE')),
    ilosc REAL NOT NULL CHECK (ilosc > 0),
    stan_przed REAL NOT NULL CHECK (stan_przed >= 0),
    stan_po REAL NOT NULL CHECK (stan_po >= 0),
    uwagi TEXT NOT NULL DEFAULT '',
    ref_movement_id INTEGER REFERENCES movements(id)
);

CREATE INDEX IF NOT EXISTS idx_movements_sku ON movements(sku);
CREATE INDEX IF NOT EXISTS idx_movements_timestamp ON movements(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_movements_typ ON movements(typ_operacji);
"""

SEED_ITEMS: list[tuple[str, str, str, str, int, float, float]] = [
    ("MOT-OIL-5W30", "Filtr oleju", "Filtry", "szt.", 0, 18.0, 6.0),
    ("MOT-CL-5L", "Płyn chłodniczy 5L", "Płyny eksploatacyjne", "l", 1, 45.0, 15.0),
    ("MOT-LMP-H7", "Żarówka H7", "Oświetlenie", "szt.", 0, 4.0, 8.0),
    ("MOT-BELT-PK", "Pasek klinowy", "Napęd", "szt.", 0, 11.0, 4.0),
    ("MOT-WIP-600", "Wycieraczka 600mm", "Nadwozie", "kpl.", 0, 0.0, 5.0),
    ("MOT-BRK-F", "Klocki hamulcowe przód", "Układ hamulcowy", "kpl.", 0, 7.0, 4.0),
    ("MOT-SPK-IR", "Świeca zapłonowa", "Zapłon", "szt.", 0, 24.0, 8.0),
    ("MOT-AIR-01", "Filtr powietrza kabinowy", "Filtry", "szt.", 0, 9.0, 5.0),
]


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=30.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
    except sqlite3.OperationalError:
        conn.execute("PRAGMA journal_mode = DELETE;")
    return conn


@contextmanager
def transaction(db_path: Path = DB_PATH) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    started = False
    try:
        conn.execute("BEGIN IMMEDIATE;")
        started = True
        yield conn
        if conn.in_transaction:
            conn.execute("COMMIT;")
    except Exception:
        if started and conn.in_transaction:
            try:
                conn.execute("ROLLBACK;")
            except sqlite3.Error:
                pass
        raise
    finally:
        conn.close()


def init_db(db_path: Path = DB_PATH) -> None:
    # Tworzenie tabel i indeksów wykonujemy osobno, bo DDL/executescript potrafi
    # niejawnie zamknąć transakcję w SQLite.
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
    finally:
        conn.close()

    with transaction(db_path) as conn:
        existing_count = conn.execute("SELECT COUNT(*) AS cnt FROM items").fetchone()["cnt"]
        if existing_count == 0:
            for sku, nazwa, kat, jm, ulamki, stan, min_stan in SEED_ITEMS:
                conn.execute(
                    """
                    INSERT INTO items (sku, nazwa, kategoria, jednostka, pozwala_ulamki, stan_aktualny, min_stan)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (sku, nazwa, kat, jm, ulamki, stan, min_stan),
                )

            seed_movements = [
                ("2026-12-14T09:15:00", "PZ/2026/12/001", "MOT-OIL-5W30", "PZ", 20.0, 0.0, 20.0, "Dostawa poranna"),
                ("2026-12-15T14:20:00", "WZ/2026/12/002", "MOT-OIL-5W30", "WZ", 2.0, 20.0, 18.0, "Zlecenie serwisowe #412"),
                ("2026-12-16T11:05:00", "PZ/2026/12/003", "MOT-CL-5L", "PZ", 60.0, 0.0, 60.0, "Beczka zbiorcza"),
                ("2026-12-17T16:40:00", "WZ/2026/12/004", "MOT-CL-5L", "WZ", 15.0, 60.0, 45.0, "Wydanie na flotę"),
                ("2026-12-18T10:10:00", "PZ/2026/12/005", "MOT-LMP-H7", "PZ", 12.0, 0.0, 12.0, "Uzupełnienie"),
                ("2026-12-19T13:50:00", "WZ/2026/12/006", "MOT-LMP-H7", "WZ", 8.0, 12.0, 4.0, "Wymiana hurtowa"),
                ("2026-12-20T08:30:00", "PZ/2026/12/007", "MOT-WIP-600", "PZ", 6.0, 0.0, 6.0, "Dostawa sezonowa"),
                ("2026-12-20T17:12:00", "WZ/2026/12/008", "MOT-WIP-600", "WZ", 6.0, 6.0, 0.0, "Wydanie ostatniego kompletu"),
            ]
            for ts, doc, sku, typ, qty, before, after, uwagi in seed_movements:
                conn.execute(
                    """
                    INSERT INTO movements (timestamp, nr_dokumentu, sku, typ_operacji, ilosc, stan_przed, stan_po, uwagi)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (ts, doc, sku, typ, qty, before, after, uwagi),
                )
