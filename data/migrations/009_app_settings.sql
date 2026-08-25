CREATE TABLE IF NOT EXISTS app_settings (
    chiave TEXT PRIMARY KEY,
    valore TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT OR IGNORE INTO app_settings(chiave, valore) VALUES ('tema', 'scuro');
INSERT OR IGNORE INTO app_settings(chiave, valore) VALUES ('backup_automatico', '1');
INSERT OR IGNORE INTO app_settings(chiave, valore) VALUES ('giorni_backup', '7');
