CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    role TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS players (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    jersey_no INTEGER UNIQUE NOT NULL,
    name TEXT NOT NULL,
    position TEXT NOT NULL,
    age INTEGER NOT NULL,
    fitness_status TEXT DEFAULT 'Fit',
    face_encoding TEXT
);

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
);
