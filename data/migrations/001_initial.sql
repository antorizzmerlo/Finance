CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    tipo TEXT NOT NULL,
    saldo_iniziale NUMERIC NOT NULL,
    saldo_corrente NUMERIC NOT NULL,
    valuta TEXT NOT NULL DEFAULT 'EUR',
    attivo INTEGER NOT NULL DEFAULT 1,
    note TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    macro TEXT NOT NULL,
    sotto TEXT NOT NULL,
    UNIQUE (macro, sotto)
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    data TEXT NOT NULL,
    account_id INTEGER NOT NULL REFERENCES accounts(id),
    importo NUMERIC NOT NULL,
    tipo TEXT NOT NULL,
    category_id INTEGER REFERENCES categories(id),
    descrizione TEXT NOT NULL,
    tags TEXT NOT NULL DEFAULT '',
    origine TEXT NOT NULL DEFAULT 'manuale'
);

CREATE TABLE IF NOT EXISTS debts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    creditore TEXT NOT NULL,
    capitale_iniziale NUMERIC NOT NULL,
    capitale_residuo NUMERIC NOT NULL,
    tasso_annuo NUMERIC NOT NULL,
    rata NUMERIC NOT NULL,
    frequenza TEXT NOT NULL,
    data_inizio TEXT NOT NULL,
    data_fine_prevista TEXT,
    account_id INTEGER REFERENCES accounts(id),
    stato TEXT NOT NULL DEFAULT 'attivo',
    note TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS schedule_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    descrizione TEXT NOT NULL,
    importo NUMERIC NOT NULL,
    data_scadenza TEXT NOT NULL,
    stato TEXT NOT NULL DEFAULT 'aperta',
    priorita TEXT NOT NULL DEFAULT 'media',
    category_id INTEGER REFERENCES categories(id),
    account_id INTEGER REFERENCES accounts(id),
    ricorrenza TEXT NOT NULL DEFAULT 'nessuna'
);

