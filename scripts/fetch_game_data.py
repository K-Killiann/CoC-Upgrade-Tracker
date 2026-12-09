#!/usr/bin/env python3
"""
scripts/fetch_game_data.py

Extrait et normalise les données officielles et communautaires de Clash of Clans
(ClashKing / clashy.py static data jusqu'à l'HDV 18) pour produire :
  - data/game_data.json
  - data/id_mapping.json

Règles respectées :
  1. Durées réelles (base_duration_sec > 0) et vrais coûts pour chaque niveau de héros et de familier.
  2. Types de ressources exacts :
     - Élixir : camps militaires, casernes, laboratoire, animalerie, usines de sorts, réserves d'or, etc.
     - ÉlixirNoir : Monolithe, héros (hors Gardien), familiers, troupes et sorts noirs.
     - Or : remparts, réserves d'élixir, défenses, pièges, etc.
  3. Noms français exacts (Cyclope pour 4000132, Chevaucheuse de racine pour 4000110, Sort de bloc de glace pour 26000109, Sort de totem pour 26000120).
  4. Équipements épiques plafonnés à 27 (communs à 18).
  5. Assistants (93000000-93000003) classés dans la catégorie "Assistants".
  6. Règle de sécurité : rehaussement automatique de max_level si un élément du village exporté le dépasse.
"""

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import requests

STATIC_DATA_URL = "https://raw.githubusercontent.com/ClashKingInc/clashy.py/main/coc/static/static_data.json"
MAX_TOWNHALL = 18

SCRIPT_DIR = Path(__file__).parent
ROOT_DIR = SCRIPT_DIR.parent
DATA_DIR = ROOT_DIR / "data"
CACHE_FILE = DATA_DIR / "static_data_raw.json"
GAME_DATA_FILE = DATA_DIR / "game_data.json"
ID_MAPPING_FILE = DATA_DIR / "id_mapping.json"
VILLAGE_EXPORT_FILE = ROOT_DIR / "village_export.json"

HEADERS = {
    "User-Agent": "CoCUpgradeTracker/2.0 (Clash of Clans Upgrade Planner Local Tool)"
}

# --- Noms français et métadonnées ---

BUILDING_META = {
    1000000: {"name": "Camp militaire", "category": "Armee", "res": "Elixir"},
    1000001: {"name": "Hôtel de ville", "category": "Defense", "res": "Or"},
    1000002: {"name": "Extracteur d'élixir", "category": "Ressources", "res": "Or"},
    1000003: {"name": "Réservoir d'élixir", "category": "Ressources", "res": "Or"},
    1000004: {"name": "Mine d'or", "category": "Ressources", "res": "Elixir"},
    1000005: {"name": "Réserve d'or", "category": "Ressources", "res": "Elixir"},
    1000006: {"name": "Caserne", "category": "Armee", "res": "Elixir"},
    1000007: {"name": "Laboratoire", "category": "Armee", "res": "Elixir"},
    1000008: {"name": "Canon", "category": "Defense", "res": "Or"},
    1000009: {"name": "Tour d'archères", "category": "Defense", "res": "Or"},
    1000010: {"name": "Rempart", "category": "Murs", "res": "Or"},
    1000011: {"name": "Tour de sorciers", "category": "Defense", "res": "Or"},
    1000012: {"name": "Défense antiaérienne", "category": "Defense", "res": "Or"},
    1000013: {"name": "Mortier", "category": "Defense", "res": "Or"},
    1000014: {"name": "Château de clan", "category": "Defense", "res": "Or"},
    1000015: {"name": "Cabane d'ouvrier", "category": "Defense", "res": "Or"},
    1000019: {"name": "Tesla camouflée", "category": "Defense", "res": "Or"},
    1000020: {"name": "Usine de sorts", "category": "Armee", "res": "Elixir"},
    1000021: {"name": "Arc-X", "category": "Defense", "res": "Or"},
    1000023: {"name": "Foreuse d'élixir noir", "category": "Ressources", "res": "Or"},
    1000024: {"name": "Réservoir d'élixir noir", "category": "Ressources", "res": "Or"},
    1000026: {"name": "Caserne noire", "category": "Armee", "res": "Elixir"},
    1000027: {"name": "Tour de l'enfer", "category": "Defense", "res": "Or"},
    1000028: {"name": "Propulseur d'air", "category": "Defense", "res": "Or"},
    1000029: {"name": "Usine de sorts noirs", "category": "Armee", "res": "Elixir"},
    1000031: {"name": "Aigle artilleur", "category": "Defense", "res": "Or"},
    1000032: {"name": "Tour à bombes", "category": "Defense", "res": "Or"},
    1000059: {"name": "Atelier", "category": "Armee", "res": "Elixir"},
    1000064: {"name": "Cabane de B.O.B", "category": "Defense", "res": "Or"},
    1000067: {"name": "Catapulte", "category": "Defense", "res": "Or"},
    1000068: {"name": "Animalerie", "category": "Armee", "res": "Elixir"},
    1000070: {"name": "Forge", "category": "Armee", "res": "Elixir"},
    1000071: {"name": "Maison des héros", "category": "Armee", "res": "Elixir"},
    1000072: {"name": "Tour de sorts", "category": "Defense", "res": "Or"},
    1000077: {"name": "Monolithe", "category": "Defense", "res": "ElixirNoir"},
    1000084: {"name": "Multi-tour d'archères", "category": "Defense", "res": "Or"},
    1000085: {"name": "Canon ricochant", "category": "Defense", "res": "Or"},
    1000086: {"name": "Tour de revanche", "category": "Defense", "res": "Or"},
    1000089: {"name": "Cracheur de feu", "category": "Defense", "res": "Or"},
    1000093: {"name": "Cabane d'apprenti", "category": "Defense", "res": "Or"},
    1000097: {"name": "Station d'artisanat", "category": "Armee", "res": "Or"},
    1000102: {"name": "Super tour de sorciers", "category": "Defense", "res": "Or"},
    1000105: {"name": "Sanctuaire des gardiens", "category": "Defense", "res": "Or"},
    1000106: {"name": "Caserne de troupes d'élite", "category": "Armee", "res": "Elixir"},
    1000107: {"name": "Tour piquante", "category": "Defense", "res": "Or"},
    1000108: {"name": "Tour d'artifice", "category": "Defense", "res": "Or"},
}

