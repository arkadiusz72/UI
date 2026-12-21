from __future__ import annotations

import csv
import io
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from db import DB_PATH, transaction


@dataclass(frozen=True)
class CartLine:
    sku: str
    typ_operacji: str  # 'PZ' | 'WZ' | 'KOREKTA'
    ilosc: float
    uwagi: str = ""


def _validate_quantity(ilosc: float, pozwala_ulamki: int, jednostka: str) -> float:
    if not isinstance(ilosc, (int, float)) or isinstance(ilosc, bool):
        raise ValueError("Ilość musi być liczbą.")
    qty = float(ilosc)
    if qty <= 0:
        raise ValueError("Ilość musi być większa od 0.")
    if not pozwala_ulamki and not qty.is_integer():
        raise ValueError(f"Jednostka '{jednostka}' jest niepodzielna — podaj liczbę całkowitą.")
    return round(qty, 4)


def _generate_doc_number(conn: sqlite3.Connection, prefix: str) -> str:
    now = datetime.now()
    ym = now.strftime("%Y/%m")
    row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM movements WHERE nr_dokumentu LIKE ?",
        (f"{prefix}/{ym}/%",),
    ).fetchone()
    seq = int(row["cnt"]) + 1
    return f"{prefix}/{ym}/{seq:04d}"


def list_items(db_path: Path = DB_PATH, include_inactive: bool = False) -> pd.DataFrame:
    where = "" if include_inactive else "WHERE aktywny = 1"
    with transaction(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT
                sku,
                nazwa,
                kategoria,
                jednostka,
                pozwala_ulamki,
                stan_aktualny,
                min_stan,
                aktywny,
                CASE
                    WHEN stan_aktualny <= 0 THEN 'BRAK'
                    WHEN stan_aktualny < min_stan THEN 'NISKI'
                    ELSE 'OK'
                END AS status,
                CASE
                    WHEN min_stan <= 0 THEN 1.0
                    ELSE ROUND(MIN(stan_aktualny / min_stan, 1.5), 3)
                END AS ratio_min
            FROM items
            {where}
            ORDER BY
                CASE WHEN stan_aktualny <= 0 THEN 0 WHEN stan_aktualny < min_stan THEN 1 ELSE 2 END,
                sku ASC
            """
        ).fetchall()

    cols = [
        "sku", "nazwa", "kategoria", "jednostka", "pozwala_ulamki",
        "stan_aktualny", "min_stan", "aktywny", "status", "ratio_min",
    ]
    if not rows:
        return pd.DataFrame(columns=cols)
    return pd.DataFrame([dict(r) for r in rows], columns=cols)


def list_movements(
    db_path: Path = DB_PATH,
    sku: str | None = None,
    typ_operacji: str | None = None,
    limit: int = 500,
) -> pd.DataFrame:
    clauses: list[str] = []
    params: list[Any] = []
    if sku and sku != "ALL":
        clauses.append("m.sku = ?")
        params.append(sku)
    if typ_operacji and typ_operacji != "ALL":
        clauses.append("m.typ_operacji = ?")
        params.append(typ_operacji)

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    params.append(int(limit))

    with transaction(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT
                m.id,
                m.timestamp,
                m.nr_dokumentu,
                m.sku,
                i.nazwa,
                m.typ_operacji,
                m.ilosc,
                i.jednostka,
                m.stan_przed,
                m.stan_po,
                m.uwagi,
                m.ref_movement_id
            FROM movements m
            LEFT JOIN items i ON i.sku = m.sku
            {where_sql}
            ORDER BY m.id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()

    cols = [
        "id", "timestamp", "nr_dokumentu", "sku", "nazwa", "typ_operacji",
        "ilosc", "jednostka", "stan_przed", "stan_po", "uwagi", "ref_movement_id",
    ]
    if not rows:
        return pd.DataFrame(columns=cols)
    return pd.DataFrame([dict(r) for r in rows], columns=cols)


def create_item(
    sku: str,
    nazwa: str,
    kategoria: str,
    jednostka: str,
    min_stan: float,
    stan_poczatkowy: float = 0.0,
    db_path: Path = DB_PATH,
) -> None:
    clean_sku = sku.strip().upper()
    clean_name = nazwa.strip()
    clean_cat = kategoria.strip() or "Ogólne"

    if not clean_sku or len(clean_sku) < 3:
        raise ValueError("SKU musi mieć co najmniej 3 znaki.")
    if not clean_name:
        raise ValueError("Nazwa towaru nie może być pusta.")
    if jednostka not in ("szt.", "l", "kpl."):
        raise ValueError("Nieprawidłowa jednostka miary.")

    pozwala_ulamki = 1 if jednostka == "l" else 0
    min_val = round(float(min_stan), 4)
    init_val = round(float(stan_poczatkowy), 4)
    if min_val < 0 or init_val < 0:
        raise ValueError("Stany nie mogą być ujemne.")
    if not pozwala_ulamki and (not min_val.is_integer() or not init_val.is_integer()):
        raise ValueError(f"Jednostka '{jednostka}' nie obsługuje ułamków.")

    with transaction(db_path) as conn:
        exists = conn.execute("SELECT 1 FROM items WHERE sku = ?", (clean_sku,)).fetchone()
        if exists:
            raise ValueError(f"SKU '{clean_sku}' już istnieje w bazie.")

        conn.execute(
            """
            INSERT INTO items (sku, nazwa, kategoria, jednostka, pozwala_ulamki, stan_aktualny, min_stan)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (clean_sku, clean_name, clean_cat, jednostka, pozwala_ulamki, init_val, min_val),
        )

        if init_val > 0:
            doc = _generate_doc_number(conn, "PZ")
            conn.execute(
                """
                INSERT INTO movements (nr_dokumentu, sku, typ_operacji, ilosc, stan_przed, stan_po, uwagi)
                VALUES (?, ?, 'PZ', ?, 0.0, ?, 'Stan początkowy przy utworzeniu SKU')
                """,
                (doc, clean_sku, init_val, init_val),
            )


