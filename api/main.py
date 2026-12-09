from fastapi import FastAPI, HTTPException
from pathlib import Path
from datetime import date
import sqlite3

app = FastAPI(title="ACC Reality Check API")

DB_PATH = Path(__file__).resolve().parent / "acc.db"

# Support the database in the GitHub repository root
if not DB_PATH.exists():
    DB_PATH = Path(__file__).resolve().parent.parent / "acc.db"


# Connect to SQLite and return JSON-ready results
def query_db(sql, params=()):
    conn = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro", uri=True
    )
    conn.row_factory = sqlite3.Row

    try:
        rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


@app.get("/")
def root():
    return {"message": "ACC Reality Check API"}


@app.get("/health")
def health():
    return {"status": "ok"}


# Assign labels based on record and schedule strength
def classify_team(team):
    schedule = team["avg_opponent_barthag"]

    if schedule is None or team["games_played"] == 0:
        return "Insufficient data"

    if team["losses"] == 0 and schedule < 0.5:
        return "Unbeaten, weaker schedule"

    if team["losses"] == 0:
        return "Unbeaten, stronger schedule"

    if team["win_pct"] >= 75 and schedule < 0.5:
        return "Strong record, weaker schedule"

    if team["win_pct"] >= 75:
        return "Strong record, stronger schedule"

    if schedule >= 0.5:
        return "Challenging schedule"

    return "Mixed results"


# ROUTE 1: All ACC team summaries
@app.get("/teams")
def get_teams():
    teams = query_db("""
        WITH latest AS (
            SELECT *
            FROM ratings
            WHERE snapshot_date = (
                SELECT MAX(snapshot_date)
                FROM ratings
            )
        )
        SELECT
            t.espn_id,
            t.espn_name AS team,
            t.torvik_name,
            COUNT(tg.game_id) AS games_played,
            COALESCE(SUM(tg.is_win), 0) AS wins,
            COUNT(tg.game_id) -
                COALESCE(SUM(tg.is_win), 0) AS losses,
            ROUND(100.0 * AVG(tg.is_win), 2) AS win_pct,
            r.record AS torvik_record,
            r.snapshot_date,
            ROUND(r.eff_margin, 2) AS eff_margin,
            ROUND(AVG(opp_r.barthag), 4)
                AS avg_opponent_barthag,
            COUNT(tg.game_id) - COUNT(opp_r.barthag)
                AS unrated_opponents
        FROM teams t
        LEFT JOIN team_games tg
            ON t.espn_id = tg.team_id
        LEFT JOIN latest r
            ON t.torvik_name = r.torvik_name
        LEFT JOIN teams opp
            ON tg.opponent_id = opp.espn_id
        LEFT JOIN latest opp_r
            ON opp.torvik_name = opp_r.torvik_name
        WHERE t.is_acc = 1
        GROUP BY t.espn_id
        ORDER BY r.eff_margin DESC
    """)

    for team in teams:
        team["record"] = (
            str(team["wins"]) + "-" + str(team["losses"])
        )
        team["label"] = classify_team(team)

    return teams


# Find a team using its ESPN or Torvik name
def find_team(team):
    results = query_db("""
        SELECT espn_id, espn_name, torvik_name, is_acc
        FROM teams
        WHERE LOWER(espn_name) = LOWER(?)
           OR LOWER(torvik_name) = LOWER(?)
           OR espn_id = ?
    """, (team.strip(), team.strip(), team.strip()))

    if not results:
        raise HTTPException(
            status_code=404,
            detail="Team not found"
        )

    return results[0]