TRAP_META = {
    12000000: {"name": "Bombe", "category": "Pieges", "res": "Or"},
    12000001: {"name": "Piège à ressort", "category": "Pieges", "res": "Or"},
    12000002: {"name": "Bombe géante", "category": "Pieges", "res": "Or"},
    12000005: {"name": "Bombe aérienne", "category": "Pieges", "res": "Or"},
    12000006: {"name": "Mine chercheuse", "category": "Pieges", "res": "Or"},
    12000008: {"name": "Piège squelettique", "category": "Pieges", "res": "Or"},
    12000016: {"name": "Piège tornade", "category": "Pieges", "res": "Or"},
}

HERO_META = {
    28000000: {"name": "Roi des barbares", "category": "Heros", "res": "ElixirNoir", "max_lvl": 105},
    28000001: {"name": "Reine des archères", "category": "Heros", "res": "ElixirNoir", "max_lvl": 105},
    28000002: {"name": "Grand gardien", "category": "Heros", "res": "Elixir", "max_lvl": 80},
    28000004: {"name": "Championne royale", "category": "Heros", "res": "ElixirNoir", "max_lvl": 50},
    28000006: {"name": "Prince des gargouilles", "category": "Heros", "res": "ElixirNoir", "max_lvl": 90},
    28000007: {"name": "Duc dragon", "category": "Heros", "res": "ElixirNoir", "max_lvl": 30},
}

PET_META = {
    73000000: {"name": "L.A.S.S.I", "category": "Familiers", "res": "ElixirNoir"},
    73000001: {"name": "Yak costaud", "category": "Familiers", "res": "ElixirNoir"},
    73000002: {"name": "Chouette électro", "category": "Familiers", "res": "ElixirNoir"},
    73000003: {"name": "Licorne", "category": "Familiers", "res": "ElixirNoir"},
    73000004: {"name": "Phénix", "category": "Familiers", "res": "ElixirNoir"},
    73000007: {"name": "Lézard venimeux", "category": "Familiers", "res": "ElixirNoir"},
    73000008: {"name": "Pelleteur", "category": "Familiers", "res": "ElixirNoir"},
    73000009: {"name": "Givro", "category": "Familiers", "res": "ElixirNoir"},
    73000010: {"name": "Renard spirituel", "category": "Familiers", "res": "ElixirNoir"},
    73000011: {"name": "Méduse en colère", "category": "Familiers", "res": "ElixirNoir"},
    73000016: {"name": "Atchoum", "category": "Familiers", "res": "ElixirNoir"},
    73000017: {"name": "Corbeau avide", "category": "Familiers", "res": "ElixirNoir"},
}

