import random
import pandas as pd


def generuj_towary(seed: int = 42) -> pd.DataFrame:
    """Generuje początkowy stan magazynu z powtarzalnymi wartościami."""
    rng = random.Random(seed)

    # Przykładowe towary (wariant: magazyn części motoryzacyjnych)
    nazwy = [
        "Filtr oleju",
        "Klocki hamulcowe przód",
        "Świeca zapłonowa",
        "Płyn chłodniczy 5L",
        "Żarówka H7",
        "Pasek klinowy",
        "Wycieraczka 600mm",
    ]

    dane = [
        {"nazwa": nazwa, "liczba": rng.randint(2, 25)}
        for nazwa in nazwy
    ]

    return pd.DataFrame(dane, columns=["nazwa", "liczba"])


def przyjecie(df: pd.DataFrame, nazwa: str, n: int) -> pd.DataFrame:
    """Zwiększa stan istniejącego towaru lub dodaje nowy. Zwraca nowy DataFrame."""
    nazwa = nazwa.strip()
    if not nazwa:
        raise ValueError("Nazwa towaru nie może być pusta.")
    if n < 1:
        raise ValueError("Ilość musi być liczbą całkowitą większą lub równą 1.")

    nowy_df = df.copy()
    maska = nowy_df["nazwa"].str.lower() == nazwa.lower()

    if maska.any():
        # Zwiększenie stanu istniejącego towaru (bez przypisań łańcuchowych)
        indeks = nowy_df.index[maska][0]
        nowy_df.loc[indeks, "liczba"] = int(nowy_df.loc[indeks, "liczba"]) + int(n)
    else:
        # Dodanie nowego wiersza przez pd.concat
        nowy_wiersz = pd.DataFrame([{"nazwa": nazwa, "liczba": int(n)}])
        nowy_df = pd.concat([nowy_df, nowy_wiersz], ignore_index=True)

    return nowy_df


def wydanie(df: pd.DataFrame, nazwa: str, n: int) -> pd.DataFrame:
    """Zmniejsza stan towaru. Zgłasza ValueError, gdy brakuje towaru."""
    nazwa = nazwa.strip()
    if not nazwa:
        raise ValueError("Nazwa towaru nie może być pusta.")
    if n < 1:
        raise ValueError("Ilość musi być liczbą całkowitą większą lub równą 1.")

    nowy_df = df.copy()
    maska = nowy_df["nazwa"].str.lower() == nazwa.lower()

    if not maska.any():
        raise ValueError(f"Brak towaru '{nazwa}' w magazynie.")

    indeks = nowy_df.index[maska][0]
    aktualny_stan = int(nowy_df.loc[indeks, "liczba"])

    if aktualny_stan < n:
        raise ValueError(
            f"Za mało towaru '{nowy_df.loc[indeks, 'nazwa']}'. "
            f"Dostępne: {aktualny_stan}, żądano: {n}."
        )

    # Stan może spaść do 0, ale wiersz zostaje w tabeli
    nowy_df.loc[indeks, "liczba"] = aktualny_stan - int(n)
    return nowy_df
