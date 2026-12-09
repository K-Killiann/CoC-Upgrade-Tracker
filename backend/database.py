"""
backend/database.py - Schéma SQLite et gestion de la base de données.
Tables principales:
- village_state : état général du village importé (HDV, ouvriers, pass or, timestamp)
- village_elements : ensemble des éléments du village (bâtiments, pièges, héros, troupes, sorts, etc.)
- active_upgrades : chantiers / améliorations en cours avec leur temps restant
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "village.db"


def get_db_connection(db_path: Optional[str | Path] = None) -> sqlite3.Connection:
    """Ouvre une connexion SQLite avec row_factory configuré en sqlite3.Row."""
    path = Path(db_path or DEFAULT_DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Optional[str | Path] = None) -> None:
    """Initialise le schéma de la base de données SQLite."""
    conn = get_db_connection(db_path)
    cursor = conn.cursor()

    cursor.executescript(
        """
        -- État général du village importé
        CREATE TABLE IF NOT EXISTS village_state (
            player_tag TEXT PRIMARY KEY,
            town_hall_level INTEGER NOT NULL,
            town_hall_weapon_level INTEGER DEFAULT 0,
            export_timestamp INTEGER,
            builder_count INTEGER DEFAULT 6,
            builder_apprentice_level INTEGER DEFAULT 0,
            gold_pass_discount INTEGER DEFAULT 0,
            raw_export TEXT,
            imported_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        -- Éléments individuels ou groupés du village
        CREATE TABLE IF NOT EXISTS village_elements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_tag TEXT NOT NULL,
            category TEXT NOT NULL, -- Defense, Ressources, Armee, Heros, Pieges, Familiers, Equipements, Murs
            internal_id INTEGER NOT NULL,
            name TEXT,
            current_level INTEGER NOT NULL,
            count INTEGER NOT NULL DEFAULT 1,
            gear_up INTEGER DEFAULT 0,
            weapon_level INTEGER DEFAULT 0,
            raw_metadata TEXT,
            FOREIGN KEY (player_tag) REFERENCES village_state (player_tag) ON DELETE CASCADE
        );

        -- Chantiers et améliorations en cours
        CREATE TABLE IF NOT EXISTS active_upgrades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_tag TEXT NOT NULL,
            category TEXT NOT NULL,
            internal_id INTEGER NOT NULL,
            name TEXT,
            current_level INTEGER NOT NULL,
            target_level INTEGER NOT NULL,
            timer_seconds_remaining INTEGER NOT NULL,
            is_extra INTEGER DEFAULT 0,
            helper_assigned INTEGER DEFAULT 0,
            imported_at TEXT NOT NULL,
            FOREIGN KEY (player_tag) REFERENCES village_state (player_tag) ON DELETE CASCADE
        );

        -- Aides spéciales (Apprenti ouvrier, etc.)
        CREATE TABLE IF NOT EXISTS village_helpers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_tag TEXT NOT NULL,
            internal_id INTEGER NOT NULL,
            level INTEGER NOT NULL,
            helper_cooldown INTEGER DEFAULT 0,
            FOREIGN KEY (player_tag) REFERENCES village_state (player_tag) ON DELETE CASCADE
        );

        -- Index pour requêtes rapides
        CREATE INDEX IF NOT EXISTS idx_elements_tag_cat ON village_elements(player_tag, category);
        CREATE INDEX IF NOT EXISTS idx_elements_tag_id ON village_elements(player_tag, internal_id);
        CREATE INDEX IF NOT EXISTS idx_upgrades_tag ON active_upgrades(player_tag);
        CREATE INDEX IF NOT EXISTS idx_helpers_tag ON village_helpers(player_tag);
        """
    )

    conn.commit()
    conn.close()


def save_village_state(
    player_tag: str,
    town_hall_level: int,
    elements: List[Dict[str, Any]],
    active_upgrades: List[Dict[str, Any]],
    helpers: Optional[List[Dict[str, Any]]] = None,
    town_hall_weapon_level: int = 0,
    export_timestamp: Optional[int] = None,
    builder_count: int = 6,
    builder_apprentice_level: int = 0,
    gold_pass_discount: int = 0,
    raw_export: Optional[Dict[str, Any] | str] = None,
    db_path: Optional[str | Path] = None,
) -> None:
    """Enregistre ou met à jour l'état complet du village et ses chantiers actifs."""
    init_db(db_path)
    conn = get_db_connection(db_path)
    cursor = conn.cursor()
    now_iso = datetime.now(timezone.utc).isoformat()

    raw_export_str = (
        json.dumps(raw_export) if isinstance(raw_export, dict) else raw_export
    )

    try:
        cursor.execute(
            """
            INSERT INTO village_state (
                player_tag, town_hall_level, town_hall_weapon_level,
                export_timestamp, builder_count, builder_apprentice_level,
                gold_pass_discount, raw_export, imported_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(player_tag) DO UPDATE SET
                town_hall_level = excluded.town_hall_level,
                town_hall_weapon_level = excluded.town_hall_weapon_level,
                export_timestamp = excluded.export_timestamp,
                builder_count = excluded.builder_count,
                builder_apprentice_level = excluded.builder_apprentice_level,
                gold_pass_discount = excluded.gold_pass_discount,
                raw_export = excluded.raw_export,
                updated_at = excluded.updated_at;
            """,
            (
                player_tag,
                town_hall_level,
                town_hall_weapon_level,
                export_timestamp,
                builder_count,
                builder_apprentice_level,
                gold_pass_discount,
                raw_export_str,
                now_iso,
                now_iso,
            ),
        )

        cursor.execute("DELETE FROM village_elements WHERE player_tag = ?;", (player_tag,))
        cursor.execute("DELETE FROM active_upgrades WHERE player_tag = ?;", (player_tag,))
        cursor.execute("DELETE FROM village_helpers WHERE player_tag = ?;", (player_tag,))

        for elem in elements:
            raw_meta = elem.get("raw_metadata")
            meta_str = json.dumps(raw_meta) if isinstance(raw_meta, (dict, list)) else raw_meta
            cursor.execute(
                """
                INSERT INTO village_elements (
                    player_tag, category, internal_id, name,
                    current_level, count, gear_up, weapon_level, raw_metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    player_tag,
                    elem.get("category", "Autre"),
                    int(elem["internal_id"]),
                    elem.get("name"),
                    int(elem.get("current_level", elem.get("level", 1))),
                    int(elem.get("count", elem.get("cnt", 1))),
                    int(elem.get("gear_up", 0)),
                    int(elem.get("weapon_level", elem.get("weapon", 0))),
                    meta_str,
                ),
            )

        for upg in active_upgrades:
            cursor.execute(
                """
                INSERT INTO active_upgrades (
                    player_tag, category, internal_id, name,
                    current_level, target_level, timer_seconds_remaining,
                    is_extra, helper_assigned, imported_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    player_tag,
                    upg.get("category", "Autre"),
                    int(upg["internal_id"]),
                    upg.get("name"),
                    int(upg.get("current_level", upg.get("lvl", 0))),
                    int(upg.get("target_level", upg.get("lvl", 0) + 1)),
                    int(upg.get("timer_seconds_remaining", upg.get("timer", 0))),
                    1 if upg.get("is_extra", upg.get("extra", False)) else 0,
                    1 if upg.get("helper_assigned", False) else 0,
                    now_iso,
                ),
            )

        if helpers:
            for h in helpers:
                cursor.execute(
                    """
                    INSERT INTO village_helpers (
                        player_tag, internal_id, level, helper_cooldown
                    ) VALUES (?, ?, ?, ?);
                    """,
                    (
                        player_tag,
                        int(h["internal_id"] if "internal_id" in h else h["data"]),
                        int(h.get("level", h.get("lvl", 1))),
                        int(h.get("helper_cooldown", 0)),
                    ),
                )

        conn.commit()
    finally:
        conn.close()


def get_village_state(player_tag: str, db_path: Optional[str | Path] = None) -> Optional[Dict[str, Any]]:
    """Récupère l'état complet du village pour un player_tag donné."""
    init_db(db_path)
    conn = get_db_connection(db_path)
    cursor = conn.cursor()

    try:
        cursor.execute("SELECT * FROM village_state WHERE player_tag = ?;", (player_tag,))
        info = cursor.fetchone()
        if not info:
            return None

        cursor.execute("SELECT * FROM village_elements WHERE player_tag = ?;", (player_tag,))
        elements = [dict(row) for row in cursor.fetchall()]

        cursor.execute("SELECT * FROM active_upgrades WHERE player_tag = ?;", (player_tag,))
        upgrades = [dict(row) for row in cursor.fetchall()]

        cursor.execute("SELECT * FROM village_helpers WHERE player_tag = ?;", (player_tag,))
        helpers = [dict(row) for row in cursor.fetchall()]

        result = dict(info)
        result["elements"] = elements
        result["active_upgrades"] = upgrades
        result["helpers"] = helpers
        return result
    finally:
        conn.close()
