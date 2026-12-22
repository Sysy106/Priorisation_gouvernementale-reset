Priorisation & Veille Citoyenne — PND 2026-2030 (Burkina Faso)

Ce projet transforme les publications et commentaires Facebook liés à l'action publique au Burkina Faso en indicateurs de veille et d'orientation pour éclairer la planification du Plan National de Développement (PND) 2026-2030.

Cadrage méthodologique : Cet outil constitue une aide à la veille et à la réflexion (suivi de projets, signaux faibles, communication et sensibilisation), et non un outil automatisé de décision budgétaire.

1. Architecture du projet

Priorisation_gouvernementale-reset/
├── config/
│   └── settings.py                # Configuration chargée depuis l'environnement (.env)
├── data/
│   └── processed/                 # Exports du pipeline (Entropie-TOPSIS, Top 25, tendances)
├── exports_pnd/                   # Grilles d'audit, manifeste SHA-256 et livrables
├── notebooks/
│   └── pipeline_priorisation_pnd-v4.ipynb
├── src/
│   └── ingestion/
│       └── audit_tinto.py         # Audit des écarts de validation experte (OUI / NON)
├── dashboard/
│   └── app.py                     # Interface Streamlit (v5 essentielle en 5 onglets)
├── .env.example                   # Modèle des variables d'environnement (sans secrets)
├── requirements-full.txt          # Versions figées des dépendances Python
└── README.md


2. Prérequis et installation

Sous Windows (PowerShell), depuis la racine du dépôt :

# 1. Créer et activer l'environnement virtuel
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Installer les dépendances figées
pip install -r requirements-full.txt

# 3. Configurer les variables d'environnement
Copy-Item .env.example .env
# -> Éditer .env avec vos identifiants locaux (Apify, MinIO, PostgreSQL)


Sécurité des secrets

Ne jamais committer le fichier .env dans Git.

Vérifier avec git status que .env est bien ignoré (si suivi par erreur : git rm --cached .env).

3. Exécution du pipeline et des audits

A. Pipeline principal (Jupyter)

Ouvrir notebooks/pipeline_priorisation_pnd-v4.ipynb, redémarrer le noyau puis exécuter les cellules dans l'ordre.
Les sorties principales générées dans data/processed/ sont :

priorisation_ea_entropie_topsis.csv / .parquet

priorisation_pnd_top25.csv / .parquet

candidats_ea_complets_referentiel.csv

tendance_top25_mensuel.csv

planification_top25_referentiel.csv

B. Audit de la validation humaine (Tinto)

L'audit compare les scores du système [0, 1] à la colonne de vérification experte (OUI / NON) présente dans exports_pnd/09_evaluation_experte_priorisation.xlsx :

python src\ingestion\audit_tinto.py


Exports générés dans exports_pnd/ :

audit_tinto_par_tranche.csv (taux d'accord par tranche de score)

audit_tinto_desaccords.csv (désaccords critiques pour la discussion)

4. Lancement du dashboard Streamlit (v5)

streamlit run dashboard\app.py


Le dashboard est organisé en 5 onglets alignés sur la logique du mémoire :

Entonnoir & Candidats (63 EA) : vue globale des effets attendus analysés.

Top 25 & Sentiment : croisement du score unique Entropie–TOPSIS (ajusté Empirical Bayes) et du sentiment dominant.

Tendances mensuelles : suivi temporel (YYYY-MM) des volumes et des variations.

Gouvernance & Validation Tinto : rattachement aux projets, ministères pilotes et état de la revue humaine.

Alertes & Veille : signaux non compensatoires (ALERTE_ROUGE, VIGILANCE_ORANGE, VEILLE_VERTE) et pistes d'orientation.

Repli sans PostgreSQL : si la base locale n'est pas démarrée, l'application exploite les fichiers locaux présents dans data/processed/ et exports_pnd/.

5. Reproductibilité

La cellule finale du notebook génère exports_pnd/manifeste_reproductibilite.json contenant la date UTC, la taille et l'empreinte SHA-256 de chaque fichier clé du pipeline.

6. Limites méthodologiques connues (à documenter en soutenance)

Rapprochement guidé par le référentiel : le pipeline s'appuie sur le référentiel des effets attendus du PND 2026-2030 plutôt que sur une découverte thématique entièrement libre « à l'aveugle ».

Précision limitée sur la classe négative : sur l'échantillon annoté, le modèle de sentiment retenu présente une précision de 0,25 sur la classe négative. Les commentaires prédits négatifs doivent être interprétés comme des indices à vérifier (croisés avec la récurrence temporelle et une revue humaine), jamais comme des alertes automatiques brutes.

Représentativité et volume : certains effets attendus reposent sur un faible volume de publications ou de commentaires, ce qui limite la portée des comparaisons mensuelles.

Validation experte à compléter hors Top 25 : un contrôle limité au seul Top 25 ne permet pas de tester l'hypothèse de discrimination entre scores élevés et scores faibles ; l'ajout d'un échantillon témoin hors Top 25 est recommandé pour renforcer l'analyse des écarts.