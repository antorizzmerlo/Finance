CREATE TABLE IF NOT EXISTS debt_installments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    debt_id INTEGER NOT NULL REFERENCES debts(id),
    numero INTEGER NOT NULL,
    data_scadenza TEXT NOT NULL,
    quota_capitale NUMERIC NOT NULL,
    quota_interessi NUMERIC NOT NULL,
    importo NUMERIC NOT NULL,
    capitale_residuo NUMERIC NOT NULL,
    stato TEXT NOT NULL DEFAULT 'prevista',
    transaction_id INTEGER REFERENCES transactions(id),
    UNIQUE(debt_id, numero)
);

CREATE TABLE IF NOT EXISTS credit_line_interest_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    debt_id INTEGER NOT NULL REFERENCES debts(id),
    data_inizio TEXT NOT NULL,
    data_fine TEXT NOT NULL,
    giorni INTEGER NOT NULL,
    importo_usato NUMERIC NOT NULL,
    tasso_annuo NUMERIC NOT NULL,
    interessi NUMERIC NOT NULL,
    stato TEXT NOT NULL DEFAULT 'stimato',
    transaction_id INTEGER REFERENCES transactions(id)
);

CREATE INDEX IF NOT EXISTS idx_debt_installments_due
    ON debt_installments(debt_id, data_scadenza, stato);
CREATE INDEX IF NOT EXISTS idx_credit_interest_debt
    ON credit_line_interest_events(debt_id, data_fine);
