import pandas as pd


def load_pnd_64_referentiel(
    excel_path: str = "PND_Burkina_Faso_2026_2030_64_Effets_Officiels_Mots_Cles.xlsx",
) -> pd.DataFrame:
    df = pd.read_excel(excel_path, sheet_name="64 Effets Attendus Officiels", header=3)
    df = df.dropna(subset=["Code EA"]).copy()
    df["Code EA"] = df["Code EA"].astype(str).str.strip()

    df["texte_classification"] = (
        df["Programme Sectoriel"].fillna("").astype(str).str.strip()
        + " | "
        + df["Intitulé Officiel de l'Effet Attendu (EA)"].fillna("").astype(str).str.strip()
        + " | Mots-clés : "
        + df["Mots-clés"].fillna("").astype(str).str.strip()
    )
    return df.reset_index(drop=True)


if __name__ == "__main__":
    ref_df = load_pnd_64_referentiel()
    print(f"Référentiel chargé : {len(ref_df)} effets attendus.")
    print(ref_df[["Code EA", "Intitulé Officiel de l'Effet Attendu (EA)"]].head(5).to_string(index=False))
