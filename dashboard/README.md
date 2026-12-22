# Dashboard PND 2026–2030 (Streamlit + Plotly)

## Installation
```bash
pip install -r requirements.txt
```

## Lancement
```bash
streamlit run app.py
```

## Sources de données (ordre de priorité)
1. **PostgreSQL** (`posts_ea_classified` ou `priorisation_pnd_top25`) via la variable d'environnement `DATABASE_URL`.
2. **Parquet** : `data/processed/posts_ea_classified.parquet` ou `data/processed/priorisation_pnd_top25.parquet`.
3. **CSV** : `data/processed/priorisation_pnd_top25.csv`, `tendance_top25_mensuel.csv` ou `fiches_interpretation_top25_detail.csv`.
4. **Mode démo** automatique si aucune source locale/base n'est détectée.
