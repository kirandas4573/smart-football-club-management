import os
import io
import csv
import json
import base64
import sqlite3
from datetime import datetime, date
from typing import Optional

import cv2
import numpy as np
from fastapi import FastAPI, HTTPException, Form, UploadFile, File
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from sklearn.ensemble import RandomForestRegressor
import uvicorn

app = FastAPI(title="Smart Football Club Management System")
DB_NAME = "football_club.db"

# ==========================================
# 1. DATABASE INITIALIZATION & SEEDING
# ==========================================
def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS players (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        jersey_no INTEGER UNIQUE NOT NULL,
        name TEXT NOT NULL,
        position TEXT NOT NULL,
        age INTEGER NOT NULL,
        password TEXT DEFAULT 'player123',
        fitness_status TEXT DEFAULT 'Fit',
        face_encoding TEXT
    )""")

    # Add password column if upgrading from older DB
    try:
        cur.execute("ALTER TABLE players ADD COLUMN password TEXT DEFAULT 'player123'")
    except sqlite3.OperationalError:
        pass

    cur.execute("""
    CREATE TABLE IF NOT EXISTS training_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        session_date TEXT NOT NULL,
        duration_mins INTEGER NOT NULL,
        focus_area TEXT NOT NULL
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        player_id INTEGER NOT NULL,
        session_id INTEGER,
        session_type TEXT NOT NULL,
        att_date TEXT NOT NULL,
        att_time TEXT NOT NULL,
        status TEXT DEFAULT 'Present',
        UNIQUE(player_id, att_date, session_type),
        FOREIGN KEY(player_id) REFERENCES players(id)
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS performance_stats (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        player_id INTEGER NOT NULL,
        match_name TEXT NOT NULL,
        goals INTEGER DEFAULT 0,
        assists INTEGER DEFAULT 0,
        minutes_played INTEGER DEFAULT 90,
        yellow_cards INTEGER DEFAULT 0,
        red_cards INTEGER DEFAULT 0,
        clean_sheet INTEGER DEFAULT 0,
        FOREIGN KEY(player_id) REFERENCES players(id)
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS fitness_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        player_id INTEGER NOT NULL,
        record_date TEXT NOT NULL,
        stamina_score INTEGER NOT NULL,
        sprint_speed REAL NOT NULL,
        injury_type TEXT DEFAULT 'None',
        recovery_status TEXT DEFAULT 'Fit',
        notes TEXT,
        FOREIGN KEY(player_id) REFERENCES players(id)
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS tournaments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        season TEXT NOT NULL
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS tournament_teams (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tournament_id INTEGER NOT NULL,
        team_name TEXT NOT NULL,
        played INTEGER DEFAULT 0,
        won INTEGER DEFAULT 0,
        drawn INTEGER DEFAULT 0,
        lost INTEGER DEFAULT 0,
        gf INTEGER DEFAULT 0,
        ga INTEGER DEFAULT 0,
        points INTEGER DEFAULT 0,
        FOREIGN KEY(tournament_id) REFERENCES tournaments(id)
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS matches (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tournament_id INTEGER NOT NULL,
        team_a TEXT NOT NULL,
        team_b TEXT NOT NULL,
        match_date TEXT NOT NULL,
        score_a INTEGER,
        score_b INTEGER,
        status TEXT DEFAULT 'Scheduled',
        FOREIGN KEY(tournament_id) REFERENCES tournaments(id)
    )""")

    cur.execute("INSERT OR IGNORE INTO users (username, password, role) VALUES ('admin', 'admin123', 'Head Coach')")
    cur.execute("INSERT OR IGNORE INTO users (username, password, role) VALUES ('physio', 'physio123', 'Medical Staff')")

    cur.execute("SELECT COUNT(*) FROM players")
    if cur.fetchone()[0] == 0:
        sample_players = [
            (10, "Arjun Nair", "FWD", 22, "player123", "Fit", None),
            (7, "Rahul Menon", "MID", 21, "player123", "Fit", None),
            (4, "Vishnu Das", "DEF", 23, "player123", "Recovering", None),
            (1, "Kiran Varma", "GK", 22, "player123", "Fit", None),
            (9, "Siddharth K", "FWD", 20, "player123", "Fit", None)
        ]
        cur.executemany(
            "INSERT INTO players (jersey_no, name, position, age, password, fitness_status, face_encoding) VALUES (?, ?, ?, ?, ?, ?, ?)",
            sample_players
        )
        cur.execute("INSERT INTO training_sessions (title, session_date, duration_mins, focus_area) VALUES ('Morning Tactical & Passing', ?, 90, 'Ball Control & Pressing')", (str(date.today()),))
        cur.executemany(
            "INSERT INTO performance_stats (player_id, match_name, goals, assists, minutes_played, yellow_cards, red_cards, clean_sheet) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (1, "Inter-Club Cup QF", 2, 1, 90, 0, 0, 0),
                (1, "Inter-Club Cup SF", 1, 1, 85, 1, 0, 0),
                (2, "Inter-Club Cup QF", 0, 2, 90, 0, 0, 0),
                (3, "Inter-Club Cup QF", 0, 0, 90, 1, 0, 1),
                (4, "Inter-Club Cup QF", 0, 0, 90, 0, 0, 1),
                (5, "Inter-Club Cup SF", 2, 0, 90, 0, 0, 0),
            ]
        )
        cur.executemany(
            "INSERT INTO fitness_records (player_id, record_date, stamina_score, sprint_speed, injury_type, recovery_status, notes) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (1, str(date.today()), 92, 33.4, "None", "Fit", "Peak match readiness"),
                (2, str(date.today()), 89, 31.8, "None", "Fit", "High endurance"),
                (3, str(date.today()), 74, 28.5, "Hamstring Strain", "Recovering", "Light jogging only"),
                (4, str(date.today()), 88, 29.0, "None", "Fit", "Strong reflex metrics"),
                (5, str(date.today()), 90, 34.1, "None", "Fit", "Explosive acceleration"),
            ]
        )
        cur.execute("INSERT INTO tournaments (name, season) VALUES ('Kerala Premier Youth Cup', '2026')")
        t_id = cur.lastrowid
        for t in ["KMM United FC", "Aluva Strikers", "Kochi Rovers", "Thrissur Royals"]:
            cur.execute("INSERT INTO tournament_teams (tournament_id, team_name) VALUES (?, ?)", (t_id, t))
        cur.execute("INSERT INTO matches (tournament_id, team_a, team_b, match_date, score_a, score_b, status) VALUES (?, 'KMM United FC', 'Kochi Rovers', '2026-12-01', 3, 1, 'Completed')", (t_id,))
        cur.execute("INSERT INTO matches (tournament_id, team_a, team_b, match_date, status) VALUES (?, 'KMM United FC', 'Aluva Strikers', ?, 'Scheduled')", (t_id, str(date.today())))

    conn.commit()
    conn.close()

init_db()

# ==========================================
# 2. COMPUTER VISION (FACE EMBEDDING ENGINE)
# ==========================================
face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")

def extract_face_embedding(image_bytes: bytes):
    nparr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img is None:
        return None, "Invalid image frame."

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = cv2.equalizeHist(gray)
    faces = face_cascade.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=(80, 80))

    if len(faces) == 0:
        return None, "No face detected. Ensure good lighting and face the camera directly."

    x, y, w, h = max(faces, key=lambda rect: rect[2] * rect[3])
    face_roi = cv2.resize(gray[y:y+h, x:x+w], (128, 128))

    features = []
    grid_size = 32
    for r in range(0, 128, grid_size):
        for c in range(0, 128, grid_size):
            patch = face_roi[r:r+grid_size, c:c+grid_size]
            hist = cv2.calcHist([patch], [0], None, [32], [0, 256]).flatten()
            features.extend(hist)

    vec = np.array(features, dtype=np.float32)
    norm = np.linalg.norm(vec)
    if norm > 0:
        vec = vec / norm
    return vec.tolist(), "Success"

def cosine_similarity(vec1, vec2):
    a = np.array(vec1, dtype=np.float32)
    b = np.array(vec2, dtype=np.float32)
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    return float(np.dot(a, b) / denom) if denom > 0 else 0.0

# ==========================================
# 3. API ENDPOINTS
# ==========================================

@app.get("/api/public/overview")
def public_overview():
    conn = get_db()
    players = [dict(r) for r in conn.execute(
        "SELECT id, jersey_no, name, position, age, fitness_status FROM players ORDER BY jersey_no"
    ).fetchall()]
    prev_matches = [dict(r) for r in conn.execute(
        """SELECT m.*, t.name as tournament_name FROM matches m
           LEFT JOIN tournaments t ON m.tournament_id = t.id
           WHERE m.status = 'Completed' ORDER BY m.match_date DESC"""
    ).fetchall()]
    upcoming_matches = [dict(r) for r in conn.execute(
        """SELECT m.*, t.name as tournament_name FROM matches m
           LEFT JOIN tournaments t ON m.tournament_id = t.id
           WHERE m.status != 'Completed' ORDER BY m.match_date ASC"""
    ).fetchall()]
    conn.close()
    return {
        "total_players": len(players),
        "players": players,
        "previous_matches": prev_matches,
        "upcoming_matches": upcoming_matches
    }

@app.post("/api/login")
def login(username: str = Form(...), password: str = Form(...)):
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE username=? AND password=?", (username, password)).fetchone()
    conn.close()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid Admin/Coach credentials")
    return {"status": "ok", "username": user["username"], "role": user["role"]}

@app.post("/api/player-login")
def player_login(jersey_no: int = Form(...), password: str = Form(...)):
    conn = get_db()
    player = conn.execute("SELECT * FROM players WHERE jersey_no=? AND password=?", (jersey_no, password)).fetchone()
    conn.close()
    if not player:
        raise HTTPException(status_code=401, detail="Invalid Jersey Number or Password")
    return {"status": "ok", "player_id": player["id"], "jersey_no": player["jersey_no"], "name": player["name"]}

@app.get("/api/players/{player_id}/dashboard")
def get_player_dashboard(player_id: int):
    conn = get_db()
    p = conn.execute("SELECT id, jersey_no, name, position, age, fitness_status FROM players WHERE id=?", (player_id,)).fetchone()
    if not p:
        conn.close()
        raise HTTPException(status_code=404, detail="Player not found")

    total_sessions = max(conn.execute("SELECT COUNT(DISTINCT att_date || session_type) FROM attendance").fetchone()[0], 1)
    present_days = conn.execute("SELECT COUNT(*) FROM attendance WHERE player_id=? AND status='Present'", (player_id,)).fetchone()[0]
    att_pct = round((present_days / total_sessions) * 100, 1)
    att_logs = [dict(r) for r in conn.execute("SELECT session_type, att_date, att_time, status FROM attendance WHERE player_id=? ORDER BY att_date DESC", (player_id,)).fetchall()]

    stats = conn.execute("""
        SELECT COUNT(*) as matches, COALESCE(SUM(goals),0) as goals, COALESCE(SUM(assists),0) as assists,
               COALESCE(SUM(yellow_cards),0) as yellow_cards, COALESCE(SUM(red_cards),0) as red_cards,
               COALESCE(SUM(clean_sheet),0) as clean_sheets
        FROM performance_stats WHERE player_id=?
    """, (player_id,)).fetchone()
    match_history = [dict(r) for r in conn.execute("SELECT * FROM performance_stats WHERE player_id=? ORDER BY id DESC", (player_id,)).fetchall()]

    fitness = [dict(r) for r in conn.execute("SELECT * FROM fitness_records WHERE player_id=? ORDER BY id DESC", (player_id,)).fetchall()]
    latest_fit = fitness[0] if fitness else {"stamina_score": 80, "sprint_speed": 30.0, "injury_type": "None", "recovery_status": p["fitness_status"], "notes": "No recent notes"}

    rating = round(min(max(6.0 + stats["goals"]*1.2 + stats["assists"]*0.9 + stats["clean_sheets"]*1.0 - stats["yellow_cards"]*0.3 - stats["red_cards"]*1.2, 1.0), 10.0), 2)
    conn.close()

    return {
        "player": dict(p),
        "attendance": {"present_days": present_days, "total_sessions": total_sessions, "percentage": att_pct, "logs": att_logs},
        "performance": {
            "matches": stats["matches"], "goals": stats["goals"], "assists": stats["assists"],
            "yellow_cards": stats["yellow_cards"], "red_cards": stats["red_cards"], "clean_sheets": stats["clean_sheets"],
            "rating": rating, "history": match_history
        },
        "fitness": {"latest": latest_fit, "history": fitness}
    }

@app.get("/api/players")
def list_players():
    conn = get_db()
    rows = conn.execute("SELECT id, jersey_no, name, position, age, fitness_status, (face_encoding IS NOT NULL) as has_face FROM players ORDER BY jersey_no").fetchall()
    conn.close()
    return [dict(r) for r in rows]

@app.post("/api/players")
async def register_player(
    jersey_no: int = Form(...),
    name: str = Form(...),
    position: str = Form(...),
    age: int = Form(...),
    password: str = Form("player123"),
    face_image: Optional[UploadFile] = File(None)
):
    encoding_json = None
    if face_image and face_image.filename:
        img_bytes = await face_image.read()
        vec, msg = extract_face_embedding(img_bytes)
        if vec is None:
            raise HTTPException(status_code=400, detail=msg)
        encoding_json = json.dumps(vec)

    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO players (jersey_no, name, position, age, password, face_encoding) VALUES (?, ?, ?, ?, ?, ?)",
            (jersey_no, name, position, age, password, encoding_json)
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=400, detail="Jersey number already registered.")
    conn.close()
    return {"status": "ok", "message": f"Player {name} (#{jersey_no}) registered successfully! Login with Jersey #{jersey_no}."}

@app.post("/api/players/{player_id}/enroll-face")
async def update_player_face(player_id: int, face_data_url: str = Form(...)):
    header, encoded = face_data_url.split(",", 1)
    img_bytes = base64.b64decode(encoded)
    vec, msg = extract_face_embedding(img_bytes)
    if vec is None:
        raise HTTPException(status_code=400, detail=msg)

    conn = get_db()
    conn.execute("UPDATE players SET face_encoding=? WHERE id=?", (json.dumps(vec), player_id))
    conn.commit()
    conn.close()
    return {"status": "ok", "message": "Face biometric profile updated."}

@app.post("/api/attendance/scan")
def scan_face_attendance(
    face_data_url: str = Form(...),
    session_type: str = Form("Training"),
    session_id: Optional[int] = Form(None)
):
    header, encoded = face_data_url.split(",", 1)
    img_bytes = base64.b64decode(encoded)
    query_vec, msg = extract_face_embedding(img_bytes)
    if query_vec is None:
        return JSONResponse(status_code=400, content={"status": "error", "message": msg})

    conn = get_db()
    players = conn.execute("SELECT id, jersey_no, name, position, face_encoding FROM players WHERE face_encoding IS NOT NULL").fetchall()
    if not players:
        conn.close()
        return JSONResponse(status_code=400, content={"status": "error", "message": "No enrolled player faces found in database."})

    best_match = None
    best_score = 0.0
    for p in players:
        stored_vec = json.loads(p["face_encoding"])
        score = cosine_similarity(query_vec, stored_vec)
        if score > best_score:
            best_score = score
            best_match = p

    if best_match is None or best_score < 0.88:
        conn.close()
        return JSONResponse(status_code=404, content={"status": "unrecognized", "message": f"Face not recognized (Confidence: {best_score*100:.1f}%)."})

    today_str = str(date.today())
    now_str = datetime.now().strftime("%H:%M:%S")

    try:
        conn.execute(
            "INSERT INTO attendance (player_id, session_id, session_type, att_date, att_time, status) VALUES (?, ?, ?, ?, ?, 'Present')",
            (best_match["id"], session_id, session_type, today_str, now_str)
        )
        conn.commit()
        conn.close()
        return {
            "status": "marked",
            "player": f"#{best_match['jersey_no']} {best_match['name']} ({best_match['position']})",
            "time": f"{today_str} {now_str}",
            "confidence": f"{best_score*100:.1f}%"
        }
    except sqlite3.IntegrityError:
        conn.close()
        return {
            "status": "duplicate",
            "message": f"Duplicate Blocked: #{best_match['jersey_no']} {best_match['name']} is already marked Present for {session_type} today ({today_str})."
        }

@app.get("/api/attendance/report")
def attendance_report(month: Optional[str] = None, att_date: Optional[str] = None):
    conn = get_db()
    query = """
        SELECT a.id, p.jersey_no, p.name, p.position, a.session_type, a.att_date, a.att_time, a.status,
               t.title as session_title, t.duration_mins
        FROM attendance a
        JOIN players p ON a.player_id = p.id
        LEFT JOIN training_sessions t ON a.session_id = t.id
        WHERE 1=1
    """
    params = []
    if att_date:
        query += " AND a.att_date = ?"
        params.append(att_date)
    elif month:
        query += " AND a.att_date LIKE ?"
        params.append(f"{month}%")
    query += " ORDER BY a.att_date DESC, a.att_time DESC"

    logs = [dict(r) for r in conn.execute(query, params).fetchall()]
    total_sessions = max(conn.execute("SELECT COUNT(DISTINCT att_date || session_type) FROM attendance").fetchone()[0], 1)

    players = conn.execute("SELECT id, jersey_no, name, position FROM players ORDER BY jersey_no").fetchall()
    summary = []
    for p in players:
        present_count = conn.execute("SELECT COUNT(*) FROM attendance WHERE player_id=? AND status='Present'", (p["id"],)).fetchone()[0]
        absent_count = max(total_sessions - present_count, 0)
        pct = round((present_count / total_sessions) * 100, 1)
        summary.append({
            "player_id": p["id"],
            "jersey_no": p["jersey_no"],
            "name": p["name"],
            "position": p["position"],
            "present": present_count,
            "absent": absent_count,
            "total": total_sessions,
            "percentage": pct
        })

    conn.close()
    return {"logs": logs, "summary": summary}

@app.get("/api/attendance/export-csv")
def export_attendance_csv():
    conn = get_db()
    rows = conn.execute("""
        SELECT p.jersey_no, p.name, p.position, a.session_type, a.att_date, a.att_time, a.status
        FROM attendance a JOIN players p ON a.player_id = p.id
        ORDER BY a.att_date DESC
    """).fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Jersey No", "Player Name", "Position", "Session Type", "Date", "Time", "Status"])
    for r in rows:
        writer.writerow(list(r))
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=club_attendance_report.csv"}
    )

@app.get("/api/training")
def get_training():
    conn = get_db()
    sessions = [dict(r) for r in conn.execute("""
        SELECT t.*, COUNT(a.id) as attendees
        FROM training_sessions t
        LEFT JOIN attendance a ON a.session_id = t.id
        GROUP BY t.id ORDER BY t.session_date DESC
    """).fetchall()]
    conn.close()
    return sessions

@app.post("/api/training")
def add_training(title: str = Form(...), session_date: str = Form(...), duration_mins: int = Form(...), focus_area: str = Form(...)):
    conn = get_db()
    conn.execute(
        "INSERT INTO training_sessions (title, session_date, duration_mins, focus_area) VALUES (?, ?, ?, ?)",
        (title, session_date, duration_mins, focus_area)
    )
    conn.commit()
    conn.close()
    return {"status": "ok"}

@app.post("/api/performance")
def add_performance(
    player_id: int = Form(...),
    match_name: str = Form(...),
    goals: int = Form(0),
    assists: int = Form(0),
    minutes_played: int = Form(90),
    yellow_cards: int = Form(0),
    red_cards: int = Form(0),
    clean_sheet: int = Form(0)
):
    conn = get_db()
    conn.execute(
        """INSERT INTO performance_stats
           (player_id, match_name, goals, assists, minutes_played, yellow_cards, red_cards, clean_sheet)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (player_id, match_name, goals, assists, minutes_played, yellow_cards, red_cards, clean_sheet)
    )
    conn.commit()
    conn.close()
    return {"status": "ok"}

@app.get("/api/rankings")
def get_rankings():
    conn = get_db()
    rows = conn.execute("""
        SELECT p.id, p.jersey_no, p.name, p.position, p.fitness_status,
               COUNT(s.id) as matches_played,
               COALESCE(SUM(s.goals), 0) as goals,
               COALESCE(SUM(s.assists), 0) as assists,
               COALESCE(SUM(s.yellow_cards), 0) as yellow_cards,
               COALESCE(SUM(s.red_cards), 0) as red_cards,
               COALESCE(SUM(s.clean_sheet), 0) as clean_sheets
        FROM players p
        LEFT JOIN performance_stats s ON p.id = s.player_id
        GROUP BY p.id
    """).fetchall()
    conn.close()

    players_data = []
    for r in rows:
        d = dict(r)
        rating = (
            6.0
            + (d["goals"] * 1.2)
            + (d["assists"] * 0.9)
            + (d["clean_sheets"] * 1.0)
            - (d["yellow_cards"] * 0.3)
            - (d["red_cards"] * 1.2)
        )
        d["overall_score"] = round(min(max(rating, 1.0), 10.0), 2)
        players_data.append(d)

    overall = sorted(players_data, key=lambda x: x["overall_score"], reverse=True)
    top_scorer = max(players_data, key=lambda x: x["goals"], default=None)
    most_assists = max(players_data, key=lambda x: x["assists"], default=None)
    gks = [p for p in players_data if p["position"] == "GK"]
    best_gk = max(gks, key=lambda x: (x["clean_sheets"], x["overall_score"]), default=None)
    defs = [p for p in players_data if p["position"] == "DEF"]
    best_def = max(defs, key=lambda x: (x["clean_sheets"], -x["yellow_cards"], x["overall_score"]), default=None)

    return {
        "leaderboard": overall,
        "awards": {
            "top_scorer": top_scorer,
            "most_assists": most_assists,
            "best_goalkeeper": best_gk,
            "best_defender": best_def
        }
    }

@app.get("/api/fitness")
def get_fitness():
    conn = get_db()
    rows = conn.execute("""
        SELECT f.*, p.jersey_no, p.name, p.position
        FROM fitness_records f JOIN players p ON f.player_id = p.id
        ORDER BY f.record_date DESC, f.id DESC
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]

@app.post("/api/fitness")
def add_fitness(
    player_id: int = Form(...),
    stamina_score: int = Form(...),
    sprint_speed: float = Form(...),
    injury_type: str = Form("None"),
    recovery_status: str = Form("Fit"),
    notes: str = Form("")
):
    conn = get_db()
    conn.execute(
        """INSERT INTO fitness_records
           (player_id, record_date, stamina_score, sprint_speed, injury_type, recovery_status, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (player_id, str(date.today()), stamina_score, sprint_speed, injury_type, recovery_status, notes)
    )
    conn.execute("UPDATE players SET fitness_status=? WHERE id=?", (recovery_status, player_id))
    conn.commit()
    conn.close()
    return {"status": "ok"}

@app.get("/api/tournaments")
def get_tournaments():
    conn = get_db()
    tournaments = [dict(r) for r in conn.execute("SELECT * FROM tournaments").fetchall()]
    for t in tournaments:
        t["teams"] = [dict(r) for r in conn.execute("""
            SELECT *, (gf - ga) as gd FROM tournament_teams
            WHERE tournament_id=? ORDER BY points DESC, gd DESC, gf DESC
        """, (t["id"],)).fetchall()]
        t["matches"] = [dict(r) for r in conn.execute("SELECT * FROM matches WHERE tournament_id=? ORDER BY match_date", (t["id"],)).fetchall()]
    conn.close()
    return tournaments

@app.post("/api/tournaments")
def create_tournament(name: str = Form(...), season: str = Form(...)):
    conn = get_db()
    conn.execute("INSERT INTO tournaments (name, season) VALUES (?, ?)", (name, season))
    conn.commit()
    conn.close()
    return {"status": "ok"}

@app.post("/api/tournaments/{tid}/teams")
def register_team(tid: int, team_name: str = Form(...)):
    conn = get_db()
    conn.execute("INSERT INTO tournament_teams (tournament_id, team_name) VALUES (?, ?)", (tid, team_name))
    conn.commit()
    conn.close()
    return {"status": "ok"}

@app.post("/api/tournaments/{tid}/matches")
def schedule_match(tid: int, team_a: str = Form(...), team_b: str = Form(...), match_date: str = Form(...)):
    conn = get_db()
    conn.execute("INSERT INTO matches (tournament_id, team_a, team_b, match_date) VALUES (?, ?, ?, ?)", (tid, team_a, team_b, match_date))
    conn.commit()
    conn.close()
    return {"status": "ok"}

@app.post("/api/matches/{mid}/result")
def update_match_result(mid: int, score_a: int = Form(...), score_b: int = Form(...)):
    conn = get_db()
    match = conn.execute("SELECT * FROM matches WHERE id=?", (mid,)).fetchone()
    if not match or match["status"] == "Completed":
        conn.close()
        raise HTTPException(status_code=400, detail="Match not found or already completed.")

    tid = match["tournament_id"]
    ta, tb = match["team_a"], match["team_b"]
    conn.execute("UPDATE matches SET score_a=?, score_b=?, status='Completed' WHERE id=?", (score_a, score_b, mid))

    pts_a = 3 if score_a > score_b else (1 if score_a == score_b else 0)
    pts_b = 3 if score_b > score_a else (1 if score_a == score_b else 0)

    conn.execute("""
        UPDATE tournament_teams
        SET played = played + 1, won = won + ?, drawn = drawn + ?, lost = lost + ?, gf = gf + ?, ga = ga + ?, points = points + ?
        WHERE tournament_id=? AND team_name=?
    """, (1 if score_a > score_b else 0, 1 if score_a == score_b else 0, 1 if score_a < score_b else 0, score_a, score_b, pts_a, tid, ta))

    conn.execute("""
        UPDATE tournament_teams
        SET played = played + 1, won = won + ?, drawn = drawn + ?, lost = lost + ?, gf = gf + ?, ga = ga + ?, points = points + ?
        WHERE tournament_id=? AND team_name=?
    """, (1 if score_b > score_a else 0, 1 if score_a == score_b else 0, 1 if score_b < score_a else 0, score_b, score_a, pts_b, tid, tb))

    conn.commit()
    conn.close()
    return {"status": "ok"}

@app.get("/api/ai-predictions")
def predict_player_performance():
    X_train = np.array([
        [95, 34.0, 100, 1.5, 0.8],
        [90, 33.0, 95,  1.0, 0.5],
        [85, 31.0, 90,  0.5, 0.7],
        [80, 30.0, 80,  0.2, 0.3],
        [70, 28.0, 60,  0.0, 0.1],
        [60, 26.0, 40,  0.0, 0.0],
        [92, 33.5, 92,  1.2, 0.6],
        [75, 29.0, 75,  0.3, 0.2],
    ])
    y_train = np.array([9.4, 8.7, 8.1, 7.2, 6.1, 5.0, 9.0, 6.8])

    model = RandomForestRegressor(n_estimators=50, random_state=42)
    model.fit(X_train, y_train)

    conn = get_db()
    total_sessions = max(conn.execute("SELECT COUNT(DISTINCT att_date || session_type) FROM attendance").fetchone()[0], 1)
    players = conn.execute("SELECT * FROM players ORDER BY jersey_no").fetchall()

    predictions = []
    for p in players:
        att_cnt = conn.execute("SELECT COUNT(*) FROM attendance WHERE player_id=? AND status='Present'", (p["id"],)).fetchone()[0]
        att_pct = (att_cnt / total_sessions) * 100

        stats = conn.execute("SELECT COUNT(*) as m, COALESCE(SUM(goals),0) as g, COALESCE(SUM(assists),0) as a FROM performance_stats WHERE player_id=?", (p["id"],)).fetchone()
        matches = max(stats["m"], 1)
        g_avg = stats["g"] / matches
        a_avg = stats["a"] / matches

        fit = conn.execute("SELECT stamina_score, sprint_speed, recovery_status FROM fitness_records WHERE player_id=? ORDER BY id DESC LIMIT 1", (p["id"],)).fetchone()
        stamina = fit["stamina_score"] if fit else 80
        speed = fit["sprint_speed"] if fit else 30.0
        status = fit["recovery_status"] if fit else p["fitness_status"]

        pred_rating = float(model.predict([[stamina, speed, att_pct, g_avg, a_avg]])[0])
        if status == "Injured":
            pred_rating *= 0.4
        elif status == "Recovering":
            pred_rating *= 0.75

        goal_contrib_prob = min(round((pred_rating / 10.0) * 78 + (g_avg + a_avg) * 15, 1), 96.0)
        injury_risk = "High" if (stamina < 75 or status != "Fit") else ("Moderate" if att_pct < 60 else "Low")

        predictions.append({
            "jersey_no": p["jersey_no"],
            "name": p["name"],
            "position": p["position"],
            "fitness_status": status,
            "attendance_pct": round(att_pct, 1),
            "predicted_match_rating": round(pred_rating, 2),
            "goal_assist_probability": goal_contrib_prob,
            "injury_risk": injury_risk
        })

    conn.close()
    return sorted(predictions, key=lambda x: x["predicted_match_rating"], reverse=True)

# ==========================================
# 4. INTEGRATED FRONTEND (PUBLIC HOME + 3-DOT MENU + PORTALS)
# ==========================================
HTML_PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Smart Football Club Management System</title>
<style>
  :root {
    --bg: #0f172a; --card: #1e293b; --accent: #10b981; --accent-hover: #059669;
    --text: #f8fafc; --muted: #94a3b8; --border: #334155; --danger: #ef4444; --warn: #f59e0b;
  }
  * { box-sizing: border-box; font-family: 'Segoe UI', system-ui, sans-serif; }
  body { margin: 0; background: var(--bg); color: var(--text); }
  header { background: #020617; padding: 14px 24px; display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border); position: sticky; top: 0; z-index: 100; }
  header h1 { margin: 0; font-size: 1.2rem; color: var(--accent); cursor: pointer; }
  .menu-wrapper { position: relative; display: flex; align-items: center; gap: 12px; }
  .three-dots-btn {
    background: #1e293b; color: var(--text); border: 1px solid var(--border);
    width: 40px; height: 40px; border-radius: 50%; font-size: 1.4rem;
    cursor: pointer; display: flex; align-items: center; justify-content: center;
  }
  .three-dots-btn:hover { border-color: var(--accent); color: var(--accent); }
  .dropdown-menu {
    display: none; position: absolute; right: 0; top: 48px; width: 230px;
    background: #1e293b; border: 1px solid var(--border); border-radius: 10px;
    box-shadow: 0 10px 25px rgba(0,0,0,0.6); overflow: hidden; z-index: 200;
  }
  .dropdown-menu.show { display: block; }
  .dropdown-menu button {
    width: 100%; background: transparent; color: var(--text); border: none;
    padding: 12px 16px; text-align: left; font-size: 0.92rem; cursor: pointer;
    border-bottom: 1px solid var(--border); display: flex; align-items: center; gap: 8px;
  }
  .dropdown-menu button:last-child { border-bottom: none; }
  .dropdown-menu button:hover { background: var(--accent); color: #020617; font-weight: 600; }

  nav.admin-nav { display: flex; gap: 8px; flex-wrap: wrap; background: #1e293b; padding: 10px 24px; border-bottom: 1px solid var(--border); }
  nav.admin-nav button { background: transparent; color: var(--text); border: 1px solid var(--border); padding: 8px 14px; border-radius: 6px; cursor: pointer; font-weight: 600; }
  nav.admin-nav button.active, nav.admin-nav button:hover { background: var(--accent); color: #020617; border-color: var(--accent); }

  .container { max-width: 1200px; margin: 24px auto; padding: 0 16px; }
  .view-portal { display: none; }
  .view-portal.active { display: block; }
  .section { display: none; }
  .section.active { display: block; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; margin-bottom: 20px; }
  .card { background: var(--card); padding: 18px; border-radius: 10px; border: 1px solid var(--border); }
  .card h3 { margin-top: 0; color: var(--accent); font-size: 1.05rem; }
  .stat-big { font-size: 2.2rem; font-weight: 800; color: #fff; margin: 6px 0; }
  input, select, button.btn { width: 100%; padding: 9px 12px; margin: 6px 0 12px; border-radius: 6px; border: 1px solid var(--border); background: #0f172a; color: var(--text); }
  button.btn { background: var(--accent); color: #020617; font-weight: bold; border: none; cursor: pointer; }
  button.btn:hover { background: var(--accent-hover); }
  table { width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 0.9rem; }
  th, td { padding: 10px; text-align: left; border-bottom: 1px solid var(--border); }
  th { background: #0f172a; color: var(--accent); }
  .badge { padding: 3px 9px; border-radius: 12px; font-size: 0.78rem; font-weight: bold; }
  .fit { background: #065f46; color: #6ee7b7; }
  .rec { background: #78350f; color: #fcd34d; }
  .inj { background: #7f1d1d; color: #fca5a5; }
  .match-box { background: #0f172a; border: 1px solid var(--border); border-radius: 8px; padding: 12px; margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; }
  video, canvas { width: 100%; max-width: 420px; border-radius: 8px; border: 2px solid var(--accent); background: #000; }
  .modal-overlay { display: none; position: fixed; inset: 0; background: rgba(2,6,23,0.92); align-items: center; justify-content: center; z-index: 500; }
  .modal-overlay.show { display: flex; }
</style>
</head>
<body>

<header>
  <h1 onclick="switchPortal('publicPortal')">⚽ SMART FOOTBALL CLUB</h1>
  <div class="menu-wrapper">
    <span id="activeUserLabel" class="badge fit">Club Overview</span>
    <button class="three-dots-btn" onclick="toggleMenu()" title="Menu">⋮</button>
    <div id="sideDropdown" class="dropdown-menu">
      <button onclick="switchPortal('publicPortal')">🏠 Home (Matches & Squad)</button>
      <button onclick="openModal('adminLoginModal')">🛡️ Admin / Coach Login</button>
      <button onclick="switchPortal('publicPlayersView')">👥 All Players List</button>
      <button onclick="openModal('playerLoginModal')">🏃 Player Login</button>
      <button onclick="openModal('newPlayerModal')">➕ New Player Registration</button>
    </div>
  </div>
</header>

<!-- ==================== MODALS ==================== -->
<div id="adminLoginModal" class="modal-overlay">
  <div class="card" style="width: 360px;">
    <h3>🛡️ Admin / Coach Login</h3>
    <input id="adminUser" placeholder="Username (admin)" value="admin">
    <input id="adminPass" type="password" placeholder="Password (admin123)" value="admin123">
    <button class="btn" onclick="doAdminLogin()">Login as Coach / Admin</button>
    <button class="btn" style="background:#334155; color:#fff;" onclick="closeModals()">Cancel</button>
    <div id="adminLoginErr" style="color:var(--danger); font-size:0.85rem;"></div>
  </div>
</div>

<div id="playerLoginModal" class="modal-overlay">
  <div class="card" style="width: 360px;">
    <h3>🏃 Player Portal Login</h3>
    <p style="color:var(--muted); font-size:0.82rem;">Enter your Jersey Number and Password (default: player123)</p>
    <input type="number" id="pLoginJersey" placeholder="Jersey Number (e.g., 10)">
    <input type="password" id="pLoginPass" placeholder="Password" value="player123">
    <button class="btn" onclick="doPlayerLogin()">View My Stats & Attendance</button>
    <button class="btn" style="background:#334155; color:#fff;" onclick="closeModals()">Cancel</button>
    <div id="playerLoginErr" style="color:var(--danger); font-size:0.85rem;"></div>
  </div>
</div>

<div id="newPlayerModal" class="modal-overlay">
  <div class="card" style="width: 380px;">
    <h3>➕ New Player Registration</h3>
    <input type="number" id="regNewJersey" placeholder="Jersey Number">
    <input id="regNewName" placeholder="Player Full Name">
    <select id="regNewPos">
      <option value="FWD">Forward (FWD)</option>
      <option value="MID">Midfielder (MID)</option>
      <option value="DEF">Defender (DEF)</option>
      <option value="GK">Goalkeeper (GK)</option>
    </select>
    <input type="number" id="regNewAge" placeholder="Age" value="21">
    <input type="password" id="regNewPass" placeholder="Create Login Password" value="player123">
    <button class="btn" onclick="registerNewPlayer()">Register Player</button>
    <button class="btn" style="background:#334155; color:#fff;" onclick="closeModals()">Close</button>
    <div id="regNewMsg" style="margin-top:8px; font-size:0.85rem; color:var(--accent);"></div>
  </div>
</div>

<!-- ==================== 1. PUBLIC HOME PORTAL (FIRST SCREEN) ==================== -->
<div id="publicPortal" class="view-portal active">
  <div class="container">
    <!-- Top Summary Cards -->
    <div class="grid">
      <div class="card">
        <h3>👥 Total Squad Players</h3>
        <div class="stat-big" id="pubTotalPlayers">0</div>
        <div style="color:var(--muted); font-size:0.85rem;">Active Registered Footballers</div>
      </div>
      <div class="card">
        <h3>🏁 Previous Matches</h3>
        <div class="stat-big" id="pubPrevCount">0</div>
        <div style="color:var(--muted); font-size:0.85rem;">Completed Fixtures</div>
      </div>
      <div class="card">
        <h3>📅 Upcoming Matches</h3>
        <div class="stat-big" id="pubUpCount">0</div>
        <div style="color:var(--muted); font-size:0.85rem;">Scheduled Fixtures</div>
      </div>
    </div>

    <!-- Previous & Upcoming Matches Side-by-Side -->
    <div class="grid">
      <div class="card">
        <h3>🏆 Previous Match Results</h3>
        <div id="pubPrevMatchesList"><p style="color:var(--muted);">Loading...</p></div>
      </div>
      <div class="card">
        <h3>⏳ Upcoming Matches</h3>
        <div id="pubUpMatchesList"><p style="color:var(--muted);">Loading...</p></div>
      </div>
    </div>

    <!-- Squad Roster (Players Names & Details) -->
    <div class="card">
      <h3>📋 Club Players Roster (Names & Positions)</h3>
      <table>
        <thead><tr><th>Jersey #</th><th>Player Name</th><th>Position</th><th>Age</th><th>Fitness Status</th></tr></thead>
        <tbody id="pubPlayersTable"></tbody>
      </table>
    </div>
  </div>
</div>

<!-- ==================== 2. PLAYER PERSONAL DASHBOARD ==================== -->
<div id="playerPortal" class="view-portal">
  <div class="container">
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:16px;">
      <h2 id="pDashHeader" style="margin:0; color:var(--accent);">Player Dashboard</h2>
      <button class="btn" style="width:auto; background:#334155; color:#fff;" onclick="switchPortal('publicPortal')">Logout</button>
    </div>

    <div class="grid">
      <div class="card">
        <h3>📅 Days Attended (Attendance)</h3>
        <div class="stat-big" id="pDashAttDays">0 / 0</div>
        <div id="pDashAttPct" class="badge fit">0%</div>
      </div>
      <div class="card">
        <h3>🏥 Current Fitness & Injury Status</h3>
        <div class="stat-big" id="pDashFitStatus">Fit</div>
        <div id="pDashFitDetail" style="color:var(--muted); font-size:0.85rem;">Stamina & Sprint</div>
      </div>
      <div class="card">
        <h3>⚽ Match Performance & Rating</h3>
        <div class="stat-big" id="pDashRating">0.0 / 10</div>
        <div id="pDashGoalsAssists" style="color:var(--muted); font-size:0.85rem;">Goals & Assists</div>
      </div>
    </div>

    <div class="grid">
      <div class="card">
        <h3>Match Performance History</h3>
        <table>
          <thead><tr><th>Match</th><th>Goals</th><th>Assists</th><th>Cards (Y/R)</th><th>Clean Sheet</th></tr></thead>
          <tbody id="pDashMatchBody"></tbody>
        </table>
      </div>
      <div class="card">
        <h3>Recent Attendance Log</h3>
        <table>
          <thead><tr><th>Session</th><th>Date</th><th>Time</th><th>Status</th></tr></thead>
          <tbody id="pDashAttBody"></tbody>
        </table>
      </div>
    </div>
  </div>
</div>

<!-- ==================== 3. ADMIN / COACH PORTAL ==================== -->
<div id="adminPortal" class="view-portal">
  <nav class="admin-nav">
    <button class="active" onclick="showAdminTab('attTab', this)">1. Face Attendance</button>
    <button onclick="showAdminTab('repTab', this)">2. Player Attendance & Status</button>
    <button onclick="showAdminTab('perfTab', this)">3. Performance & Rankings</button>
    <button onclick="showAdminTab('trainTab', this)">4. Training Sessions</button>
    <button onclick="showAdminTab('fitTab', this)">5. Fitness & Injury</button>
    <button onclick="showAdminTab('tourTab', this)">6. Matches & Tournaments</button>
    <button onclick="showAdminTab('aiTab', this)">7. AI Prediction</button>
    <button style="margin-left:auto; background:#7f1d1d;" onclick="switchPortal('publicPortal')">Exit Admin</button>
  </nav>

  <div class="container">
    <!-- 1. FACE RECOGNITION ATTENDANCE -->
    <div id="attTab" class="section active">
      <div class="grid">
        <div class="card">
          <h3>📷 Live Face Recognition Attendance</h3>
          <video id="video" autoplay playsinline></video>
          <canvas id="canvas" style="display:none;"></canvas>
          <label>Session Type</label>
          <select id="attSessionType">
            <option value="Training">Training Session</option>
            <option value="Match">Match Day</option>
          </select>
          <label>Link Training Schedule</label>
          <select id="attSessionId"><option value="">-- General Session --</option></select>
          <button class="btn" onclick="startCamera()">Start Webcam</button>
          <button class="btn" style="background:#38bdf8;" onclick="captureAttendance()">Scan & Mark Attendance</button>
          <div id="scanResult" style="margin-top:10px; font-weight:bold;"></div>
        </div>

        <div class="card">
          <h3>Enroll / Update Player Face Biometrics</h3>
          <p style="color:var(--muted); font-size:0.85rem;">Select a player and capture their face directly from the live webcam.</p>
          <select id="enrollPlayerSelect"></select>
          <button class="btn" onclick="enrollSelectedPlayerFace()">Capture & Save Face Profile</button>
          <div id="enrollResult" style="margin-top:10px; font-weight:bold;"></div>
        </div>
      </div>
    </div>

    <!-- 2. PLAYER ATTENDANCE & INDIVIDUAL TRACKING -->
    <div id="repTab" class="section">
      <div class="card" style="margin-bottom:16px;">
        <h3>🔍 Coach Quick Player Inspector (Attendance, Fitness & Game Form)</h3>
        <div style="display:flex; gap:10px; max-width:500px;">
          <select id="coachInspectPlayer" onchange="inspectPlayerByCoach()"></select>
        </div>
        <div id="coachInspectCard" class="grid" style="margin-top:12px;"></div>
      </div>

      <div class="card">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
          <h3>📊 All Players Attendance Summary (Days Present & Percentage)</h3>
          <a href="/api/attendance/export-csv" class="badge fit" style="text-decoration:none; padding:8px 14px;">⬇ Export CSV</a>
        </div>
        <table>
          <thead><tr><th>Jersey</th><th>Player</th><th>Pos</th><th>Days Present</th><th>Absent</th><th>Total</th><th>Attendance %</th></tr></thead>
          <tbody id="attSummaryBody"></tbody>
        </table>
      </div>
    </div>

    <!-- 3. PERFORMANCE & RANKINGS -->
    <div id="perfTab" class="section">
      <div class="grid" id="awardsGrid"></div>
      <div class="grid">
        <div class="card">
          <h3>Record Match Performance</h3>
          <select id="perfPlayerId"></select>
          <input id="perfMatch" placeholder="Match Name (e.g., District Cup Final)">
          <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px;">
            <input type="number" id="perfGoals" placeholder="Goals" value="0">
            <input type="number" id="perfAssists" placeholder="Assists" value="0">
            <input type="number" id="perfYellow" placeholder="Yellow Cards" value="0">
            <input type="number" id="perfRed" placeholder="Red Cards" value="0">
          </div>
          <select id="perfClean">
            <option value="0">Clean Sheet: No</option>
            <option value="1">Clean Sheet: Yes</option>
          </select>
          <button class="btn" onclick="submitPerformance()">Save Match Stats</button>
        </div>
        <div class="card" style="grid-column: span 2;">
          <h3>🏆 Overall Player Performance Ranking</h3>
          <table>
            <thead><tr><th>Rank</th><th>Player</th><th>Pos</th><th>MP</th><th>Goals</th><th>Assists</th><th>CS</th><th>YC/RC</th><th>Rating</th></tr></thead>
            <tbody id="rankingBody"></tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- 4. TRAINING SESSIONS -->
    <div id="trainTab" class="section">
      <div class="grid">
        <div class="card">
          <h3>Schedule Training Session</h3>
          <input id="trTitle" placeholder="Session Title">
          <input type="date" id="trDate">
          <input type="number" id="trDur" placeholder="Duration (Minutes)" value="90">
          <input id="trFocus" placeholder="Focus Area">
          <button class="btn" onclick="createTraining()">Create Schedule</button>
        </div>
        <div class="card" style="grid-column: span 2;">
          <h3>Training Schedule & Participation</h3>
          <table>
            <thead><tr><th>Title</th><th>Date</th><th>Duration</th><th>Focus</th><th>Attendees</th></tr></thead>
            <tbody id="trainingBody"></tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- 5. FITNESS & INJURY -->
    <div id="fitTab" class="section">
      <div class="grid">
        <div class="card">
          <h3>Log Fitness / Injury Assessment</h3>
          <select id="fitPlayerId"></select>
          <input type="number" id="fitStamina" placeholder="Stamina Score (1-100)" value="88">
          <input type="number" step="0.1" id="fitSpeed" placeholder="Sprint Speed (km/h)" value="31.5">
          <input id="fitInjury" placeholder="Injury Type (or None)" value="None">
          <select id="fitStatus">
            <option value="Fit">Fit</option>
            <option value="Recovering">Recovering</option>
            <option value="Injured">Injured</option>
          </select>
          <input id="fitNotes" placeholder="Medical Notes">
          <button class="btn" onclick="saveFitness()">Update Medical Record</button>
        </div>
        <div class="card" style="grid-column: span 2;">
          <h3>🏥 Squad Fitness & Injury History</h3>
          <table>
            <thead><tr><th>Player</th><th>Date</th><th>Stamina</th><th>Sprint</th><th>Injury</th><th>Status</th><th>Notes</th></tr></thead>
            <tbody id="fitnessBody"></tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- 6. TOURNAMENTS -->
    <div id="tourTab" class="section">
      <div class="grid">
        <div class="card">
          <h3>Create Tournament</h3>
          <input id="tName" placeholder="Tournament Name">
          <input id="tSeason" placeholder="Season (2026)">
          <button class="btn" onclick="createTournament()">Create Tournament</button>
        </div>
        <div class="card">
          <h3>Register Team</h3>
          <select id="regTourId"></select>
          <input id="regTeamName" placeholder="Team Name">
          <button class="btn" onclick="registerTeam()">Add Team</button>
        </div>
        <div class="card">
          <h3>Schedule Match</h3>
          <select id="schTourId"></select>
          <input id="schTeamA" placeholder="Home Team">
          <input id="schTeamB" placeholder="Away Team">
          <input type="date" id="schDate">
          <button class="btn" onclick="scheduleMatch()">Add Fixture</button>
        </div>
      </div>
      <div id="tournamentContainer"></div>
    </div>

    <!-- 7. AI PREDICTION -->
    <div id="aiTab" class="section">
      <div class="card">
        <h3>🤖 AI Match Readiness & Performance Prediction</h3>
        <table>
          <thead><tr><th>Jersey</th><th>Player</th><th>Pos</th><th>Status</th><th>Attendance %</th><th>Predicted Rating</th><th>Goal/Assist Prob.</th><th>Injury Risk</th></tr></thead>
          <tbody id="aiPredBody"></tbody>
        </table>
      </div>
    </div>
  </div>
</div>

<script>
let stream = null;

function toggleMenu() {
  document.getElementById("sideDropdown").classList.toggle("show");
}

window.onclick = function(e) {
  if (!e.target.matches('.three-dots-btn')) {
    document.getElementById("sideDropdown").classList.remove("show");
  }
}

function openModal(id) {
  closeModals();
  document.getElementById(id).classList.add("show");
}

function closeModals() {
  document.querySelectorAll(".modal-overlay").forEach(m => m.classList.remove("show"));
}

function switchPortal(portalId) {
  closeModals();
  if (portalId === 'publicPlayersView') {
    portalId = 'publicPortal';
    setTimeout(() => document.getElementById("pubPlayersTable").scrollIntoView({ behavior: "smooth" }), 100);
  }
  document.querySelectorAll(".view-portal").forEach(p => p.classList.remove("active"));
  document.getElementById(portalId).classList.add("active");
  if (portalId === 'publicPortal') {
    document.getElementById("activeUserLabel").innerText = "Club Overview";
    loadPublicOverview();
  }
}

async function loadPublicOverview() {
  const res = await fetch("/api/public/overview");
  const data = await res.json();

  document.getElementById("pubTotalPlayers").innerText = data.total_players;
  document.getElementById("pubPrevCount").innerText = data.previous_matches.length;
  document.getElementById("pubUpCount").innerText = data.upcoming_matches.length;

  document.getElementById("pubPrevMatchesList").innerHTML = data.previous_matches.length
    ? data.previous_matches.map(m => `
      <div class="match-box">
        <div><b>${m.team_a}</b> vs <b>${m.team_b}</b><br><small style="color:var(--muted);">${m.tournament_name || 'Friendly'} • ${m.match_date}</small></div>
        <span class="badge fit" style="font-size:1rem;">${m.score_a} - ${m.score_b}</span>
      </div>`).join("")
    : "<p style='color:var(--muted);'>No completed matches yet.</p>";

  document.getElementById("pubUpMatchesList").innerHTML = data.upcoming_matches.length
    ? data.upcoming_matches.map(m => `
      <div class="match-box">
        <div><b>${m.team_a}</b> vs <b>${m.team_b}</b><br><small style="color:var(--muted);">${m.tournament_name || 'Fixture'}</small></div>
        <span class="badge rec">${m.match_date}</span>
      </div>`).join("")
    : "<p style='color:var(--muted);'>No upcoming matches scheduled.</p>";

  document.getElementById("pubPlayersTable").innerHTML = data.players.map(p => {
    const cls = p.fitness_status === "Fit" ? "fit" : (p.fitness_status === "Recovering" ? "rec" : "inj");
    return `<tr><td><b>#${p.jersey_no}</b></td><td><b>${p.name}</b></td><td>${p.position}</td><td>${p.age}</td><td><span class="badge ${cls}">${p.fitness_status}</span></td></tr>`;
  }).join("");
}

async function doAdminLogin() {
  const fd = new FormData();
  fd.append("username", document.getElementById("adminUser").value);
  fd.append("password", document.getElementById("adminPass").value);
  const res = await fetch("/api/login", { method: "POST", body: fd });
  if (res.ok) {
    const data = await res.json();
    document.getElementById("activeUserLabel").innerText = `Coach: ${data.username}`;
    switchPortal("adminPortal");
    refreshAdminAll();
  } else {
    document.getElementById("adminLoginErr").innerText = "Invalid Admin/Coach credentials.";
  }
}

async function doPlayerLogin() {
  const fd = new FormData();
  fd.append("jersey_no", document.getElementById("pLoginJersey").value);
  fd.append("password", document.getElementById("pLoginPass").value);
  const res = await fetch("/api/player-login", { method: "POST", body: fd });
  if (res.ok) {
    const data = await res.json();
    document.getElementById("activeUserLabel").innerText = `#${data.jersey_no} ${data.name}`;
    switchPortal("playerPortal");
    loadPlayerDashboard(data.player_id);
  } else {
    document.getElementById("playerLoginErr").innerText = "Invalid Jersey Number or Password.";
  }
}

async function loadPlayerDashboard(pid) {
  const res = await fetch(`/api/players/${pid}/dashboard`);
  const d = await res.json();
  document.getElementById("pDashHeader").innerText = `⚽ #${d.player.jersey_no} ${d.player.name} (${d.player.position})`;
  document.getElementById("pDashAttDays").innerText = `${d.attendance.present_days} / ${d.attendance.total_sessions} Days`;
  document.getElementById("pDashAttPct").innerText = `${d.attendance.percentage}% Attendance`;
  document.getElementById("pDashFitStatus").innerText = d.fitness.latest.recovery_status;
  document.getElementById("pDashFitDetail").innerText = `Stamina: ${d.fitness.latest.stamina_score}/100 | Injury: ${d.fitness.latest.injury_type}`;
  document.getElementById("pDashRating").innerText = `${d.performance.rating} / 10`;
  document.getElementById("pDashGoalsAssists").innerText = `Goals: ${d.performance.goals} | Assists: ${d.performance.assists} | Matches: ${d.performance.matches}`;

  document.getElementById("pDashMatchBody").innerHTML = d.performance.history.map(m => `
    <tr><td>${m.match_name}</td><td>${m.goals}</td><td>${m.assists}</td><td>${m.yellow_cards}/${m.red_cards}</td><td>${m.clean_sheet ? 'Yes' : 'No'}</td></tr>
  `).join("") || "<tr><td colspan='5'>No match records yet.</td></tr>";

  document.getElementById("pDashAttBody").innerHTML = d.attendance.logs.map(a => `
    <tr><td>${a.session_type}</td><td>${a.att_date}</td><td>${a.att_time}</td><td><span class="badge fit">${a.status}</span></td></tr>
  `).join("") || "<tr><td colspan='4'>No attendance logs yet.</td></tr>";
}

async function registerNewPlayer() {
  const fd = new FormData();
  fd.append("jersey_no", document.getElementById("regNewJersey").value);
  fd.append("name", document.getElementById("regNewName").value);
  fd.append("position", document.getElementById("regNewPos").value);
  fd.append("age", document.getElementById("regNewAge").value);
  fd.append("password", document.getElementById("regNewPass").value);
  const res = await fetch("/api/players", { method: "POST", body: fd });
  const data = await res.json();
  document.getElementById("regNewMsg").innerText = data.message || data.detail;
  loadPublicOverview();
}

function showAdminTab(id, btn) {
  document.querySelectorAll("#adminPortal .section").forEach(s => s.classList.remove("active"));
  document.querySelectorAll("nav.admin-nav button").forEach(b => b.classList.remove("active"));
  document.getElementById(id).classList.add("active");
  btn.classList.add("active");
  refreshAdminAll();
}

async function startCamera() {
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: true });
    document.getElementById("video").srcObject = stream;
  } catch (e) {
    alert("Webcam error: " + e.message);
  }
}

function getFrameDataUrl() {
  const video = document.getElementById("video");
  const canvas = document.getElementById("canvas");
  canvas.width = video.videoWidth || 640;
  canvas.height = video.videoHeight || 480;
  canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg");
}

async function enrollSelectedPlayerFace() {
  const pid = document.getElementById("enrollPlayerSelect").value;
  const fd = new FormData();
  fd.append("face_data_url", getFrameDataUrl());
  const res = await fetch(`/api/players/${pid}/enroll-face`, { method: "POST", body: fd });
  const data = await res.json();
  document.getElementById("enrollResult").innerText = data.message || data.detail;
  loadPlayers();
}

async function captureAttendance() {
  const fd = new FormData();
  fd.append("face_data_url", getFrameDataUrl());
  fd.append("session_type", document.getElementById("attSessionType").value);
  const sid = document.getElementById("attSessionId").value;
  if (sid) fd.append("session_id", sid);

  const res = await fetch("/api/attendance/scan", { method: "POST", body: fd });
  const data = await res.json();
  const box = document.getElementById("scanResult");
  if (data.status === "marked") {
    box.style.color = "#10b981";
    box.innerText = `✅ Marked Present: ${data.player} at ${data.time} (${data.confidence})`;
  } else {
    box.style.color = "#f59e0b";
    box.innerText = `⚠️ ${data.message}`;
  }
}

async function loadPlayers() {
  const res = await fetch("/api/players");
  const players = await res.json();
  const options = players.map(p => `<option value="${p.id}">#${p.jersey_no} ${p.name} (${p.position}) ${p.has_face ? '📷' : ''}</option>`).join("");
  ["enrollPlayerSelect", "perfPlayerId", "fitPlayerId", "coachInspectPlayer"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.innerHTML = options;
  });
  inspectPlayerByCoach();
}

async function inspectPlayerByCoach() {
  const pid = document.getElementById("coachInspectPlayer").value;
  if (!pid) return;
  const res = await fetch(`/api/players/${pid}/dashboard`);
  const d = await res.json();
  document.getElementById("coachInspectCard").innerHTML = `
    <div style="background:#0f172a; padding:12px; border-radius:8px; border:1px solid var(--border);">
      <small style="color:var(--muted);">Attendance</small><br>
      <b style="font-size:1.2rem; color:var(--accent);">${d.attendance.present_days} / ${d.attendance.total_sessions} Days (${d.attendance.percentage}%)</b>
    </div>
    <div style="background:#0f172a; padding:12px; border-radius:8px; border:1px solid var(--border);">
      <small style="color:var(--muted);">Condition & Fitness</small><br>
      <b style="font-size:1.2rem;">${d.fitness.latest.recovery_status}</b> <small>(Stamina: ${d.fitness.latest.stamina_score})</small>
    </div>
    <div style="background:#0f172a; padding:12px; border-radius:8px; border:1px solid var(--border);">
      <small style="color:var(--muted);">Game Performance</small><br>
      <b style="font-size:1.2rem;">Rating: ${d.performance.rating}/10</b> <small>(G: ${d.performance.goals}, A: ${d.performance.assists})</small>
    </div>
  `;
}

async function loadAttendanceReport() {
  const res = await fetch("/api/attendance/report");
  const data = await res.json();
  document.getElementById("attSummaryBody").innerHTML = data.summary.map(s => `
    <tr>
      <td>#${s.jersey_no}</td><td>${s.name}</td><td>${s.position}</td>
      <td>${s.present} Days</td><td>${s.absent}</td><td>${s.total}</td>
      <td><span class="badge ${s.percentage >= 75 ? 'fit' : 'inj'}">${s.percentage}%</span></td>
    </tr>
  `).join("");
}

async function submitPerformance() {
  const fd = new FormData();
  fd.append("player_id", document.getElementById("perfPlayerId").value);
  fd.append("match_name", document.getElementById("perfMatch").value || "Club Match");
  fd.append("goals", document.getElementById("perfGoals").value);
  fd.append("assists", document.getElementById("perfAssists").value);
  fd.append("yellow_cards", document.getElementById("perfYellow").value);
  fd.append("red_cards", document.getElementById("perfRed").value);
  fd.append("clean_sheet", document.getElementById("perfClean").value);
  await fetch("/api/performance", { method: "POST", body: fd });
  loadRankings();
}

async function loadRankings() {
  const res = await fetch("/api/rankings");
  const data = await res.json();
  const a = data.awards;
  document.getElementById("awardsGrid").innerHTML = `
    <div class="card"><h3>⚽ Top Scorer</h3><b>${a.top_scorer ? a.top_scorer.name + ' (' + a.top_scorer.goals + ')' : 'N/A'}</b></div>
    <div class="card"><h3>🎯 Most Assists</h3><b>${a.most_assists ? a.most_assists.name + ' (' + a.most_assists.assists + ')' : 'N/A'}</b></div>
    <div class="card"><h3>🧤 Best GK</h3><b>${a.best_goalkeeper ? a.best_goalkeeper.name + ' (' + a.best_goalkeeper.clean_sheets + ' CS)' : 'N/A'}</b></div>
    <div class="card"><h3>🛡️ Best Defender</h3><b>${a.best_defender ? a.best_defender.name + ' (' + a.best_defender.clean_sheets + ' CS)' : 'N/A'}</b></div>
  `;
  document.getElementById("rankingBody").innerHTML = data.leaderboard.map((p, idx) => `
    <tr>
      <td><b>#${idx + 1}</b></td><td>#${p.jersey_no} ${p.name}</td><td>${p.position}</td>
      <td>${p.matches_played}</td><td>${p.goals}</td><td>${p.assists}</td><td>${p.clean_sheets}</td>
      <td>${p.yellow_cards} / ${p.red_cards}</td><td><span class="badge fit">${p.overall_score}</span></td>
    </tr>
  `).join("");
}

async function loadTraining() {
  const res = await fetch("/api/training");
  const list = await res.json();
  document.getElementById("trainingBody").innerHTML = list.map(t => `
    <tr><td>${t.title}</td><td>${t.session_date}</td><td>${t.duration_mins} mins</td><td>${t.focus_area}</td><td>${t.attendees}</td></tr>
  `).join("");
  document.getElementById("attSessionId").innerHTML = `<option value="">-- General Session --</option>` +
    list.map(t => `<option value="${t.id}">${t.title} (${t.session_date})</option>`).join("");
}

async function createTraining() {
  const fd = new FormData();
  fd.append("title", document.getElementById("trTitle").value);
  fd.append("session_date", document.getElementById("trDate").value);
  fd.append("duration_mins", document.getElementById("trDur").value);
  fd.append("focus_area", document.getElementById("trFocus").value);
  await fetch("/api/training", { method: "POST", body: fd });
  loadTraining();
}

async function loadFitness() {
  const res = await fetch("/api/fitness");
  const list = await res.json();
  document.getElementById("fitnessBody").innerHTML = list.map(f => {
    const cls = f.recovery_status === "Fit" ? "fit" : (f.recovery_status === "Recovering" ? "rec" : "inj");
    return `<tr><td>#${f.jersey_no} ${f.name}</td><td>${f.record_date}</td><td>${f.stamina_score}/100</td><td>${f.sprint_speed} km/h</td><td>${f.injury_type}</td><td><span class="badge ${cls}">${f.recovery_status}</span></td><td>${f.notes}</td></tr>`;
  }).join("");
}

async function saveFitness() {
  const fd = new FormData();
  fd.append("player_id", document.getElementById("fitPlayerId").value);
  fd.append("stamina_score", document.getElementById("fitStamina").value);
  fd.append("sprint_speed", document.getElementById("fitSpeed").value);
  fd.append("injury_type", document.getElementById("fitInjury").value);
  fd.append("recovery_status", document.getElementById("fitStatus").value);
  fd.append("notes", document.getElementById("fitNotes").value);
  await fetch("/api/fitness", { method: "POST", body: fd });
  loadFitness();
}

async function loadTournaments() {
  const res = await fetch("/api/tournaments");
  const tours = await res.json();
  const opts = tours.map(t => `<option value="${t.id}">${t.name} (${t.season})</option>`).join("");
  document.getElementById("regTourId").innerHTML = opts;
  document.getElementById("schTourId").innerHTML = opts;

  document.getElementById("tournamentContainer").innerHTML = tours.map(t => `
    <div class="card" style="margin-top:16px;">
      <h3>🏆 ${t.name} — Season ${t.season}</h3>
      <h4>Points Table</h4>
      <table>
        <thead><tr><th>Team</th><th>P</th><th>W</th><th>D</th><th>L</th><th>GF</th><th>GA</th><th>GD</th><th>Pts</th></tr></thead>
        <tbody>${t.teams.map(tm => `<tr><td><b>${tm.team_name}</b></td><td>${tm.played}</td><td>${tm.won}</td><td>${tm.drawn}</td><td>${tm.lost}</td><td>${tm.gf}</td><td>${tm.ga}</td><td>${tm.gd}</td><td><b>${tm.points}</b></td></tr>`).join("")}</tbody>
      </table>
      <h4 style="margin-top:16px;">Matches & Results</h4>
      <table>
        <thead><tr><th>Date</th><th>Fixture</th><th>Score / Action</th></tr></thead>
        <tbody>${t.matches.map(m => `
          <tr>
            <td>${m.match_date}</td>
            <td>${m.team_a} vs ${m.team_b}</td>
            <td>${m.status === 'Completed'
              ? `<b>${m.score_a} - ${m.score_b}</b>`
              : `<input type="number" id="sa_${m.id}" style="width:60px;" placeholder="0"> - <input type="number" id="sb_${m.id}" style="width:60px;" placeholder="0"> <button class="badge fit" style="cursor:pointer;" onclick="saveMatchResult(${m.id})">Save Result</button>`}
            </td>
          </tr>`).join("")}
        </tbody>
      </table>
    </div>
  `).join("");
}

async function createTournament() {
  const fd = new FormData();
  fd.append("name", document.getElementById("tName").value);
  fd.append("season", document.getElementById("tSeason").value);
  await fetch("/api/tournaments", { method: "POST", body: fd });
  loadTournaments();
}

async function registerTeam() {
  const tid = document.getElementById("regTourId").value;
  const fd = new FormData();
  fd.append("team_name", document.getElementById("regTeamName").value);
  await fetch(`/api/tournaments/${tid}/teams`, { method: "POST", body: fd });
  loadTournaments();
}

async function scheduleMatch() {
  const tid = document.getElementById("schTourId").value;
  const fd = new FormData();
  fd.append("team_a", document.getElementById("schTeamA").value);
  fd.append("team_b", document.getElementById("schTeamB").value);
  fd.append("match_date", document.getElementById("schDate").value);
  await fetch(`/api/tournaments/${tid}/matches`, { method: "POST", body: fd });
  loadTournaments();
}

async function saveMatchResult(mid) {
  const fd = new FormData();
  fd.append("score_a", document.getElementById(`sa_${mid}`).value);
  fd.append("score_b", document.getElementById(`sb_${mid}`).value);
  await fetch(`/api/matches/${mid}/result`, { method: "POST", body: fd });
  loadTournaments();
}

async function loadAIPredictions() {
  const res = await fetch("/api/ai-predictions");
  const preds = await res.json();
  document.getElementById("aiPredBody").innerHTML = preds.map(p => {
    const riskCls = p.injury_risk === "Low" ? "fit" : (p.injury_risk === "Moderate" ? "rec" : "inj");
    return `<tr>
      <td>#${p.jersey_no}</td><td><b>${p.name}</b></td><td>${p.position}</td><td>${p.fitness_status}</td>
      <td>${p.attendance_pct}%</td><td><span class="badge fit">${p.predicted_match_rating} / 10</span></td>
      <td>${p.goal_assist_probability}%</td><td><span class="badge ${riskCls}">${p.injury_risk}</span></td>
    </tr>`;
  }).join("");
}

function refreshAdminAll() {
  loadPlayers();
  loadAttendanceReport();
  loadRankings();
  loadTraining();
  loadFitness();
  loadTournaments();
  loadAIPredictions();
}

// Load Public Home on startup
loadPublicOverview();
</script>
</body>
</html>
"""

@app.get("/", response_class=HTMLResponse)
def index():
    return HTML_PAGE

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8005)
