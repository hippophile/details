ALTER TABLE recording ADD COLUMN series text;   -- NULL = not in a series; free text, same name = same series (case-insensitive)
CREATE INDEX recording_series_idx ON recording (lower(series)) WHERE series IS NOT NULL;
