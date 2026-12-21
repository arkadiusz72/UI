from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from db import init_db
from logic import (
    CartLine,
    create_item,
    execute_batch_movements,
    export_movements_csv,
    export_stock_csv,
    get_kpis,
    import_stock_csv,
    list_items,
    list_movements,
    undo_last_movement,
    update_item_meta,
)

st.set_page_config(
    page_title="WMS Core — Enterprise Warehouse",
    page_icon="🏭",
    layout="wide",
    initial_sidebar_state="expanded",
)

init_db()

# --- Inicjalizacja stanu sesji ---
st.session_state.setdefault("bg_theme", "Śnieg + Mikołaj")
st.session_state.setdefault("cart", [])
st.session_state.setdefault("form_nonce", 0)
st.session_state.setdefault("filter_cat", "Wszystkie")
st.session_state.setdefault("filter_status", "Wszystkie")
st.session_state.setdefault("search_query", "")


def render_ambient_background(theme: str) -> None:
    base_css = """
    <style>
      :root {
        --bg-0: #090c10;
        --bg-1: #0f141c;
        --border: rgba(255, 255, 255, 0.08);
        --text-muted: #94a3b8;
        --ok: #10b981;
        --warn: #f59e0b;
        --crit: #f43f5e;
      }
      .stApp {
        background: radial-gradient(circle at 15% 0%, #162032 0%, var(--bg-0) 55%);
        color: #f1f5f9;
      }
      .ambient-layer {
        position: fixed;
        inset: 0;
        pointer-events: none;
        z-index: 0;
        overflow: hidden;
      }
      .block-container {
        position: relative;
        z-index: 2;
        padding-top: 1.6rem;
      }
      .kpi-card {
        background: rgba(15, 20, 28, 0.82);
        backdrop-filter: blur(12px);
        border: 1px solid var(--border);
        border-radius: 14px;
        padding: 16px 18px;
      }
      .kpi-label {
        font-size: 0.78rem;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: var(--text-muted);
        margin-bottom: 6px;
      }
      .kpi-val {
        font-size: 1.75rem;
        font-weight: 700;
        line-height: 1.1;
      }
      .kpi-sub {
        font-size: 0.8rem;
        color: var(--text-muted);
        margin-top: 6px;
      }
      .accent-ok { color: var(--ok); }
      .accent-warn { color: var(--warn); }
      .accent-crit { color: var(--crit); }

      @keyframes fall-down {
        0% { transform: translate3d(0, -10vh, 0) rotate(0deg); opacity: 0; }
        15% { opacity: 0.9; }
        100% { transform: translate3d(40px, 108vh, 0) rotate(360deg); opacity: 0.2; }
      }
      @keyframes santa-fly {
        0%   { transform: translate3d(-18vw, 14vh, 0) scale(0.95); opacity: 0; }
        8%   { opacity: 0.9; }
        55%  { transform: translate3d(115vw, 9vh, 0) scale(1); opacity: 0.9; }
        56%  { opacity: 0; }
        100% { transform: translate3d(115vw, 9vh, 0); opacity: 0; }
      }
      .particle {
        position: absolute;
        top: -10vh;
        animation: fall-down linear infinite;
      }
      .santa {
        position: absolute;
        top: 0;
        left: 0;
        font-size: 2.1rem;
        filter: drop-shadow(0 0 12px rgba(255,255,255,0.35));
        animation: santa-fly 22s ease-in-out infinite;
      }
    </style>
    """

    if theme == "Śnieg + Mikołaj":
        particles = "".join(
            f'<span class="particle" style="left:{i*5.2:.1f}%;font-size:{10+(i%4)*5}px;'
            f'animation-duration:{7+(i%6)*2}s;animation-delay:-{(i*1.3)%9:.1f}s;color:#e2e8f0;">❄</span>'
            for i in range(19)
        )
        overlay = f'<div class="ambient-layer">{particles}<div class="santa">🛷🎅</div></div>'
    elif theme == "Liście jesienne":
        leaves = ["🍂", "🍁", "🌾"]
        particles = "".join(
            f'<span class="particle" style="left:{i*5.5:.1f}%;font-size:{15+(i%3)*5}px;'
            f'animation-duration:{8+(i%5)*2.5}s;animation-delay:-{(i*1.7)%10:.1f}s;">{leaves[i%3]}</span>'
            for i in range(18)
        )
        overlay = (
            '<style>.stApp{background:radial-gradient(circle at 20% 0%,#2a1912 0%,#0b0908 60%);}</style>'
            f'<div class="ambient-layer">{particles}</div>'
        )
    elif theme == "Słoneczny vibe":
        overlay = (
            '<style>'
            '.stApp{background:radial-gradient(circle at 85% 5%,rgba(251,191,36,0.28) 0%,rgba(249,115,22,0.12) 32%,#0b1018 72%);}'
            '.ambient-layer::after{content:"";position:absolute;top:-90px;right:-90px;width:320px;height:320px;'
            'border-radius:50%;background:radial-gradient(circle,rgba(253,224,71,0.45) 0%,rgba(253,224,71,0) 70%);}'
            '</style><div class="ambient-layer"></div>'
        )
    else:
        overlay = ""

    st.markdown(base_css + overlay, unsafe_allow_html=True)


