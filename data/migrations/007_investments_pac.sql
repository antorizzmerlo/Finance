CREATE TABLE IF NOT EXISTS brokers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL UNIQUE,
    liquidita NUMERIC NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    attivo INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    simbolo TEXT NOT NULL UNIQUE,
    nome TEXT NOT NULL,
    tipo TEXT NOT NULL,
    valuta TEXT NOT NULL DEFAULT 'EUR',
    prezzo_corrente NUMERIC NOT NULL DEFAULT 0,
    attivo INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS investment_operations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    data TEXT NOT NULL,
    broker_id INTEGER NOT NULL REFERENCES brokers(id),
    asset_id INTEGER NOT NULL REFERENCES assets(id),
    tipo TEXT NOT NULL CHECK(tipo IN ('acquisto', 'vendita', 'dividendo')),
    quantita NUMERIC NOT NULL DEFAULT 0,
    prezzo NUMERIC NOT NULL DEFAULT 0,
    commissioni NUMERIC NOT NULL DEFAULT 0,
    importo NUMERIC NOT NULL,
    plusvalenza NUMERIC NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS pac_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    broker_id INTEGER NOT NULL REFERENCES brokers(id),
    asset_id INTEGER NOT NULL REFERENCES assets(id),
    importo_periodico NUMERIC NOT NULL,
    frequenza TEXT NOT NULL,
    data_inizio TEXT NOT NULL,
    rendimento_atteso NUMERIC NOT NULL DEFAULT 0,
    attivo INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS pac_payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pac_id INTEGER NOT NULL REFERENCES pac_plans(id),
    data TEXT NOT NULL,
    importo NUMERIC NOT NULL,
    note TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_investment_operations_asset
    ON investment_operations(asset_id, data);
CREATE INDEX IF NOT EXISTS idx_investment_operations_broker
    ON investment_operations(broker_id, data);
CREATE INDEX IF NOT EXISTS idx_pac_payments_plan
    ON pac_payments(pac_id, data);
