# Clash of Clans Upgrade Tracker ⚔️🏰

Application locale développée en **Python** et **SQLite** permettant d'analyser les données d'un village Clash of Clans (jusqu'à l'HDV 18) afin de suivre et planifier les améliorations sans saisie manuelle.

---

### 📂 Structure actuelle du dépôt

```text
CoC-Upgrade-Tracker/
├── backend/
│   └── database.py          # Schéma SQLite et gestion de l'état du village (village_state, éléments, chantiers)
├── scripts/
│   └── fetch_game_data.py   # Extraction, traduction et normalisation automatique des données statiques (HDV 18)
├── data/
│   ├── game_data.json       # Référentiel complet des coûts, durées de base et HDV requis
│   └── id_mapping.json      # Table de correspondance des identifiants internes Clash of Clans
├── tests/
│   └── test_game_data.py    # Tests unitaires (pytest) validant l'intégrité des données générées
├── agent.md                 # Spécifications d'architecture et règles métier du projet
├── .env.example             # Modèle de configuration pour la synchronisation API Supercell
└── requirements.txt         # Dépendances Python
