ALTER TABLE schedule_items ADD COLUMN payment_transaction_id INTEGER REFERENCES transactions(id);
