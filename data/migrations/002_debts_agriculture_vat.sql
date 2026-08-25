ALTER TABLE accounts ADD COLUMN ambito TEXT NOT NULL DEFAULT 'personale';
ALTER TABLE accounts ADD COLUMN includi_dashboard INTEGER NOT NULL DEFAULT 1;
ALTER TABLE accounts ADD COLUMN iva_attiva INTEGER NOT NULL DEFAULT 0;

ALTER TABLE transactions ADD COLUMN ambito TEXT NOT NULL DEFAULT 'personale';
ALTER TABLE transactions ADD COLUMN imponibile NUMERIC;
ALTER TABLE transactions ADD COLUMN iva_aliquota NUMERIC NOT NULL DEFAULT 0;
ALTER TABLE transactions ADD COLUMN iva_importo NUMERIC NOT NULL DEFAULT 0;

ALTER TABLE debts ADD COLUMN tipo_debito TEXT NOT NULL DEFAULT 'debito';
ALTER TABLE debts ADD COLUMN modalita_rata TEXT NOT NULL DEFAULT 'manuale';
ALTER TABLE debts ADD COLUMN durata_mesi INTEGER;
ALTER TABLE debts ADD COLUMN limite_fido NUMERIC;
ALTER TABLE debts ADD COLUMN frequenza_interessi TEXT NOT NULL DEFAULT 'mensile';
ALTER TABLE debts ADD COLUMN prossima_scadenza TEXT;
ALTER TABLE debts ADD COLUMN crea_scadenza_automatica INTEGER NOT NULL DEFAULT 0;
ALTER TABLE debts ADD COLUMN ambito TEXT NOT NULL DEFAULT 'personale';

ALTER TABLE schedule_items ADD COLUMN ambito TEXT NOT NULL DEFAULT 'personale';
ALTER TABLE schedule_items ADD COLUMN includi_dashboard INTEGER NOT NULL DEFAULT 1;
ALTER TABLE schedule_items ADD COLUMN imponibile NUMERIC;
ALTER TABLE schedule_items ADD COLUMN iva_aliquota NUMERIC NOT NULL DEFAULT 0;
ALTER TABLE schedule_items ADD COLUMN iva_importo NUMERIC NOT NULL DEFAULT 0;
