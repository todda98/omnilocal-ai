-- Stato delle app web interne (es. clone Expense Tracker), condiviso tra
-- interfaccia e agente. Un documento JSON per owner+app.
CREATE TABLE IF NOT EXISTS app_states (
    owner_id TEXT NOT NULL DEFAULT 'default',
    app_id TEXT NOT NULL,
    state_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (owner_id, app_id)
);