# ROUTE 2: Individual team and last five games
@app.get("/teams/{team}")
def team_details(team: str):
    selected = find_team(team)

    summary = next(
        (row for row in get_teams()
         if row["espn_id"] == selected["espn_id"]),
        None
    )

    if summary is None:
        raise HTTPException(
            status_code=404,
            detail="ACC team not found"
        )

    recent_games = query_db("""
        SELECT
            tg.game_date,
            opp.espn_name AS opponent,
            tg.points_scored,
            tg.points_allowed,
            tg.margin,
            tg.is_win
        FROM team_games tg
        JOIN teams opp
            ON tg.opponent_id = opp.espn_id
        JOIN games g
            ON tg.game_id = g.game_id
        WHERE tg.team_id = ?
        ORDER BY tg.game_date DESC,
                 g.utc_timestamp DESC,
                 tg.game_id DESC
        LIMIT 5
    """, (selected["espn_id"],))

    return {
        "summary": summary,
        "last_five_games": recent_games
    }


# ROUTE 3: Games on a specified Eastern date
@app.get("/games")
def get_games(date: date):
    return query_db("""
        SELECT
            g.game_id,
            g.game_date,
            h.espn_name AS home_team,
            a.espn_name AS away_team,
            g.home_score,
            g.away_score,
            g.is_neutral
        FROM games g
        JOIN teams h ON g.home_id = h.espn_id
        JOIN teams a ON g.away_id = a.espn_id
        WHERE g.game_date = ?
        ORDER BY g.utc_timestamp
    """, (date.isoformat(),))


# Retrieve a team's latest Torvik ratings
def current_rating(team):
    selected = find_team(team)

    results = query_db("""
        SELECT
            torvik_name AS team,
            snapshot_date,
            record,
            adjoe,
            adjde,
            eff_margin,
            barthag
        FROM ratings
        WHERE torvik_name = ?
        ORDER BY snapshot_date DESC
        LIMIT 1
    """, (selected["torvik_name"],))

    if not results:
        raise HTTPException(
            status_code=404,
            detail="Team has no Torvik rating"
        )

    return results[0]


# ROUTE 4: Compare two teams
@app.get("/matchup")
def matchup(a: str, b: str):
    team_a = current_rating(a)
    team_b = current_rating(b)

    if team_a["team"] == team_b["team"]:
        raise HTTPException(
            status_code=400,
            detail="Choose two different teams"
        )

    if team_a["barthag"] > team_b["barthag"]:
        favorite = team_a["team"]
    elif team_b["barthag"] > team_a["barthag"]:
        favorite = team_b["team"]
    else:
        favorite = "Tie"

    gap = abs(
        team_a["eff_margin"] - team_b["eff_margin"]
    )

    return {
        "team_a": team_a,
        "team_b": team_b,
        "favorite": favorite,
        "efficiency_margin_gap": round(gap, 2)
    }


# ROUTE 5: ACC player leaders per game
@app.get("/leaders")
def leaders(stat: str = "points"):
    stat = stat.strip().lower()

    allowed = [
        "points",
        "rebounds",
        "assists",
        "steals",
        "blocks"
    ]

    if stat not in allowed:
        raise HTTPException(
            status_code=400,
            detail="Stat must be points, rebounds, assists, steals, or blocks"
        )

    results = query_db("""
        SELECT
            pg.player_name AS player,
            t.espn_name AS team,
            COUNT(DISTINCT pg.game_id) AS games_played,
            AVG(
                CASE ?
                    WHEN 'points' THEN pg.points
                    WHEN 'rebounds' THEN pg.rebounds
                    WHEN 'assists' THEN pg.assists
                    WHEN 'steals' THEN pg.steals
                    WHEN 'blocks' THEN pg.blocks
                END
            ) AS per_game
        FROM player_games pg
        JOIN teams t ON pg.team_id = t.espn_id
        JOIN team_games tg
            ON pg.game_id = tg.game_id
            AND pg.team_id = tg.team_id
        WHERE t.is_acc = 1
        GROUP BY pg.player_id, pg.team_id, pg.player_name
        ORDER BY per_game DESC, pg.player_name
    """, (stat,))

    for rank, player in enumerate(results, start=1):
        player["rank"] = rank
        player["per_game"] = round(player["per_game"], 2)

    return {
        "stat": stat,
        "leaders": results
    }