def update_item_meta(
    sku: str,
    nazwa: str,
    kategoria: str,
    min_stan: float,
    db_path: Path = DB_PATH,
) -> None:
    clean_name = nazwa.strip()
    clean_cat = kategoria.strip() or "Ogólne"
    if not clean_name:
        raise ValueError("Nazwa towaru nie może być pusta.")
    min_val = round(float(min_stan), 4)
    if min_val < 0:
        raise ValueError("Minimalny stan nie może być ujemny.")

    with transaction(db_path) as conn:
        row = conn.execute(
            "SELECT sku, jednostka, pozwala_ulamki FROM items WHERE sku = ?",
            (sku,),
        ).fetchone()
        if not row:
            raise ValueError(f"Nie znaleziono SKU '{sku}'.")
        if not row["pozwala_ulamki"] and not min_val.is_integer():
            raise ValueError(f"Jednostka '{row['jednostka']}' wymaga całkowitego min_stan.")

        conn.execute(
            """
            UPDATE items
            SET nazwa = ?, kategoria = ?, min_stan = ?
            WHERE sku = ?
            """,
            (clean_name, clean_cat, min_val, sku),
        )


def execute_batch_movements(
    lines: list[CartLine],
    doc_type: str,
    uwagi_dokumentu: str = "",
    db_path: Path = DB_PATH,
) -> str:
    if not lines:
        raise ValueError("Koszyk ruchów jest pusty.")
    if doc_type not in ("PZ", "WZ", "KOREKTA"):
        raise ValueError("Nieobsługiwany typ dokumentu.")

    with transaction(db_path) as conn:
        doc_no = _generate_doc_number(conn, doc_type)

        for line in lines:
            row = conn.execute(
                """
                SELECT sku, nazwa, jednostka, pozwala_ulamki, stan_aktualny, aktywny
                FROM items WHERE sku = ?
                """,
                (line.sku,),
            ).fetchone()
            if not row or not row["aktywny"]:
                raise ValueError(f"SKU '{line.sku}' nie istnieje lub jest nieaktywne.")

            qty = _validate_quantity(line.ilosc, int(row["pozwala_ulamki"]), str(row["jednostka"]))
            stan_przed = float(row["stan_aktualny"])

            if doc_type == "PZ":
                stan_po = round(stan_przed + qty, 4)
            elif doc_type == "WZ":
                stan_po = round(stan_przed - qty, 4)
                if stan_po < 0:
                    raise ValueError(
                        f"Blokada WZ dla {line.sku} ({row['nazwa']}): "
                        f"dostępne {stan_przed:g} {row['jednostka']}, próba wydania {qty:g}."
                    )
            else:  # KOREKTA — ustawia nowy stan docelowy qty (inwentaryzacja)
                stan_po = qty

            note = (line.uwagi or uwagi_dokumentu or "").strip()
            if doc_type == "KOREKTA":
                note = f"[Inwentaryzacja -> {stan_po:g}] {note}".strip()

            conn.execute(
                "UPDATE items SET stan_aktualny = ? WHERE sku = ?",
                (stan_po, line.sku),
            )
            conn.execute(
                """
                INSERT INTO movements (nr_dokumentu, sku, typ_operacji, ilosc, stan_przed, stan_po, uwagi)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (doc_no, line.sku, doc_type, qty, stan_przed, stan_po, note),
            )

    return doc_no


def undo_last_movement(db_path: Path = DB_PATH) -> int:
    """Cofnięcie ostatniego ruchu przez ruch kompensujący COFNIĘCIE (bez usuwania historii)."""
    with transaction(db_path) as conn:
        last = conn.execute(
            """
            SELECT id, nr_dokumentu, sku, typ_operacji, ilosc, stan_przed, stan_po
            FROM movements
            ORDER BY id DESC
            LIMIT 1
            """
        ).fetchone()
        if not last:
            raise ValueError("Brak ruchów do cofnięcia.")
        if last["typ_operacji"] == "COFNIĘCIE":
            raise ValueError("Ostatni wpis to już ruch kompensujący COFNIĘCIE.")

        already_undone = conn.execute(
            "SELECT 1 FROM movements WHERE ref_movement_id = ? LIMIT 1",
            (last["id"],),
        ).fetchone()
        if already_undone:
            raise ValueError(f"Ruch #{last['id']} został już cofnięty.")

        item = conn.execute(
            "SELECT stan_aktualny, nazwa FROM items WHERE sku = ?",
            (last["sku"],),
        ).fetchone()
        if not item:
            raise ValueError(f"Nie znaleziono pozycji {last['sku']}.")

        current_stock = float(item["stan_aktualny"])
        target_stock = float(last["stan_przed"])

        if target_stock < 0:
            raise ValueError("Nie można cofnąć ruchu — stan docelowy byłby ujemny.")

        delta = abs(round(current_stock - target_stock, 4))
        if delta == 0:
            delta = float(last["ilosc"])

        doc_no = _generate_doc_number(conn, "COR")
        conn.execute(
            "UPDATE items SET stan_aktualny = ? WHERE sku = ?",
            (target_stock, last["sku"]),
        )
        cur = conn.execute(
            """
            INSERT INTO movements (
                nr_dokumentu, sku, typ_operacji, ilosc, stan_przed, stan_po, uwagi, ref_movement_id
            )
            VALUES (?, ?, 'COFNIĘCIE', ?, ?, ?, ?, ?)
            """,
            (
                doc_no,
                last["sku"],
                delta,
                current_stock,
                target_stock,
                f"Kompensata ruchu #{last['id']} ({last['nr_dokumentu']})",
                last["id"],
            ),
        )
        return int(cur.lastrowid)


def get_kpis(db_path: Path = DB_PATH) -> dict[str, Any]:
    today = datetime.now().strftime("%Y-%m-%d")
    with transaction(db_path) as conn:
        sku_count = conn.execute("SELECT COUNT(*) AS c FROM items WHERE aktywny = 1").fetchone()["c"]
        total_qty = conn.execute(
            "SELECT COALESCE(SUM(stan_aktualny), 0) AS s FROM items WHERE aktywny = 1"
        ).fetchone()["s"]
        low_count = conn.execute(
            "SELECT COUNT(*) AS c FROM items WHERE aktywny = 1 AND stan_aktualny < min_stan"
        ).fetchone()["c"]
        today_ops = conn.execute(
            "SELECT COUNT(*) AS c FROM movements WHERE substr(timestamp, 1, 10) = ?",
            (today,),
        ).fetchone()["c"]

    return {
        "sku_count": int(sku_count),
        "total_qty": float(total_qty),
        "low_count": int(low_count),
        "today_ops": int(today_ops),
    }


def export_stock_csv(db_path: Path = DB_PATH) -> str:
    df = list_items(db_path=db_path)
    return df.to_csv(index=False)


def export_movements_csv(db_path: Path = DB_PATH) -> str:
    df = list_movements(db_path=db_path, limit=10000)
    return df.to_csv(index=False)


def import_stock_csv(csv_text: str, db_path: Path = DB_PATH) -> int:
    """Importuje stan początkowy z CSV (kolumny: sku, nazwa, kategoria, jednostka, stan_aktualny, min_stan)."""
    reader = csv.DictReader(io.StringIO(csv_text))
    required = {"sku", "nazwa", "kategoria", "jednostka", "stan_aktualny", "min_stan"}
    if not reader.fieldnames or not required.issubset({f.strip() for f in reader.fieldnames}):
        raise ValueError(f"CSV musi zawierać kolumny: {', '.join(sorted(required))}.")

    imported = 0
    with transaction(db_path) as conn:
        doc_no = _generate_doc_number(conn, "IMP")
        for row in reader:
            sku = (row.get("sku") or "").strip().upper()
            nazwa = (row.get("nazwa") or "").strip()
            kat = (row.get("kategoria") or "Import").strip()
            jm = (row.get("jednostka") or "szt.").strip()
            if not sku or not nazwa or jm not in ("szt.", "l", "kpl."):
                continue

            pozwala_ulamki = 1 if jm == "l" else 0
            stan = round(float(row.get("stan_aktualny") or 0), 4)
            min_s = round(float(row.get("min_stan") or 0), 4)
            if stan < 0 or min_s < 0:
                raise ValueError(f"Ujemne wartości w wierszu SKU '{sku}'.")

            prev_row = conn.execute(
                "SELECT stan_aktualny FROM items WHERE sku = ?", (sku,)
            ).fetchone()
            stan_przed = float(prev_row["stan_aktualny"]) if prev_row else 0.0

            conn.execute(
                """
                INSERT INTO items (sku, nazwa, kategoria, jednostka, pozwala_ulamki, stan_aktualny, min_stan)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(sku) DO UPDATE SET
                    nazwa = excluded.nazwa,
                    kategoria = excluded.kategoria,
                    jednostka = excluded.jednostka,
                    pozwala_ulamki = excluded.pozwala_ulamki,
                    stan_aktualny = excluded.stan_aktualny,
                    min_stan = excluded.min_stan,
                    aktywny = 1
                """,
                (sku, nazwa, kat, jm, pozwala_ulamki, stan, min_s),
            )
            conn.execute(
                """
                INSERT INTO movements (nr_dokumentu, sku, typ_operacji, ilosc, stan_przed, stan_po, uwagi)
                VALUES (?, ?, 'KOREKTA', ?, ?, ?, 'Import CSV')
                """,
                (doc_no, sku, max(stan, 0.01), stan_przed, stan),
            )
            imported += 1

    return imported