# --- Sidebar: Motyw tła + Import/Eksport ---
with st.sidebar:
    st.markdown("### 🎨 Motyw i tło")
    theme = st.selectbox(
        "Styl ekranu",
        options=["Śnieg + Mikołaj", "Liście jesienne", "Słoneczny vibe", "Obsidian SaaS"],
        index=["Śnieg + Mikołaj", "Liście jesienne", "Słoneczny vibe", "Obsidian SaaS"].index(
            st.session_state["bg_theme"]
        ),
    )
    st.session_state["bg_theme"] = theme

    st.divider()
    st.markdown("### 📤 Eksport / Import CSV")
    st.download_button(
        "Pobierz stan (CSV)",
        data=export_stock_csv(),
        file_name="stan_magazynu.csv",
        mime="text/csv",
        use_container_width=True,
    )
    st.download_button(
        "Pobierz Kardex (CSV)",
        data=export_movements_csv(),
        file_name="kardex_ruchy.csv",
        mime="text/csv",
        use_container_width=True,
    )

    uploaded = st.file_uploader("Import stanu początkowego CSV", type=["csv"])
    if uploaded is not None and st.button("Zastosuj import CSV", use_container_width=True):
        try:
            count = import_stock_csv(uploaded.getvalue().decode("utf-8-sig"))
            st.toast(f"Zaimportowano/zaktualizowano {count} pozycji.", icon="✅")
            st.rerun()
        except Exception as exc:
            st.error(f"Błąd importu: {exc}")

render_ambient_background(st.session_state["bg_theme"])

# --- Nagłówek + KPI ---
st.markdown("## WMS Core · Zarządzanie Magazynem")
st.caption("Trwała baza SQLite (ACID), transakcje zbiorcze, ruch kompensujący COFNIĘCIE.")

kpis = get_kpis()
c1, c2, c3, c4 = st.columns(4)
with c1:
    st.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Łączna liczba SKU</div>'
        f'<div class="kpi-val">{kpis["sku_count"]}</div><div class="kpi-sub">Aktywne kartoteki</div></div>',
        unsafe_allow_html=True,
    )
with c2:
    st.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Suma jednostek</div>'
        f'<div class="kpi-val accent-ok">{kpis["total_qty"]:g}</div><div class="kpi-sub">Łączny stan fizyczny</div></div>',
        unsafe_allow_html=True,
    )
with c3:
    cls_low = "accent-crit" if kpis["low_count"] > 0 else "accent-ok"
    st.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Poniżej min_stan</div>'
        f'<div class="kpi-val {cls_low}">{kpis["low_count"]}</div><div class="kpi-sub">Wymaga uwagi / PZ</div></div>',
        unsafe_allow_html=True,
    )
with c4:
    st.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Operacje dzisiaj</div>'
        f'<div class="kpi-val">{kpis["today_ops"]}</div><div class="kpi-sub">Zaksięgowane w SQLite</div></div>',
        unsafe_allow_html=True,
    )

st.write("")

items_df = list_items()
sku_options = items_df["sku"].tolist()
sku_labels = {
    row["sku"]: f"{row['sku']} — {row['nazwa']} (stan: {row['stan_aktualny']:g} {row['jednostka']} | min: {row['min_stan']:g})"
    for _, row in items_df.iterrows()
}

tab_ops, tab_stock, tab_kardex, tab_sku = st.tabs(
    ["📦 Operacje magazynowe", "📊 Stan magazynu", "📜 Historia / Kardex", "🛠️ Zarządzanie SKU"]
)

