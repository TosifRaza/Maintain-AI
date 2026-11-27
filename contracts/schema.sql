-- PROPOSED SQLite design, not executed against a production database.
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS model_versions (
 version TEXT PRIMARY KEY, algorithm TEXT NOT NULL,
 dataset_sha256 TEXT NOT NULL, trained_at TEXT NOT NULL, metadata_path TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS predictions (
 id INTEGER PRIMARY KEY, created_at TEXT NOT NULL,
 machine_type TEXT NOT NULL CHECK(machine_type IN ('L','M','H')),
 air_temperature REAL NOT NULL CHECK(air_temperature>0),
 process_temperature REAL NOT NULL CHECK(process_temperature>0),
 rotational_speed REAL NOT NULL CHECK(rotational_speed>0),
 torque REAL NOT NULL CHECK(torque>=0), tool_wear REAL NOT NULL CHECK(tool_wear>=0),
 machine_failure INTEGER NOT NULL CHECK(machine_failure IN (0,1)),
 failure_score REAL CHECK(failure_score BETWEEN 0 AND 1),
 risk_band TEXT CHECK(risk_band IN ('Low','Moderate','High')),
 model_version TEXT NOT NULL REFERENCES model_versions(version),
 recommendation TEXT NOT NULL, warnings_json TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS idx_predictions_time ON predictions(created_at DESC,id DESC);
CREATE INDEX IF NOT EXISTS idx_predictions_failure ON predictions(machine_failure,created_at DESC);
