import json
import sqlite3
from pathlib import Path
import pytest

DATA_DIR = Path(__file__).parent.parent / "data"

def test_database_schema():
    db_path = DATA_DIR / "village.db"
    assert db_path.exists(), "database file should exist"
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = {r[0] for r in cur.fetchall()}
    assert "village_state" in tables
    assert "active_upgrades" in tables
    assert "village_elements" in tables
    conn.close()

def test_game_data_and_id_mapping_exist_and_non_empty():
    game_data_path = DATA_DIR / "game_data.json"
    id_mapping_path = DATA_DIR / "id_mapping.json"
    assert game_data_path.exists(), "data/game_data.json should exist"
    assert id_mapping_path.exists(), "data/id_mapping.json should exist"

    with open(game_data_path, "r", encoding="utf-8") as f:
        game_data = json.load(f)
    with open(id_mapping_path, "r", encoding="utf-8") as f:
        id_mapping = json.load(f)

    assert len(game_data) > 100
    assert len(id_mapping) > 100
    assert len(game_data) == len(id_mapping)

def test_key_max_levels_up_to_th18():
    game_data_path = DATA_DIR / "game_data.json"
    with open(game_data_path, "r", encoding="utf-8") as f:
        game_data = json.load(f)

    # Town Hall
    th = game_data.get("1000001")
    assert th is not None
    assert th["max_level"] == 18

    # Laboratory
    lab = game_data.get("1000007")
    assert lab is not None
    assert lab["max_level"] == 16
    assert lab["levels"]["1"]["resource_type"] == "Elixir"
    assert lab["levels"]["16"]["resource_type"] == "Elixir"

    # Monolith
    mono = game_data.get("1000077")
    assert mono is not None
    assert mono["max_level"] == 5
    assert mono["levels"]["1"]["resource_type"] == "ElixirNoir"

    # Clan Castle
    cc = game_data.get("1000014")
    assert cc is not None
    assert cc["max_level"] == 14

    # Wall
    wall = game_data.get("1000010")
    assert wall is not None
    assert wall["max_level"] == 19
    assert wall["levels"]["1"]["base_duration_sec"] == 0

    # Heroes
    bk = game_data.get("28000000")
    assert bk is not None
    assert bk["max_level"] == 105
    for l_num in range(1, bk["max_level"] + 1):
        l_str = str(l_num)
        assert bk["levels"][l_str]["base_duration_sec"] > 0, f"BK level {l_str} has duration 0"
        assert bk["levels"][l_str]["upgrade_cost"] > 0, f"BK level {l_str} has cost 0"

    # Grand Warden uses Elixir
    gw = game_data.get("28000002")
    assert gw is not None
    assert gw["levels"]["1"]["resource_type"] == "Elixir"

    # Epic Equipment (Giant Gauntlet) max level 27
    gg = game_data.get("90000010")
    assert gg is not None
    assert gg["max_level"] == 27
    assert gg["rarity"] == "Epic"

    # Helpers category
    for helper_id in ["93000000", "93000001", "93000002", "93000003"]:
        assert helper_id in game_data
        assert game_data[helper_id]["category"] == "Assistants"

def test_village_export_all_ids_covered():
    root = Path(__file__).parent.parent
    export_path = root / "village_export.json"
    id_mapping_path = DATA_DIR / "id_mapping.json"

    with open(export_path, "r", encoding="utf-8") as f:
        v = json.load(f)
    with open(id_mapping_path, "r", encoding="utf-8") as f:
        id_map = json.load(f)

    all_ids = set()
    for key in ["buildings", "traps", "heroes", "spells", "units", "pets", "equipment", "helpers", "siege_machines"]:
        for item in v.get(key, []):
            if "data" in item:
                all_ids.add(str(item["data"]))

    missing = [i for i in all_ids if i not in id_map]
    assert len(missing) == 0, f"Missing IDs from village_export: {missing}"

def test_levels_data_structure():
    game_data_path = DATA_DIR / "game_data.json"
    with open(game_data_path, "r", encoding="utf-8") as f:
        game_data = json.load(f)

    allowed_categories = {"Defense", "Ressources", "Armee", "Heros", "Pieges", "Familiers", "Equipements", "Murs", "Assistants"}

    for did, item in game_data.items():
        assert "name" in item
        assert "category" in item
        assert item["category"] in allowed_categories, f"Invalid category {item['category']} for {item['name']}"
        assert "max_level" in item
        assert "levels" in item
        assert len(item["levels"]) > 0

        # Check level 1 structure
        lvl1 = item["levels"].get("1")
        assert lvl1 is not None, f"Level 1 missing for {item['name']}"
        assert "upgrade_cost" in lvl1
        assert "resource_type" in lvl1
        assert "base_duration_sec" in lvl1
