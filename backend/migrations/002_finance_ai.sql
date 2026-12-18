-- Finanze: regole di categorizzazione e tracciamento dell'origine della categoria.
-- keywords: elenco separato da virgola di parole chiave (minuscole) per l'auto-categorizzazione.
-- category_locked: 1 quando l'utente ha scelto a mano la categoria (non va sovrascritta).
-- category_source: rule | ai | manual | import | ''.
ALTER TABLE finance_categories ADD COLUMN keywords TEXT NOT NULL DEFAULT '';

ALTER TABLE finance_transactions ADD COLUMN category_locked INTEGER NOT NULL DEFAULT 0;
ALTER TABLE finance_transactions ADD COLUMN category_source TEXT NOT NULL DEFAULT '';
