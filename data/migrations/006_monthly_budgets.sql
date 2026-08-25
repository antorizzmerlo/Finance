CREATE TABLE IF NOT EXISTS monthly_budgets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    anno INTEGER NOT NULL,
    mese INTEGER NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    importo_previsto NUMERIC NOT NULL,
    ambito TEXT NOT NULL DEFAULT 'personale',
    note TEXT NOT NULL DEFAULT '',
    UNIQUE (anno, mese, category_id, ambito),
    CHECK (mese >= 1 AND mese <= 12),
    CHECK (importo_previsto > 0),
    CHECK (ambito IN ('personale', 'agricolo'))
);