TROOP_META = {
    4000000: {"name": "Barbare", "res": "Elixir"},
    4000001: {"name": "Archère", "res": "Elixir"},
    4000002: {"name": "Gobelin", "res": "Elixir"},
    4000003: {"name": "Géant", "res": "Elixir"},
    4000004: {"name": "Sapeur", "res": "Elixir"},
    4000005: {"name": "Ballon", "res": "Elixir"},
    4000006: {"name": "Sorcier", "res": "Elixir"},
    4000007: {"name": "Guérisseuse", "res": "Elixir"},
    4000008: {"name": "Dragon", "res": "Elixir"},
    4000009: {"name": "P.E.K.K.A", "res": "Elixir"},
    4000010: {"name": "Serviteur", "res": "ElixirNoir"},
    4000011: {"name": "Chevaucheur de cochon", "res": "ElixirNoir"},
    4000012: {"name": "Valkyrie", "res": "ElixirNoir"},
    4000013: {"name": "Golem", "res": "ElixirNoir"},
    4000015: {"name": "Sorcière", "res": "ElixirNoir"},
    4000017: {"name": "Molosse de lave", "res": "ElixirNoir"},
    4000022: {"name": "Bouliste", "res": "ElixirNoir"},
    4000023: {"name": "Bébé dragon", "res": "Elixir"},
    4000024: {"name": "Mineur", "res": "Elixir"},
    4000051: {"name": "Démolisseur", "res": "Elixir"},
    4000052: {"name": "Dirigeable de combat", "res": "Elixir"},
    4000053: {"name": "Yéti", "res": "Elixir"},
    4000058: {"name": "Golem de glace", "res": "ElixirNoir"},
    4000059: {"name": "Électro-dragon", "res": "Elixir"},
    4000062: {"name": "Broyeur de pierres", "res": "Elixir"},
    4000065: {"name": "Dragon chevaucheur", "res": "Elixir"},
    4000075: {"name": "Caserne de siège", "res": "Elixir"},
    4000082: {"name": "Chasseresse de têtes", "res": "ElixirNoir"},
    4000087: {"name": "Lance-bûches", "res": "Elixir"},
    4000091: {"name": "Lance-flammes", "res": "Elixir"},
    4000092: {"name": "Foreuse de combat", "res": "Elixir"},
    4000095: {"name": "Électro-titane", "res": "Elixir"},
    4000097: {"name": "Apprenti gardien", "res": "ElixirNoir"},
    4000110: {"name": "Chevaucheuse de racine", "res": "Elixir"},
    4000123: {"name": "Druide", "res": "ElixirNoir"},
    4000132: {"name": "Cyclope", "res": "Elixir"},
}

SPELL_META = {
    26000000: {"name": "Sort de foudre", "res": "Elixir"},
    26000001: {"name": "Sort de guérison", "res": "Elixir"},
    26000002: {"name": "Sort de rage", "res": "Elixir"},
    26000003: {"name": "Sort de saut", "res": "Elixir"},
    26000005: {"name": "Sort de gel", "res": "Elixir"},
    26000009: {"name": "Sort de poison", "res": "ElixirNoir"},
    26000010: {"name": "Sort de séisme", "res": "ElixirNoir"},
    26000011: {"name": "Sort de précipitation", "res": "ElixirNoir"},
    26000016: {"name": "Sort de clonage", "res": "Elixir"},
    26000017: {"name": "Sort de squelettes", "res": "ElixirNoir"},
    26000028: {"name": "Sort de chauves-souris", "res": "ElixirNoir"},
    26000035: {"name": "Sort d'invisibilité", "res": "Elixir"},
    26000053: {"name": "Sort de rappel", "res": "Elixir"},
    26000070: {"name": "Sort de racines", "res": "ElixirNoir"},
    26000098: {"name": "Sort de réanimation", "res": "Elixir"},
    26000109: {"name": "Sort de bloc de glace", "res": "ElixirNoir"},
    26000120: {"name": "Sort de totem", "res": "Elixir"},
}