# --- TAB 1: Operacje magazynowe + Koszyk zbiorczy ---
with tab_ops:
    col_form, col_cart = st.columns([1.15, 1], gap="large")

    with col_form:
        st.markdown("#### Dodaj pozycję do koszyka ruchów")
        nonce = st.session_state["form_nonce"]
        selected_sku = st.selectbox(
            "Towar (SKU)",
            options=sku_options,
            format_func=lambda s: sku_labels.get(s, s),
            key=f"sku_sel_{nonce}",
        )
        row_info = items_df[items_df["sku"] == selected_sku].iloc[0]
        is_frac = bool(row_info["pozwala_ulamki"])
        st.info(
            f"**Stan bieżący:** {row_info['stan_aktualny']:g} {row_info['jednostka']} · "
            f"**Próg min_stan:** {row_info['min_stan']:g} · "
            f"**Status:** `{row_info['status']}`"
        )

        with st.form(f"cart_add_form_{nonce}", clear_on_submit=False):
            typ_op = st.selectbox("Typ operacji", ["WZ", "PZ", "KOREKTA"])
            if is_frac:
                qty = st.number_input("Ilość / stan docelowy", min_value=0.1, step=0.5, value=1.0, format="%.2f")
            else:
                qty = float(st.number_input("Ilość / stan docelowy", min_value=1, step=1, value=1))
            uwagi = st.text_input("Uwagi / nr zlecenia", placeholder="np. Serwis #501")
            add_btn = st.form_submit_button("➕ Dodaj do koszyka", use_container_width=True)

        if add_btn:
            st.session_state["cart"].append(
                {
                    "sku": selected_sku,
                    "nazwa": row_info["nazwa"],
                    "jednostka": row_info["jednostka"],
                    "typ_operacji": typ_op,
                    "ilosc": float(qty),
                    "uwagi": uwagi.strip(),
                }
            )
            st.session_state["form_nonce"] += 1
            st.toast(f"Dodano {selected_sku} ({typ_op} {qty:g}) do koszyka.", icon="🛒")
            st.rerun()

    with col_cart:
        st.markdown("#### Koszyk ruchów (transakcja zbiorcza)")
        cart = st.session_state["cart"]
        if not cart:
            st.caption("Koszyk jest pusty. Dodaj co najmniej jedną pozycję po lewej.")
        else:
            st.dataframe(pd.DataFrame(cart), use_container_width=True, hide_index=True)
            doc_type = st.selectbox("Dokument zbiorczy", ["WZ", "PZ", "KOREKTA"], key="batch_doc_type")
            doc_note = st.text_input("Uwagi nagłówkowe dokumentu", placeholder="np. Dostawa główna / Inwentaryzacja")

            b1, b2 = st.columns(2)
            with b1:
                if st.button("✅ Zatwierdź transakcję", type="primary", use_container_width=True):
                    try:
                        lines = [
                            CartLine(
                                sku=entry["sku"],
                                typ_operacji=doc_type,
                                ilosc=float(entry["ilosc"]),
                                uwagi=entry["uwagi"] or doc_note,
                            )
                            for entry in cart
                        ]
                        doc_no = execute_batch_movements(lines, doc_type=doc_type, uwagi_dokumentu=doc_note)
                        st.session_state["cart"] = []
                        st.toast(f"Zaksięgowano dokument {doc_no}.", icon="✅")
                        st.rerun()
                    except ValueError as err:
                        st.error(str(err))
            with b2:
                if st.button("🗑️ Wyczyść koszyk", use_container_width=True):
                    st.session_state["cart"] = []
                    st.rerun()

