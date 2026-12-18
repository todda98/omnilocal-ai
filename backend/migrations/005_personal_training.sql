-- Training personale mensile: esempi curati, cronologia dataset/training ed
-- impostazioni per owner. I file veri (JSONL, adapter, log) stanno in training_data/.

CREATE TABLE IF NOT EXISTS training_examples (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL DEFAULT 'default',
    prompt TEXT NOT NULL,
    response TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'curated',
    source TEXT NOT NULL DEFAULT 'manual',
    approved INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_training_examples_owner ON training_examples(owner_id, created_at);

CREATE TABLE IF NOT EXISTS training_runs (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL DEFAULT 'default',
    kind TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ok',
    dataset_path TEXT NOT NULL DEFAULT '',
    adapter_path TEXT NOT NULL DEFAULT '',
    base_model TEXT NOT NULL DEFAULT '',
    examples_count INTEGER NOT NULL DEFAULT 0,
    message TEXT NOT NULL DEFAULT '',
    metrics_json TEXT NOT NULL DEFAULT '{}',
    log_path TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    finished_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_training_runs_owner ON training_runs(owner_id, created_at);

CREATE TABLE IF NOT EXISTS training_settings (
    owner_id TEXT PRIMARY KEY,
    enabled INTEGER NOT NULL DEFAULT 1,
    cadence_days INTEGER NOT NULL DEFAULT 30,
    min_new_items INTEGER NOT NULL DEFAULT 20,
    auto_train INTEGER NOT NULL DEFAULT 0,
    base_model TEXT NOT NULL DEFAULT 'unsloth/Qwen3-14B-unsloth-bnb-4bit',
    last_dataset_at TEXT NOT NULL DEFAULT '',
    last_trained_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);
