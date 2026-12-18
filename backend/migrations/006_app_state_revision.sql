-- Revisione monotona per profilo/app per evitare sovrascritture silenziose (OL-02).
-- Le righe esistenti ricevono automaticamente revision = 1.
ALTER TABLE app_states ADD COLUMN revision INTEGER NOT NULL DEFAULT 1;
