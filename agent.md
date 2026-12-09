# AGENTS.md — Clash of Clans Upgrade Tracker

## 1. Objectif et stack technique
Application locale de suivi et de planification des améliorations d'un village Clash of Clans, sans saisie manuelle des niveaux ni des statistiques du jeu.
- **Backend :** Python 3.11+, FastAPI, Uvicorn, SQLite (`sqlite3` standard).
- **Frontend :** HTML5, CSS3, JavaScript Vanilla (sans framework externe).
- **Tests :** `pytest`.

## 2. Règles strictes d'architecture
- **Séparation données / état :**
  - `data/game_data.json` et `data/id_mapping.json` contiennent uniquement les données statiques du jeu (coûts, durées de base en secondes, HDV requis, ressource, catégorie).
  - `data/village.db` (SQLite) stocke uniquement l'état importé du joueur (niveau HDV, niveau de chaque bâtiment/piège/héros/troupe/sort/familier/équipement/mur et chantiers actifs).
- **Zéro saisie manuelle :**
  - L'utilisateur importe son village en collant le JSON brut issu de *Paramètres > Plus de paramètres > Exporter* dans Clash of Clans (`POST /api/import-json`).
  - Une synchronisation complémentaire via l'API officielle Supercell (`GET /api/sync-supercell`) met à jour héros, troupes, sorts, familiers et équipements à partir de `COC_API_TOKEN` et `PLAYER_TAG` définis dans `.env`.
  - Le référentiel `data/game_data.json` est généré automatiquement par `scripts/fetch_game_data.py` (parsing des tableaux Wiki / sources communautaires JSON), jamais écrit à la main.
- **Sécurité :** ne jamais coder en dur de token API ni d'adresse IP dans le code source.

## 3. Modèle de données et catégories
Chaque élément améliorable est normalisé avec les champs suivants :
- `internal_id` (int) : identifiant numérique natif du JSON Clash of Clans.
- `name` (str) : nom français de l'élément.
- `category` (str) : strictement parmi `Defense`, `Ressources`, `Armee`, `Heros`, `Pieges`, `Familiers`, `Equipements`, `Murs`.
- `current_level` (int) et `max_level_for_th` (int).
- `base_duration_sec` (int) : durée de base sans bonus (`0` pour les murs).
- `upgrade_cost` (int) et `resource_type` (str : `Or`, `Elixir`, `ElixirNoir`, `Minerais`).

## 4. Règles métier du moteur de calcul (`backend/calculator.py`)
1. **Bonus Pass Or :** appliquer une réduction en pourcentage (`0`, `10`, `15` ou `20 %`) sur la durée de base et sur le coût de chaque amélioration restante.
2. **Apprenti Bâtisseur :** permettre de cibler un bâtiment spécifique et déduire `N` heures par tranche de 24 heures (selon le niveau de l'apprenti, de `1` à `8` heures/jour) jusqu'à achèvement.
3. **Alerte de capacité des réserves :** comparer le coût réduit de chaque amélioration avec la capacité maximale calculée à partir des réserves actuelles du village ; renvoyer un booléen `storage_warning = True` si le coût dépasse le plafond.
4. **Planificateur d'ouvriers :** répartir l'ensemble des améliorations restantes (hors laboratoire, familiers, équipements et murs) sur `5` ou `6` ouvriers disponibles afin d'estimer la date de fin globale et générer une frise chronologique permettant d'éviter les fins de chantier simultanées ou nocturnes (entre `00:00` et `07:30`).
5. **Onglet Murs :** isoler la catégorie `Murs` dans une vue dédiée affichant uniquement le nombre de segments restants par niveau et le coût cumulé en or/élixir.

## 5. Ordre d'exécution imposé à l'agent
1. Initialiser `backend/database.py` et écrire `scripts/fetch_game_data.py` pour produire un échantillon valide de `game_data.json` et `id_mapping.json`.
2. Implémenter `backend/parser.py` et `backend/calculator.py`.
3. Écrire et exécuter `pytest` dans `tests/test_calculator.py` pour valider les calculs de durée, les réductions Pass Or et la répartition sur six ouvriers **avant** de coder le frontend.
4. Exposer les routes dans `backend/main.py` et construire l'interface dans `frontend/`.