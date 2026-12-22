\# Priorisation gouvernementale – PND Burkina Faso 2026–2030



\## Présentation du projet



Ce projet s'inscrit dans le cadre d'un travail de recherche de Master consacré à l'exploitation de l'intelligence artificielle et du traitement automatique du langage naturel (TALN) pour l'aide à la décision publique.



Il vise à concevoir un système automatisé de collecte, d'analyse et de priorisation des préoccupations exprimées sur Facebook, afin de faire émerger des thématiques susceptibles d'éclairer les orientations du \*\*Plan national de développement (PND) du Burkina Faso 2026–2030\*\*.



Le dispositif combine des techniques de traitement du langage naturel, d'analyse de sentiment, de représentation sémantique et de scoring multicritère.



\## Objectifs



\- Collecter et structurer des publications et interactions issues de Facebook.

\- Prétraiter les contenus textuels et identifier les publications pertinentes.

\- Analyser les thématiques et les perceptions exprimées.

\- Regrouper les contenus selon leur proximité sémantique.

\- Évaluer et classer les enjeux à partir de critères de priorisation.

\- Produire des résultats exploitables pour l'analyse et l'aide à la décision.

\- Présenter les résultats à travers un tableau de bord interactif.



\## Architecture du projet



```text

Priorisation\_gouvernementale-reset/

│

├── config/                  # Paramètres et configurations

├── dashboard/               # Interface de visualisation

├── models/                  # Configurations et ressources des modèles IA

├── notebooks/               # Notebooks d'expérimentation et d'analyse

├── src/

│   ├── ingestion/            # Collecte des données

│   ├── nlp/                  # Traitement du langage naturel

│   ├── preprocessing/        # Prétraitement des données

│   ├── planning/             # Structuration et planification

│   └── scoring/              # Évaluation et priorisation

│

├── .env.example              # Exemple de configuration

├── .gitignore

├── requirements.txt          # Dépendances Python

└── README.md

```



\## Technologies utilisées



\- \*\*Python\*\* : développement du pipeline de traitement.

\- \*\*Pandas et NumPy\*\* : manipulation et analyse des données.

\- \*\*Scikit-learn\*\* : méthodes d'apprentissage automatique et scoring.

\- \*\*Transformers\*\* : exploitation de modèles de langage préentraînés.

\- \*\*Sentence Transformers\*\* : représentation vectorielle et similarité sémantique.

\- \*\*Apify\*\* : collecte de données.

\- \*\*MinIO\*\* : stockage objet.

\- \*\*PostgreSQL\*\* : stockage et gestion des données.

\- \*\*Jupyter Notebook\*\* : expérimentation et analyse.

\- \*\*Dashboard Python\*\* : visualisation des résultats.



\## Installation



\### 1. Cloner le dépôt



```bash

git clone https://github.com/Sysy106/Priorisation\_gouvernementale-reset.git

cd Priorisation\_gouvernementale-reset

```



\### 2. Créer un environnement virtuel



```bash

python -m venv .venv

```



Sous Windows :



```powershell

.venv\\Scripts\\Activate.ps1

```



\### 3. Installer les dépendances



```bash

python -m pip install --upgrade pip

pip install -r requirements.txt

```



\### 4. Configurer les variables d'environnement



Copier le fichier d'exemple :



```powershell

Copy-Item .env.example .env

```



Renseigner ensuite les paramètres nécessaires dans `.env`, notamment les accès Apify, MinIO et PostgreSQL.



\*\*Ne jamais publier le fichier `.env` ni ses véritables identifiants.\*\*



\## Modèles d'intelligence artificielle



Le projet utilise notamment des ressources associées à :



\- Des modèles d'embeddings multilingues pour la représentation sémantique.

\- Des modèles d'analyse de sentiment.

\- Des ressources complémentaires pour la classification et la priorisation.



Les poids volumineux des modèles ne sont pas hébergés directement dans ce dépôt GitHub. Ils doivent être récupérés et installés séparément selon les modèles et versions utilisés par le pipeline.



\## Données et reproductibilité



Les données brutes collectées, les profils de navigateur, les fichiers intermédiaires et les résultats locaux ne sont pas inclus dans le dépôt.



Cette organisation vise à :



\- protéger les informations sensibles ;

\- éviter la publication de données personnelles ou non autorisées ;

\- réduire la taille du dépôt ;

\- faciliter la reproduction du pipeline à partir de sources de données autorisées.



Les fichiers de configuration et les référentiels nécessaires au projet sont conservés séparément lorsque leur publication est appropriée.



\## Structure scientifique du projet



Le pipeline s'organise autour de plusieurs étapes :



1\. Collecte et ingestion des données.

2\. Nettoyage et prétraitement linguistique.

3\. Détection de la pertinence des publications.

4\. Analyse sémantique et regroupement thématique.

5\. Analyse des sentiments et des interactions.

6\. Calcul des scores et hiérarchisation des enjeux.

7\. Production des résultats et visualisation.



\## Cadre d'utilisation



Ce système constitue un outil expérimental d'aide à l'analyse et à la décision. Les scores et classements produits ne représentent pas, à eux seuls, une décision officielle du Gouvernement du Burkina Faso.



Les résultats doivent être interprétés en tenant compte des limites des données collectées, de leur représentativité et des choix méthodologiques.



\## Auteur et cadre académique



Projet réalisé dans le cadre d'un mémoire de Master portant sur l'utilisation de l'intelligence artificielle pour l'analyse des interactions numériques et la priorisation des enjeux de développement au Burkina Faso.



\*\*Thématique :\*\* Priorisation gouvernementale et PND Burkina Faso 2026–2030.