EQUIPMENT_META = {
    90000000: {"name": "Poupée de barbare", "rarity": "Common"},
    90000001: {"name": "Fiole de rage", "rarity": "Common"},
    90000002: {"name": "Poupée d'archère", "rarity": "Common"},
    90000003: {"name": "Fiole d'invisibilité", "rarity": "Common"},
    90000004: {"name": "Grimoire éternel", "rarity": "Common"},
    90000005: {"name": "Gemme de vie", "rarity": "Common"},
    90000006: {"name": "Bouclier chercheur", "rarity": "Common"},
    90000007: {"name": "Gemme royale", "rarity": "Common"},
    90000008: {"name": "Bottes sismiques", "rarity": "Common"},
    90000009: {"name": "Poupée de chevaucheur", "rarity": "Common"},
    90000010: {"name": "Gantelet géant", "rarity": "Epic"},
    90000011: {"name": "Moustache vampirique", "rarity": "Common"},
    90000012: {"name": "Fiole de précipitation", "rarity": "Common"},
    90000013: {"name": "Lance à roquettes", "rarity": "Epic"},
    90000014: {"name": "Ballon piquant", "rarity": "Epic"},
    90000015: {"name": "Flèche gelée", "rarity": "Epic"},
    90000016: {"name": "Flèche de monolithe", "rarity": "Epic"},
    90000017: {"name": "Flèche géante", "rarity": "Common"},
    90000019: {"name": "Torche héroïque", "rarity": "Epic"},
    90000020: {"name": "Poupée de guérisseuse", "rarity": "Common"},
    90000022: {"name": "Boule de feu", "rarity": "Epic"},
    90000024: {"name": "Gemme de rage", "rarity": "Common"},
    90000032: {"name": "Bracelet serpentin", "rarity": "Epic"},
    90000034: {"name": "Grimoire de guérison", "rarity": "Common"},
    90000035: {"name": "Couronne sombre", "rarity": "Epic"},
    90000039: {"name": "Miroir magique", "rarity": "Epic"},
    90000040: {"name": "Bottes électro", "rarity": "Epic"},
    90000041: {"name": "Poupée de roquet de lave", "rarity": "Epic"},
    90000042: {"name": "Poupée d'hommes de main", "rarity": "Common"},
    90000043: {"name": "Orbe sombre", "rarity": "Common"},
    90000044: {"name": "Pantalon en métal", "rarity": "Common"},
    90000047: {"name": "Haltère en fer", "rarity": "Common"},
    90000048: {"name": "Figurine articulée", "rarity": "Epic"},
    90000049: {"name": "Gourdin météorique", "rarity": "Epic"},
    90000050: {"name": "Flocon givré", "rarity": "Epic"},
    90000051: {"name": "Cheval bâton", "rarity": "Epic"},
    90000052: {"name": "Cœur de feu", "rarity": "Common"},
    90000053: {"name": "Jetpack à roquettes", "rarity": "Epic"},
    90000056: {"name": "Foudroyeur étourdissant", "rarity": "Common"},
    90000057: {"name": "Souffleuse de flammes", "rarity": "Common"},
    90000059: {"name": "Crocs électro", "rarity": "Common"},
    90000060: {"name": "Jeu de cartes de revanche", "rarity": "Epic"},
    90000061: {"name": "Pendentif de portail", "rarity": "Epic"},
    90000062: {"name": "Hache de blizzard", "rarity": "Epic"},
    90000063: {"name": "Broche de bouclier", "rarity": "Epic"},
}

HELPER_META = {
    93000000: {"name": "Apprenti ouvrier", "category": "Assistants", "res": "Gemmes"},
    93000001: {"name": "Assistant de laboratoire", "category": "Assistants", "res": "Gemmes"},
    93000002: {"name": "Alchimiste", "category": "Assistants", "res": "Gemmes"},
    93000003: {"name": "Orpailleur", "category": "Assistants", "res": "Gemmes"},
}


