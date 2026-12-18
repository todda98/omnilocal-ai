-- Programmi di tipo "webapp": URL di un'app statica servita da OmniLocal
-- (es. clone di Expense Tracker montato su /apps/expense-tracker/).
ALTER TABLE programs ADD COLUMN target_url TEXT NOT NULL DEFAULT '';
