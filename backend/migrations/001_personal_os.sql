-- 001_personal_os: Dispensa, Dashboard risorse, Programmi, Finanze.
-- Idempotente: ogni oggetto usa IF NOT EXISTS cosi' la migrazione e' ripetibile.

CREATE TABLE IF NOT EXISTS pantry_items (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL DEFAULT 'default',
    name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'Altro',
    quantity REAL NOT NULL DEFAULT 0,
    unit TEXT NOT NULL DEFAULT 'pz',
    min_threshold REAL NOT NULL DEFAULT 0,
    expires_on TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pantry_items_owner ON pantry_items(owner_id);

CREATE TABLE IF NOT EXISTS pantry_movements (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL DEFAULT 'default',
    item_id TEXT,
    item_name TEXT NOT NULL,
    kind TEXT NOT NULL,
    delta REAL NOT NULL DEFAULT 0,
    unit TEXT NOT NULL DEFAULT 'pz',
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pantry_movements_owner ON pantry_movements(owner_id, created_at);

CREATE TABLE IF NOT EXISTS shopping_list (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL DEFAULT 'default',
    name TEXT NOT NULL,
    quantity REAL NOT NULL DEFAULT 1,
    unit TEXT NOT NULL DEFAULT 'pz',
    category TEXT NOT NULL DEFAULT 'Altro',
    note TEXT NOT NULL DEFAULT '',
    checked INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT 'manual',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_shopping_owner ON shopping_list(owner_id, checked);

CREATE TABLE IF NOT EXISTS llm_usage (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL DEFAULT 'default',
    conversation_id TEXT,
    message_id TEXT,
    agent_id TEXT,
    model TEXT NOT NULL DEFAULT '',
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_llm_usage_created ON llm_usage(created_at);

CREATE TABLE IF NOT EXISTS resource_samples (
    id TEXT PRIMARY KEY,
    cpu_pct REAL NOT NULL DEFAULT 0,
    ram_used_mb REAL NOT NULL DEFAULT 0,
    ram_total_mb REAL NOT NULL DEFAULT 0,
    disk_used_gb REAL NOT NULL DEFAULT 0,
    disk_total_gb REAL NOT NULL DEFAULT 0,
    gpu_used_mb REAL NOT NULL DEFAULT 0,
    gpu_total_mb REAL NOT NULL DEFAULT 0,
    gpu_temp_c REAL NOT NULL DEFAULT 0,
    gpu_util_pct REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_resource_samples_created ON resource_samples(created_at);

CREATE TABLE IF NOT EXISTS programs (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL DEFAULT 'default',
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'cli',
    command TEXT NOT NULL DEFAULT '',
    args_json TEXT NOT NULL DEFAULT '[]',
    cwd TEXT NOT NULL DEFAULT '',
    env_json TEXT NOT NULL DEFAULT '{}',
    mcp_server_id TEXT NOT NULL DEFAULT '',
    target_tab TEXT NOT NULL DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 1,
    requires_approval INTEGER NOT NULL DEFAULT 1,
    timeout_sec INTEGER NOT NULL DEFAULT 30,
    allowlist_json TEXT NOT NULL DEFAULT '[]',
    icon TEXT NOT NULL DEFAULT '',
    builtin INTEGER NOT NULL DEFAULT 0,
    last_run_at TEXT,
    last_status TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS program_runs (
    id TEXT PRIMARY KEY,
    program_id TEXT NOT NULL,
    owner_id TEXT NOT NULL DEFAULT 'default',
    status TEXT NOT NULL DEFAULT 'ok',
    exit_code INTEGER,
    stdout TEXT NOT NULL DEFAULT '',
    stderr TEXT NOT NULL DEFAULT '',
    duration_ms INTEGER NOT NULL DEFAULT 0,
    triggered_by TEXT NOT NULL DEFAULT 'manual',
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_program_runs_program ON program_runs(program_id, started_at);

CREATE TABLE IF NOT EXISTS finance_accounts (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL DEFAULT 'default',
    name TEXT NOT NULL,
    type TEXT NOT NULL DEFAULT 'checking',
    currency TEXT NOT NULL DEFAULT 'EUR',
    initial_balance REAL NOT NULL DEFAULT 0,
    color TEXT NOT NULL DEFAULT '#10b981',
    archived INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS finance_categories (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL DEFAULT 'default',
    name TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'expense',
    color TEXT NOT NULL DEFAULT '#71717a',
    icon TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS finance_transactions (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL DEFAULT 'default',
    account_id TEXT NOT NULL,
    category_id TEXT,
    amount REAL NOT NULL DEFAULT 0,
    description TEXT NOT NULL DEFAULT '',
    merchant TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    date TEXT NOT NULL,
    recurring_id TEXT,
    import_hash TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (account_id) REFERENCES finance_accounts(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_fin_tx_owner_date ON finance_transactions(owner_id, date);
CREATE UNIQUE INDEX IF NOT EXISTS idx_fin_tx_import_hash ON finance_transactions(owner_id, import_hash)
    WHERE import_hash IS NOT NULL;

CREATE TABLE IF NOT EXISTS finance_budgets (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL DEFAULT 'default',
    category_id TEXT,
    period TEXT NOT NULL,
    amount_limit REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_fin_budget_unique ON finance_budgets(owner_id, IFNULL(category_id, ''), period);

CREATE TABLE IF NOT EXISTS finance_recurring (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL DEFAULT 'default',
    name TEXT NOT NULL,
    account_id TEXT NOT NULL,
    category_id TEXT,
    amount REAL NOT NULL DEFAULT 0,
    frequency TEXT NOT NULL DEFAULT 'monthly',
    day_of_month INTEGER NOT NULL DEFAULT 1,
    next_date TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS finance_holdings (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL DEFAULT 'default',
    name TEXT NOT NULL,
    ticker TEXT NOT NULL DEFAULT '',
    asset_type TEXT NOT NULL DEFAULT 'etf',
    quantity REAL NOT NULL DEFAULT 0,
    avg_price REAL NOT NULL DEFAULT 0,
    current_price REAL NOT NULL DEFAULT 0,
    currency TEXT NOT NULL DEFAULT 'EUR',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