# --- TAB 2: Stan magazynu ---
with tab_stock:
    f1, f2, f3 = st.columns([2, 1, 1])
    with f1:
        q = st.text_input("Szukaj po SKU lub nazwie", key="search_query", placeholder="np. H7, filtr, MOT-")
    with f2:
        cats = ["Wszystkie"] + sorted(items_df["kategoria"].unique().tolist())
        cat_sel = st.selectbox("Kategoria", cats, key="filter_cat")
    with f3:
        st_sel = st.selectbox("Status", ["Wszystkie", "OK", "NISKI", "BRAK"], key="filter_status")

    view = items_df.copy()
    if q.strip():
        ql = q.strip().lower()
        view = view[
            view["sku"].str.lower().str.contains(ql, na=False)
            | view["nazwa"].str.lower().str.contains(ql, na=False)
        ]
    if cat_sel != "Wszystkie":
        view = view[view["kategoria"] == cat_sel]
    if st_sel != "Wszystkie":
        view = view[view["status"] == st_sel]

    st.dataframe(
        view[["sku", "nazwa", "kategoria", "jednostka", "stan_aktualny", "min_stan", "ratio_min", "status"]],
        use_container_width=True,
        hide_index=True,
        column_config={
            "sku": "SKU",
            "nazwa": "Nazwa",
            "kategoria": "Kategoria",
            "jednostka": "J.m.",
            "stan_aktualny": st.column_config.NumberColumn("Stan", format="%.2f"),
            "min_stan": st.column_config.NumberColumn("Min. stan", format="%.2f"),
            "ratio_min": st.column_config.ProgressColumn(
                "Pokrycie min_stan",
                min_value=0.0,
                max_value=1.5,
                format="%.2f×",
            ),
            "status": "Status",
        },
    )

    if not items_df.empty:
        st.markdown("#### Pokrycie progu `min_stan` (TOP najniższe)")
        chart_df = items_df.nsmallest(6, "ratio_min")[["sku", "nazwa", "ratio_min"]]
        chart = (
            alt.Chart(chart_df)
            .mark_bar(cornerRadiusTopRight=6, cornerRadiusBottomRight=6)
            .encode(
                x=alt.X("ratio_min:Q", title="Stosunek stan / min_stan"),
                y=alt.Y("sku:N", sort="-x", title="SKU"),
                color=alt.condition(
                    alt.datum.ratio_min <= 0,
                    alt.value("#f43f5e"),
                    alt.condition(
                        alt.datum.ratio_min < 1.0,
                        alt.value("#f59e0b"),
                        alt.value("#10b981"),
                    ),
                ),
                tooltip=["sku", "nazwa", "ratio_min"],
            )
            .properties(height=240)
        )
        st.altair_chart(chart, use_container_width=True)

# --- TAB 3: Historia / Kardex ---
with tab_kardex:
    k_top1, k_top2, k_top3 = st.columns([1.2, 1.2, 1])
    with k_top1:
        sku_filter = st.selectbox("Filtr SKU", ["ALL"] + sku_options)
    with k_top2:
        typ_filter = st.selectbox("Typ operacji", ["ALL", "PZ", "WZ", "KOREKTA", "COFNIĘCIE"])
    with k_top3:
        st.write("")
        if st.button("↩️ Cofnij ostatni ruch", type="secondary", use_container_width=True):
            try:
                rev_id = undo_last_movement()
                st.toast(f"Zaksięgowano ruch kompensujący #{rev_id}.", icon="↩️")
                st.rerun()
            except ValueError as err:
                st.error(str(err))

    mov_df = list_movements(sku=sku_filter, typ_operacji=typ_filter)
    st.dataframe(mov_df, use_container_width=True, hide_index=True)

# --- TAB 4: Zarządzanie SKU ---
with tab_sku:
    s_left, s_right = st.columns(2, gap="large")

    with s_left:
        st.markdown("#### Nowy towar (SKU)")
        with st.form("create_sku_form", clear_on_submit=True):
            new_sku = st.text_input("SKU", placeholder="np. MOT-FLT-02")
            new_name = st.text_input("Nazwa", placeholder="np. Filtr paliwa")
            new_cat = st.text_input("Kategoria", value="Filtry")
            new_jm = st.selectbox("Jednostka miary", ["szt.", "l", "kpl."])
            new_min = st.number_input("Minimalny stan (min_stan)", min_value=0.0, step=1.0, value=5.0)
            new_init = st.number_input("Stan początkowy", min_value=0.0, step=1.0, value=0.0)
            create_btn = st.form_submit_button("Utwórz SKU", use_container_width=True)

        if create_btn:
            try:
                create_item(new_sku, new_name, new_cat, new_jm, new_min, new_init)
                st.toast(f"Dodano SKU {new_sku.upper()}.", icon="✅")
                st.rerun()
            except ValueError as err:
                st.error(str(err))

    with s_right:
        st.markdown("#### Edycja parametrów istniejącego SKU")
        edit_sku = st.selectbox("Wybierz SKU do edycji", options=sku_options, key="edit_sku_sel")
        cur_row = items_df[items_df["sku"] == edit_sku].iloc[0]

        with st.form("edit_sku_form"):
            ed_name = st.text_input("Nazwa", value=str(cur_row["nazwa"]))
            ed_cat = st.text_input("Kategoria", value=str(cur_row["kategoria"]))
            ed_min = st.number_input(
                "Minimalny stan (min_stan)",
                min_value=0.0,
                step=1.0,
                value=float(cur_row["min_stan"]),
            )
            save_btn = st.form_submit_button("Zapisz zmiany", use_container_width=True)

        if save_btn:
            try:
                update_item_meta(edit_sku, ed_name, ed_cat, ed_min)
                st.toast(f"Zaktualizowano {edit_sku}.", icon="💾")
                st.rerun()
            except ValueError as err:
                st.error(str(err))
