import streamlit as st
from magazyn import generuj_towary, przyjecie, wydanie

st.set_page_config(page_title="Magazyn – Etap 1", layout="centered")
st.title("System zarządzania magazynem")

# Inicjalizacja danych dokładnie raz na sesję użytkownika
if "towary" not in st.session_state:
    st.session_state["towary"] = generuj_towary(seed=42)

# Formularz operacji magazynowych
with st.form("formularz_operacji", clear_on_submit=False):
    towar = st.text_input("Towar", placeholder="np. Filtr oleju")
    ilosc = st.number_input("Ilość", min_value=1, step=1, value=1)
    operacja = st.radio("Operacja", ["Przyjęcie", "Wydanie"], horizontal=True)
    zatwierdz = st.form_submit_button("Wykonaj operację")

if zatwierdz:
    try:
        if operacja == "Przyjęcie":
            st.session_state["towary"] = przyjecie(
                st.session_state["towary"], towar, int(ilosc)
            )
            st.success(f"Przyjęto: {towar.strip()} (+{int(ilosc)} szt.).")
        else:
            st.session_state["towary"] = wydanie(
                st.session_state["towary"], towar, int(ilosc)
            )
            st.success(f"Wydano: {towar.strip()} (-{int(ilosc)} szt.).")
    except ValueError as e:
        st.error(str(e))

# --- Dodatkowa funkcja: filtrowanie po nazwie + podsumowanie niskiego stanu ---
st.subheader("Aktualny stan magazynu")
szukaj = st.text_input("Szukaj towaru", placeholder="Wpisz fragment nazwy...")

df_widok = st.session_state["towary"]
if szukaj.strip():
    df_widok = df_widok[
        df_widok["nazwa"].str.contains(szukaj.strip(), case=False, na=False)
    ]

# Tabela z danymi
st.dataframe(df_widok, use_container_width=True, hide_index=True)

# Szybka metryka: ile pozycji ma stan krytyczny (<= 5 szt.)
niski_stan = int((st.session_state["towary"]["liczba"] <= 5).sum())
st.caption(
    f"Łączna liczba pozycji: {len(st.session_state['towary'])} | "
    f"Pozycje ze stanem ≤ 5 szt.: {niski_stan}"
)