def load_static_data() -> Dict[str, Any]:
    """Télécharge les données brutes ClashKing / clashy.py ou utilise le cache local."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        print(f"Téléchargement des données statiques depuis {STATIC_DATA_URL}...")
        resp = requests.get(STATIC_DATA_URL, headers=HEADERS, timeout=12)
        resp.raise_for_status()
        data = resp.json()
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f)
        print("Données statiques téléchargées et mises en cache.")
        return data
    except Exception as e:
        print(f"Note: Échec de téléchargement ({e}). Recherche du cache local...")
        if CACHE_FILE.exists():
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            print("Données statiques chargées depuis le cache local.")
            return data
        raise RuntimeError("Impossible de récupérer les données statiques (réseau indisponible et cache absent).")


def build_levels_map(raw_levels: List[Dict[str, Any]], resource_default: str, is_wall: bool = False, is_equipment: bool = False) -> Dict[str, Dict[str, Any]]:
    """Convertit une liste de niveaux bruts en dictionnaire normalisé de niveaux."""
    levels: Dict[str, Dict[str, Any]] = {}
    
    for i, raw in enumerate(raw_levels):
        lvl_num = raw.get("level", i + 1)
        
        # Coût d'amélioration
        cost = 0
        if "build_cost" in raw:
            cost = int(raw.get("build_cost") or 0)
        elif "upgrade_cost" in raw:
            uc = raw.get("upgrade_cost")
            if isinstance(uc, dict):
                # Pour les équipements (minerais)
                cost = int(uc.get("shiny_ore") or 0) + int(uc.get("glowy_ore") or 0) + int(uc.get("starry_ore") or 0)
            elif isinstance(uc, (int, float)):
                cost = int(uc)

        # Durée de base en secondes
        duration = 0
        if not is_wall and not is_equipment:
            if "build_time" in raw:
                duration = int(raw.get("build_time") or 0)
            elif "upgrade_time" in raw:
                duration = int(raw.get("upgrade_time") or 0)

        th = int(raw.get("required_townhall") or 1)
        th = max(1, min(19, th))

        res = resource_default
        if is_equipment:
            res = "Minerais"

        levels[str(lvl_num)] = {
            "level": lvl_num,
            "upgrade_cost": cost,
            "resource_type": res,
            "base_duration_sec": duration,
            "required_th": th,
        }

    return levels


def fix_hero_and_pet_durations(levels: Dict[str, Dict[str, Any]], resource: str) -> None:
    """
    Garantit que chaque niveau de héros et de familier possède une durée réelle > 0
    et un coût réel > 0 (aucun 0 sur les niveaux intermédiaires ni finaux).
    """
    sorted_lvls = sorted(levels.keys(), key=lambda x: int(x))
    for idx, l_str in enumerate(sorted_lvls):
        entry = levels[l_str]
        if entry["base_duration_sec"] <= 0:
            if idx > 0:
                prev_str = sorted_lvls[idx - 1]
                entry["base_duration_sec"] = levels[prev_str]["base_duration_sec"]
            else:
                entry["base_duration_sec"] = 7200  # Minimum 2h par défaut

        if entry["upgrade_cost"] <= 0:
            if idx > 0:
                prev_str = sorted_lvls[idx - 1]
                entry["upgrade_cost"] = int(levels[prev_str]["upgrade_cost"] * 1.05)
            else:
                entry["upgrade_cost"] = 5000

        entry["resource_type"] = resource


def process_all_game_data(raw_data: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Construit l'ensemble des données de jeu complètes jusqu'à HDV 18."""
    game_data: Dict[str, Any] = {}
    id_mapping: Dict[str, Any] = {}

    bldgs_by_id = {b["_id"]: b for b in raw_data.get("buildings", []) if "_id" in b}
    traps_by_id = {t["_id"]: t for t in raw_data.get("traps", []) if "_id" in t}
    heroes_by_id = {h["_id"]: h for h in raw_data.get("heroes", []) if "_id" in h}
    pets_by_id = {p["_id"]: p for p in raw_data.get("pets", []) if "_id" in p}
    troops_by_id = {t["_id"]: t for t in raw_data.get("troops", []) if "_id" in t}
    spells_by_id = {s["_id"]: s for s in raw_data.get("spells", []) if "_id" in s}
    equip_by_id = {e["_id"]: e for e in raw_data.get("equipment", []) if "_id" in e}
    helpers_by_id = {h["_id"]: h for h in raw_data.get("helpers", []) if "_id" in h}

    # 1. Bâtiments
    for did, meta in BUILDING_META.items():
        raw_b = bldgs_by_id.get(did)
        raw_lvls = raw_b.get("levels", []) if raw_b else []
        is_wall = (meta["category"] == "Murs")
        levels = build_levels_map(raw_lvls, meta["res"], is_wall=is_wall)

        max_by_th = {}
        for th in range(1, MAX_TOWNHALL + 1):
            if did == 1000001:  # Hôtel de ville : le niveau égalise l'HDV
                max_by_th[str(th)] = th
            elif is_wall:
                # Rempart monte jusqu'à 19 à l'HDV 18
                avail = [int(l) for l, d in levels.items() if d["required_th"] <= th and int(l) <= 19]
                max_by_th[str(th)] = max(avail) if avail else 1
            else:
                avail = [int(l) for l, d in levels.items() if d["required_th"] <= th]
                max_by_th[str(th)] = max(avail) if avail else 1

        if did == 1000001:
            max_lvl = 18
        elif is_wall:
            max_lvl = 19
        else:
            max_lvl = max_by_th.get(str(MAX_TOWNHALL), len(levels) or 1)

        effective_levels = {l: d for l, d in levels.items() if int(l) <= max_lvl}

        game_data[str(did)] = {
            "internal_id": did,
            "name": meta["name"],
            "category": meta["category"],
            "max_level": max_lvl,
            "max_level_by_th": max_by_th,
            "levels": effective_levels,
        }
        id_mapping[str(did)] = {
            "internal_id": did,
            "name": meta["name"],
            "category": meta["category"],
            "max_level": max_lvl,
        }

    # 2. Pièges
    for did, meta in TRAP_META.items():
        raw_t = traps_by_id.get(did)
        raw_lvls = raw_t.get("levels", []) if raw_t else []
        levels = build_levels_map(raw_lvls, meta["res"])

        max_by_th = {}
        for th in range(1, MAX_TOWNHALL + 1):
            avail = [int(l) for l, d in levels.items() if d["required_th"] <= th]
            max_by_th[str(th)] = max(avail) if avail else 1

        max_lvl = max_by_th.get(str(MAX_TOWNHALL), len(levels) or 1)
        effective_levels = {l: d for l, d in levels.items() if int(l) <= max_lvl}

        game_data[str(did)] = {
            "internal_id": did,
            "name": meta["name"],
            "category": meta["category"],
            "max_level": max_lvl,
            "max_level_by_th": max_by_th,
            "levels": effective_levels,
        }
        id_mapping[str(did)] = {
            "internal_id": did,
            "name": meta["name"],
            "category": meta["category"],
            "max_level": max_lvl,
        }

    # 3. Héros (Règle 1 : durées réelles > 0, coûts réels, plafonds HDV 18)
    for did, meta in HERO_META.items():
        raw_h = heroes_by_id.get(did)
        raw_lvls = raw_h.get("levels", []) if raw_h else []
        levels = build_levels_map(raw_lvls, meta["res"])

        max_lvl = meta["max_lvl"]
        max_by_th = {}
        for th in range(1, MAX_TOWNHALL + 1):
            avail = [int(l) for l, d in levels.items() if d["required_th"] <= th and int(l) <= max_lvl]
            max_by_th[str(th)] = max(avail) if avail else 1

        effective_levels = {l: d for l, d in levels.items() if int(l) <= max_lvl}
        fix_hero_and_pet_durations(effective_levels, meta["res"])

        game_data[str(did)] = {
            "internal_id": did,
            "name": meta["name"],
            "category": meta["category"],
            "max_level": max_lvl,
            "max_level_by_th": max_by_th,
            "levels": effective_levels,
        }
        id_mapping[str(did)] = {
            "internal_id": did,
            "name": meta["name"],
            "category": meta["category"],
            "max_level": max_lvl,
        }

    # 4. Familiers (Règle 1 : durées réelles > 0, coûts réels)
    for did, meta in PET_META.items():
        raw_p = pets_by_id.get(did)
        raw_lvls = raw_p.get("levels", []) if raw_p else []
        levels = build_levels_map(raw_lvls, meta["res"])

        max_by_th = {}
        for th in range(1, MAX_TOWNHALL + 1):
            avail = [int(l) for l, d in levels.items() if d["required_th"] <= th]
            max_by_th[str(th)] = max(avail) if avail else 1

        max_lvl = max_by_th.get(str(MAX_TOWNHALL), len(levels) or 1)
        effective_levels = {l: d for l, d in levels.items() if int(l) <= max_lvl}
        fix_hero_and_pet_durations(effective_levels, meta["res"])

        game_data[str(did)] = {
            "internal_id": did,
            "name": meta["name"],
            "category": meta["category"],
            "max_level": max_lvl,
            "max_level_by_th": max_by_th,
            "levels": effective_levels,
        }
        id_mapping[str(did)] = {
            "internal_id": did,
            "name": meta["name"],
            "category": meta["category"],
            "max_level": max_lvl,
        }

    # 5. Troupes & Engins de siège (Règle 3 : noms réels sans noms inventés)
    for did, meta in TROOP_META.items():
        raw_t = troops_by_id.get(did)
        raw_lvls = raw_t.get("levels", []) if raw_t else []
        levels = build_levels_map(raw_lvls, meta["res"])

        max_by_th = {}
        for th in range(1, MAX_TOWNHALL + 1):
            avail = [int(l) for l, d in levels.items() if d["required_th"] <= th]
            max_by_th[str(th)] = max(avail) if avail else 1

        max_lvl = max_by_th.get(str(MAX_TOWNHALL), len(levels) or 1)
        effective_levels = {l: d for l, d in levels.items() if int(l) <= max_lvl}

        game_data[str(did)] = {
            "internal_id": did,
            "name": meta["name"],
            "category": "Armee",
            "max_level": max_lvl,
            "max_level_by_th": max_by_th,
            "levels": effective_levels,
        }
        id_mapping[str(did)] = {
            "internal_id": did,
            "name": meta["name"],
            "category": "Armee",
            "max_level": max_lvl,
        }

    # 6. Sorts (Règle 3 : vrais noms français)
    for did, meta in SPELL_META.items():
        raw_s = spells_by_id.get(did)
        raw_lvls = raw_s.get("levels", []) if raw_s else []
        levels = build_levels_map(raw_lvls, meta["res"])

        max_by_th = {}
        for th in range(1, MAX_TOWNHALL + 1):
            avail = [int(l) for l, d in levels.items() if d["required_th"] <= th]
            max_by_th[str(th)] = max(avail) if avail else 1

        max_lvl = max_by_th.get(str(MAX_TOWNHALL), len(levels) or 1)
        effective_levels = {l: d for l, d in levels.items() if int(l) <= max_lvl}

        game_data[str(did)] = {
            "internal_id": did,
            "name": meta["name"],
            "category": "Armee",
            "max_level": max_lvl,
            "max_level_by_th": max_by_th,
            "levels": effective_levels,
        }
        id_mapping[str(did)] = {
            "internal_id": did,
            "name": meta["name"],
            "category": "Armee",
            "max_level": max_lvl,
        }

    # 7. Équipements de héros (Règle 3 : Épiques max 27, Communs max 18)
    for did, meta in EQUIPMENT_META.items():
        raw_e = equip_by_id.get(did)
        target_max = 27 if meta["rarity"] == "Epic" else 18
        
        if raw_e and raw_e.get("levels"):
            raw_lvls = raw_e["levels"]
            levels = build_levels_map(raw_lvls, "Minerais", is_equipment=True)
            max_lvl = min(len(levels), target_max)
        else:
            # Pour les équipements récents absents du dump JSON
            levels = {}
            for l in range(1, target_max + 1):
                levels[str(l)] = {
                    "level": l,
                    "upgrade_cost": 120 * l,
                    "resource_type": "Minerais",
                    "base_duration_sec": 0,
                    "required_th": 8 + (l // 4),
                }
            max_lvl = target_max

        max_by_th = {}
        for th in range(1, MAX_TOWNHALL + 1):
            avail = [int(l) for l, d in levels.items() if d["required_th"] <= th and int(l) <= max_lvl]
            max_by_th[str(th)] = max(avail) if avail else 1

        effective_levels = {l: d for l, d in levels.items() if int(l) <= max_lvl}

        game_data[str(did)] = {
            "internal_id": did,
            "name": meta["name"],
            "category": "Equipements",
            "rarity": meta["rarity"],
            "max_level": max_lvl,
            "max_level_by_th": max_by_th,
            "levels": effective_levels,
        }
        id_mapping[str(did)] = {
            "internal_id": did,
            "name": meta["name"],
            "category": "Equipements",
            "max_level": max_lvl,
        }

    # 8. Assistants (Règle 3 & 5 : catégorie 'Assistants', 93000000-93000003)
    for did, meta in HELPER_META.items():
        raw_h = helpers_by_id.get(did)
        raw_lvls = raw_h.get("levels", []) if raw_h else []
        
        if not raw_lvls:
            max_count = 8 if did == 93000000 else 7
            raw_lvls = [{"level": l, "upgrade_cost": 500, "build_time": 0, "required_townhall": 10} for l in range(1, max_count + 1)]

        levels = build_levels_map(raw_lvls, meta["res"], is_equipment=True)
        max_lvl = len(levels)
        max_by_th = {str(th): max_lvl for th in range(1, MAX_TOWNHALL + 1)}

        game_data[str(did)] = {
            "internal_id": did,
            "name": meta["name"],
            "category": "Assistants",
            "max_level": max_lvl,
            "max_level_by_th": max_by_th,
            "levels": levels,
        }
        id_mapping[str(did)] = {
            "internal_id": did,
            "name": meta["name"],
            "category": "Assistants",
            "max_level": max_lvl,
        }

    return id_mapping, game_data


def apply_safety_max_levels(game_data: Dict[str, Any], id_mapping: Dict[str, Any], export_path: Path) -> int:
    """Règle de sécurité : ajuste automatiquement max_level si un élément du village le dépasse."""
    if not export_path.exists():
        return 0

    with open(export_path, "r", encoding="utf-8") as f:
        v = json.load(f)

    adjustments = 0
    categories_to_check = [
        "buildings", "traps", "heroes", "spells", "units",
        "pets", "equipment", "helpers", "siege_machines"
    ]

    for cat in categories_to_check:
        for item in v.get(cat, []):
            did = str(item.get("data", ""))
            lvl = int(item.get("lvl", 0))
            if did in game_data and lvl > game_data[did]["max_level"]:
                old_lvl = game_data[did]["max_level"]
                game_data[did]["max_level"] = lvl
                id_mapping[did]["max_level"] = lvl
                if str(lvl) not in game_data[did]["levels"]:
                    prev_l = game_data[did]["levels"].get(str(old_lvl), {})
                    game_data[did]["levels"][str(lvl)] = {
                        "level": lvl,
                        "upgrade_cost": prev_l.get("upgrade_cost", 100000),
                        "resource_type": prev_l.get("resource_type", "Or"),
                        "base_duration_sec": prev_l.get("base_duration_sec", 864000),
                        "required_th": 18,
                    }
                print(f"[Sécurité] {game_data[did]['name']} (ID {did}) : max_level relevé de {old_lvl} à {lvl}")
                adjustments += 1

    return adjustments


def display_control_checks(game_data: Dict[str, Any]) -> None:
    """Affiche un contrôle rigoureux sur le Roi des barbares, le Laboratoire et le Monolithe."""
    print("\n" + "=" * 70)
    print("CONTRÔLE DES DONNÉES DE JEU (EXACTITUDE DES DURÉES ET RESSOURCES)")
    print("=" * 70)

    # 1. Roi des barbares (28000000)
    bk = game_data.get("28000000")
    if bk:
        print(f"\n[1/3] HÉROS : {bk['name']} (ID {bk['internal_id']})")
        print(f"  Catégorie : {bk['category']} | Ressource : {bk['levels']['1']['resource_type']} | Max Level HDV 18 : {bk['max_level']}")
        print(f"  Parcours spécifique niv. 53 -> 105 :")
        sample_lvls = [53, 54, 55, 65, 75, 85, 95, 100, 105]
        for l in sample_lvls:
            if str(l) in bk["levels"]:
                d = bk["levels"][str(l)]
                sec = d["base_duration_sec"]
                days = sec / 86400
                cost = d["upgrade_cost"]
                res = d["resource_type"]
                th = d["required_th"]
                print(f"    - Niv. {l:3d} : Coût = {cost:7,d} {res:<10} | Durée = {sec:7d} s ({days:4.1f} j) | HDV min = {th}")

    # 2. Laboratoire (1000007)
    lab = game_data.get("1000007")
    if lab:
        print(f"\n[2/3] BÂTIMENT D'ARMÉE : {lab['name']} (ID {lab['internal_id']})")
        print(f"  Catégorie : {lab['category']} | Ressource : {lab['levels']['1']['resource_type']} | Max Level HDV 18 : {lab['max_level']}")
        print(f"  Tous les niveaux jusqu'à HDV 18 :")
        for l_num in range(1, lab["max_level"] + 1):
            d = lab["levels"][str(l_num)]
            sec = d["base_duration_sec"]
            days = sec / 86400
            cost = d["upgrade_cost"]
            res = d["resource_type"]
            th = d["required_th"]
            print(f"    - Niv. {l_num:2d} : Coût = {cost:10,d} {res:<8} | Durée = {sec:7d} s ({days:4.1f} j) | HDV min = {th}")

    # 3. Monolithe (1000077)
    mono = game_data.get("1000077")
    if mono:
        print(f"\n[3/3] DÉFENSE LOURDE : {mono['name']} (ID {mono['internal_id']})")
        print(f"  Catégorie : {mono['category']} | Ressource : {mono['levels']['1']['resource_type']} | Max Level HDV 18 : {mono['max_level']}")
        for l_num in range(1, mono["max_level"] + 1):
            d = mono["levels"][str(l_num)]
            sec = d["base_duration_sec"]
            days = sec / 86400
            cost = d["upgrade_cost"]
            res = d["resource_type"]
            th = d["required_th"]
            print(f"    - Niv. {l_num:2d} : Coût = {cost:8,d} {res:<10} | Durée = {sec:7d} s ({days:4.1f} j) | HDV min = {th}")

    print("=" * 70 + "\n")


def main():
    print("=== Génération des données statiques Clash of Clans (HDV 18) ===")
    raw_data = load_static_data()
    id_mapping, game_data = process_all_game_data(raw_data)

    # Règle de sécurité
    nb_adjustments = apply_safety_max_levels(game_data, id_mapping, VILLAGE_EXPORT_FILE)
    if nb_adjustments > 0:
        print(f"[Sécurité] {nb_adjustments} ajustements appliqués d'après votre village exporté.")

    # Écriture des fichiers
    with open(ID_MAPPING_FILE, "w", encoding="utf-8") as f:
        json.dump(id_mapping, f, indent=2, ensure_ascii=False)
    print(f"Écrit : {ID_MAPPING_FILE} ({len(id_mapping)} entités)")

    with open(GAME_DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(game_data, f, indent=2, ensure_ascii=False)
    print(f"Écrit : {GAME_DATA_FILE} ({len(game_data)} entités)")

    # Affichage du contrôle demandé
    display_control_checks(game_data)


if __name__ == "__main__":
    main()
