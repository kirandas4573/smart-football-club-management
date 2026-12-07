CREATE TABLE IF NOT EXISTS training_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    session_date TEXT NOT NULL,
    duration_mins INTEGER NOT NULL,
    focus_area TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS attendance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id INTEGER NOT NULL,
    session_id INTEGER,
    session_type TEXT NOT NULL,
    att_date TEXT NOT NULL,
    att_time TEXT NOT NULL,
    status TEXT DEFAULT 'Present',
    UNIQUE(player_id, att_date, session_type),
    FOREIGN KEY(player_id) REFERENCES players(id),
    FOREIGN KEY(session_id) REFERENCES training_sessions(id)
);
