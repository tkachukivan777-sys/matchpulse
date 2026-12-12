import os
import sqlite3
from typing import Optional
from fastapi import FastAPI, HTTPException, Query

DB_PATH = os.getenv("DB_PATH", "/app/data/gamesync.db")

app = FastAPI(title="MatchPulse Analytics API", version="1.0.0")


def get_connection() -> sqlite3.Connection:
    if not os.path.exists(DB_PATH):
        raise HTTPException(status_code=500, detail=f"Database file not found at {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@app.get("/api/v1/kpi")
def get_kpi():
    try:
        with get_connection() as conn:
            cur = conn.cursor()
            maps_count = cur.execute("SELECT COUNT(*) FROM maps").fetchone()[0]
            players_count = cur.execute("SELECT COUNT(*) FROM players").fetchone()[0]
            weapons_count = cur.execute("SELECT COUNT(*) FROM weapons").fetchone()[0]
            sessions_count = cur.execute("SELECT COUNT(*) FROM game_sessions").fetchone()[0]

            avg_rating_row = cur.execute("SELECT AVG(cs_rating) FROM players").fetchone()
            avg_cs_rating = round(float(avg_rating_row[0] or 0), 2)

            win_rate_row = cur.execute(
                "SELECT AVG(CAST(is_win AS FLOAT)) * 100 FROM game_sessions"
            ).fetchone()
            win_rate_pct = round(float(win_rate_row[0] or 0), 2)

        return {
            "maps_count": maps_count,
            "players_count": players_count,
            "weapons_count": weapons_count,
            "sessions_count": sessions_count,
            "avg_cs_rating": avg_cs_rating,
            "win_rate_pct": win_rate_pct,
        }
    except HTTPException:
        raise
    except sqlite3.Error as exc:
        raise HTTPException(status_code=500, detail=f"SQLite error: {exc}")


@app.get("/api/v1/maps")
def get_maps(
    min_play_rate: Optional[float] = Query(default=None, ge=0, le=100),
    map_name: Optional[str] = Query(default=None),
):
    query = "SELECT * FROM maps WHERE 1=1"
    params = []

    if min_play_rate is not None:
        query += " AND play_rate_pct >= ?"
        params.append(min_play_rate)

    if map_name:
        query += " AND LOWER(map_name) LIKE LOWER(?)"
        params.append(f"%{map_name.strip()}%")

    query += " ORDER BY play_rate_pct DESC"

    try:
        with get_connection() as conn:
            rows = conn.execute(query, params).fetchall()
            items = [dict(row) for row in rows]
        return {"total_count": len(items), "items": items}
    except sqlite3.Error as exc:
        raise HTTPException(status_code=500, detail=f"SQLite error: {exc}")


@app.get("/api/v1/weapons")
def get_weapons(
    min_hs_pct: Optional[float] = Query(default=None, ge=0, le=100),
    sort_by: str = Query(default="total_kills"),
    limit: int = Query(default=20, ge=1, le=200),
):
    allowed_sort = {
        "total_kills": "total_kills",
        "hs_pct": "hs_pct",
        "kpr": "kpr",
    }
    if sort_by not in allowed_sort:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid sort_by '{sort_by}'. Allowed: {list(allowed_sort.keys())}",
        )

    query = "SELECT * FROM weapons WHERE 1=1"
    params = []

    if min_hs_pct is not None:
        query += " AND hs_pct >= ?"
        params.append(min_hs_pct)

    query += f" ORDER BY {allowed_sort[sort_by]} DESC LIMIT ?"
    params.append(limit)

    try:
        with get_connection() as conn:
            rows = conn.execute(query, params).fetchall()
            items = [dict(row) for row in rows]
        return {"total_count": len(items), "items": items}
    except sqlite3.Error as exc:
        raise HTTPException(status_code=500, detail=f"SQLite error: {exc}")


@app.get("/api/v1/players")
def get_players(
    region: Optional[str] = Query(default=None),
    min_rating: Optional[int] = Query(default=None, ge=0),
    limit: int = Query(default=50, ge=1, le=500),
):
    query = "SELECT * FROM players WHERE 1=1"
    params = []

    if region and region != "All":
        query += " AND region = ?"
        params.append(region)

    if min_rating is not None:
        query += " AND cs_rating >= ?"
        params.append(min_rating)

    query += " ORDER BY cs_rating DESC LIMIT ?"
    params.append(limit)

    try:
        with get_connection() as conn:
            rows = conn.execute(query, params).fetchall()
            items = [dict(row) for row in rows]
        return {"total_count": len(items), "items": items}
    except sqlite3.Error as exc:
        raise HTTPException(status_code=500, detail=f"SQLite error: {exc}")


@app.get("/api/v1/sessions")
def get_sessions(
    map_name: Optional[str] = Query(default=None),
    region: Optional[str] = Query(default=None),
    only_wins: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
):
    query = """
        SELECT
            gs.session_id,
            p.player_name,
            p.region,
            m.map_name,
            w.weapon_name,
            gs.duration_min,
            gs.kills_in_session,
            gs.damage_dealt,
            gs.is_win
        FROM game_sessions gs
        LEFT JOIN players p ON gs.player_id = p.player_id
        LEFT JOIN maps m ON gs.map_id = m.map_id
        LEFT JOIN weapons w ON gs.weapon_id = w.weapon_id
        WHERE 1=1
    """
    params = []

    if map_name and map_name != "All":
        query += " AND m.map_name = ?"
        params.append(map_name)

    if region and region != "All":
        query += " AND p.region = ?"
        params.append(region)

    if only_wins:
        query += " AND gs.is_win = 1"

    query += " ORDER BY gs.session_id DESC LIMIT ?"
    params.append(limit)

    try:
        with get_connection() as conn:
            rows = conn.execute(query, params).fetchall()
            items = [dict(row) for row in rows]
        return {"total_count": len(items), "items": items}
    except sqlite3.Error as exc:
        raise HTTPException(status_code=500, detail=f"SQLite error: {exc}")


@app.get("/api/v1/data-quality")
def get_data_quality():
    issues = []
    try:
        with get_connection() as conn:
            cur = conn.cursor()

            dup_rows = cur.execute(
                """
                SELECT player_name, COUNT(*) AS cnt
                FROM players
                GROUP BY player_name
                HAVING COUNT(*) > 1
                """
            ).fetchall()
            if dup_rows:
                details = ", ".join(f"{r['player_name']} ({r['cnt']})" for r in dup_rows)
                issues.append({
                    "check_name": "duplicate_player_names",
                    "severity": "warning",
                    "affected_count": len(dup_rows),
                    "details": f"Знайдено повторювані нікнейми гравців: {details}",
                })

            bad_duration = cur.execute(
                "SELECT COUNT(*) FROM game_sessions WHERE duration_min <= 0 OR duration_min IS NULL"
            ).fetchone()[0]
            if bad_duration > 0:
                issues.append({
                    "check_name": "invalid_session_duration",
                    "severity": "warning",
                    "affected_count": bad_duration,
                    "details": "Виявлено сесії з некоректною або нульовою тривалістю (duration_min)",
                })

        status = "warnings_found" if issues else "ok"
        return {
            "status": status,
            "total_issues": len(issues),
            "issues": issues,
        }
    except sqlite3.Error as exc:
        raise HTTPException(status_code=500, detail=f"SQLite error: {exc}")