CREATE TABLE IF NOT EXISTS territory_dm (
    territory_id   INTEGER PRIMARY KEY,
    territory_name VARCHAR NOT NULL,
    alternate_names TEXT NOT NULL DEFAULT '[]',
    region         VARCHAR NOT NULL,
    svg_path_id    VARCHAR NOT NULL,
    area_km2       REAL
);

CREATE TABLE IF NOT EXISTS session_ft (
    session_id   TEXT PRIMARY KEY,
    ip           VARCHAR,
    device_type  VARCHAR,
    session_type VARCHAR NOT NULL,
    map_region   VARCHAR NOT NULL,
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS game_dm (
    guess_id             TEXT PRIMARY KEY,
    session_id           TEXT NOT NULL REFERENCES session_ft(session_id),
    player               VARCHAR NOT NULL,
    quiz_territory_id    INTEGER NOT NULL REFERENCES territory_dm(territory_id),
    guessed_territory_id INTEGER REFERENCES territory_dm(territory_id),
    is_correct           INTEGER NOT NULL,
    guessed_at           TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_game_dm_session ON game_dm(session_id);
CREATE INDEX IF NOT EXISTS idx_territory_dm_region ON territory_dm(region);
