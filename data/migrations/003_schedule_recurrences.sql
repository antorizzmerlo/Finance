ALTER TABLE schedule_items ADD COLUMN generated_from_id INTEGER REFERENCES schedule_items(id);
ALTER TABLE schedule_items ADD COLUMN generated_next_id INTEGER REFERENCES schedule_items(id);
