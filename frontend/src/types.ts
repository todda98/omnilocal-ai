/**
 * Tipi condivisi del client OmniLocal AI.
 * Estratti da App.tsx (Fase 1 refactor) — nessuna logica, solo tipi.
 */

export type AppTab = 'chat' | 'apps' | 'hub' | 'media' | 'projects' | 'agents' | 'pantry' | 'health' | 'dashboard' | 'programs' | 'settings';

export interface Conversation {
  id: string;
  title: string;
  model: string;
  created_at: string;
  updated_at: string;
  project_id?: string | null;
  project_name?: string | null;
  persona?: string;
  domain?: string;
  summary?: string | null;
  user_message_count?: number;
  message_count?: number;
}

export interface McpAppMeta {
  server_id: string;
  server_name: string;
  tool_name: string;
  title?: string;
  resource_uri: string;
  arguments?: Record<string, any>;
  result_text?: string;
}

export interface SavedMemoryPill {
  id: string;
  content: string;
  category?: string;
  scope?: string;
  domain?: string;
}

export interface CompactionInfo {
  compacted_messages: number;
  kept_recent: number;
  before_tokens: number;
  after_tokens: number;
  summary_preview?: string;
}

export interface ToolEvent {
  id: string;
  step?: number;
  name: string;
  arguments?: Record<string, any>;
  result_preview?: string;
  duration_ms?: number;
  ok?: boolean;
  status?: 'running' | 'done' | 'error';
  mcp_app?: McpAppMeta;
}

export interface PlanStepItem {
  title: string;
  status: 'pending' | 'in_progress' | 'done' | 'failed';
}

export interface BackgroundTaskItem {
  task_id: string;
  pid: number;
  command: string;
  cwd: string;
  started_at: string;
  running: boolean;
  exit_code: number | null;
  log_path: string;
  tail?: string;
}

export interface ChatAttachmentItem {
  id: string;
  name: string;
  kind: 'image' | 'text' | 'binary';
  mime: string;
  size: number;
  text_content?: string;
  data_url?: string;
}

export interface ExtensionClipItem {
  id: string;
  title: string;
  url: string;
  selection?: string;
  text?: string;
  screenshot_rel_path?: string | null;
  screenshot_url?: string | null;
  captured_at: string;
}

export interface SlashCommandSpec {
  command: string;
  title: string;
  badge: string;
  description: string;
  placeholder: string;
}

export interface MessageTelemetry {
  duration_s: number;
  ttft_s?: number | null;
  completion_tokens: number;
  prompt_tokens?: number;
  tokens_per_sec: number;
}

export interface VoiceStyleConfig {
  preset: 'naturale' | 'neutro' | 'serio' | 'ironico' | 'calmo' | 'energico' | string;
  humor: number;
  speed: number;
  audio_fx: 'none' | 'warm' | 'intercom' | 'crisp' | string;
  timbre_only: boolean;
  temperature: number;
  custom_instruct?: string;
}

export interface AgentMeta {
  persona_id: string;
  label: string;
  domain: string;
  color: string;
  voice?: string;
  voice_style?: VoiceStyleConfig;
  avatar_url?: string;
  local_only?: boolean;
  handoff?: boolean;
  handoff_reason?: string;
}

export interface Message {
  id: string;
  conversation_id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  reasoning_content?: string | null;
  tool_events?: ToolEvent[];
  plan_steps?: PlanStepItem[];
  telemetry?: MessageTelemetry | null;
  agent_meta?: AgentMeta | null;
  saved_memories?: SavedMemoryPill[];
  compaction_info?: CompactionInfo | null;
  model?: string;
  created_at: string;
}

export interface GpuStatus {
  available: boolean;
  name: string;
  compute_cap?: string;
  memory_total_mb: number;
  memory_used_mb: number;
  memory_free_mb: number;
  temp_c: number;
  utilization_pct: number;
  vram_warning?: string;
}

export interface LocalEngineItem {
  id: string;
  name: string;
  provider_type: 'strata' | 'api';
  preset_id: string;
  base_url: string;
  port: number;
  online: boolean;
  models: string[];
  note?: string;
}

export interface StrataInstance {
  api_url: string;
  v1_url: string;
  port: number;
  pid: number;
  model_id: string;
  title: string;
  api_state: string;
  model_state: string;
  max_ctx: number;
  supports_vision?: boolean;
  alive: boolean;
  models?: string[];
}

export interface AgentRuntimeConfig {
  execution_mode: 'auto' | 'local' | 'api' | 'cli';
  runtime_model?: string;
  cli_preset?: 'agy' | 'codex' | 'claude' | 'gemini' | 'aider' | 'noca' | 'custom';
  cli_command?: string;
}

export interface PersonaSpec {
  id: string;
  label: string;
  domain: string;
  read_domains?: string[];
  allowed_tools?: string[] | null;
  local_only: boolean;
  auto_approve_tools?: boolean;
  tier: 'free' | 'paid' | string;
  color?: string;
  voice?: string;
  voice_style?: VoiceStyleConfig;
  runtime?: AgentRuntimeConfig;
  avatar_url?: string;
  unlocked: boolean;
  description?: string;
  prompt?: string;
  customized?: boolean;
}

export interface ServerStatus {
  status: string;
  engine_online: boolean;
  engine_loading?: boolean;
  engine_error?: string;
  active_model: string;
  context_size: number;
  gpu: GpuStatus;
  llm_provider?: 'local' | 'strata' | 'api';
  provider_label?: string;
  supports_vision?: boolean | null;
  autoload_on_startup?: 'on' | 'off';
  strata_instances?: StrataInstance[];
  tailscale_ip: string | null;
  tailscale_dns?: string | null;
  https_configured?: boolean;
  lan_ip: string;
  auth_required?: boolean;
  personas?: PersonaSpec[];
  licensing?: {
    mode: string;
    dev_unlock: boolean;
    has_license_key: boolean;
    license_valid: boolean;
    features: string[];
    tier: string;
  };
  pro?: {
    pro_available: boolean;
    modules: Record<string, boolean>;
  };
  llama_engine?: {
    installed: boolean;
    status: string;
    progress_pct: number;
    message?: string;
    release_tag?: string | null;
    binary_path?: string | null;
    error?: string | null;
  };
  media_engine?: {
    installed: boolean;
    status: string;
    progress_pct: number;
    message?: string;
    cuda_tag?: string | null;
    python_path?: string | null;
    error?: string | null;
  };
}

export interface ModelItem {
  id: string;
  name: string;
  type: string;
  active: boolean;
  vram_mb: number;
  context_tokens: number;
  recommended?: boolean;
}

export interface GlobalSettings {
  temperature: number;
  max_tokens: number;
  context_window: number;
  reasoning_effort: 'off' | 'low' | 'medium' | 'high';
  web_search: 'on' | 'off';
  agent_mode: 'on' | 'off';
  agent_access_level: 'sandbox' | 'standard' | 'full';
  pc_control?: 'on' | 'off';
  memory_enabled?: 'on' | 'off';
  memory_v2_live?: 'on' | 'off';
  mcp_lazy_tools?: 'auto' | 'on' | 'off';
  tts_voice?: string;
  voice_language?: string;
  voice_engine?: 'pipeline' | 'qwen_omni';
  omni_model?: string;
  omni_speaker?: string;
  autoload_on_startup?: 'on' | 'off';
  llm_provider?: 'local' | 'strata' | 'api';
  api_provider_preset?: string;
  api_base_url?: string;
  api_key?: string;
  api_model?: string;
  strata_url?: string;
  strata_api_key?: string;
  has_strata_api_key?: string;
  strata_model?: string;
  has_api_key?: string;
  api_key_masked?: string;
  restriction_level: 'uncensored' | 'helpful' | 'coder';
  default_chat_model?: string;
  default_image_model?: string;
  default_device_target?: 'server' | 'device' | 'hybrid';
  loop_supervisor_mode?: 'openrouter' | 'inbox';
  computer_advisor_enabled?: 'on' | 'off';
  computer_advisor_provider?: 'api' | 'strata' | 'local';
  computer_agent_provider?: 'auto' | 'local' | 'strata' | 'api';
  loop_worker_provider?: 'auto' | 'strata' | 'local' | 'api';
  loop_max_corrections?: number;
  smart_router?: 'on' | 'off';
  persona?: string;
  llama_flash_attn?: 'auto' | 'on' | 'off';
  llama_kv_cache?: 'auto' | 'f16' | 'q8_0' | 'q4_0';
  llama_ple_mtp?: 'auto' | 'on' | 'off';
  llama_extra_args?: string;
}

export interface MemoryItem {
  id: string;
  scope: string;
  project_id?: string | null;
  project_name?: string | null;
  category: string;
  content: string;
  importance: number;
  updated_at: string;
}

export interface ConversationSummaryItem {
  conversation_id: string;
  project_id?: string | null;
  project_name?: string;
  title: string;
  summary: string;
  updated_at: string;
}

export interface ImageModel {
  id: string;
  name: string;
  badge: string;
  family: string;
  description: string;
  vram_mb: number;
  default_steps: number;
  default_guidance: number;
  recommended: boolean;
  tags: string[];
  is_cached?: boolean;
  cached_gb?: number;
  total_gb?: number;
  cache_pct?: number;
}

export interface GalleryItem {
  id: string;
  prompt: string;
  model_id: string;
  model_name: string;
  filename: string;
  url: string;
  width: number;
  height: number;
  steps: number;
  guidance: number;
  seed: number;
  created_at: string;
  /** Ticket HMAC breve per aprire il file senza esporre il token API (spec Fase 1.4). */
  file_ticket?: string;
  file_ticket_expires_at?: number;
}

export interface MediaJobStatus {
  job_id?: string | null;
  status:
    | 'idle'
    | 'submitting'
    | 'swapping_vram'
    | 'downloading'
    | 'loading_model'
    | 'generating'
    | 'cancelling'
    | 'cancelled'
    | 'timed_out'
    | 'done'
    | 'error';
  progress_pct: number;
  message: string;
  model_id?: string;
  model_name?: string;
  prompt?: string;
  result?: GalleryItem;
  error?: string;
  logs?: string[];
  download_info?: {
    downloaded_gb: number;
    total_gb: number;
    pct: number;
  };
  step_info?: {
    current_step: number;
    total_steps: number;
    eta_seconds?: number;
  };
}

export interface GitInfo {
  branch: string;
  modified_count: number;
  is_clean: boolean;
  last_commit: string;
  remote_url?: string;
}

export interface ProjectItem {
  id: string;
  name: string;
  path: string;
  type: string;
  device_origin: string;
  description: string;
  tech_stack: string[];
  git_url?: string;
  git_branch?: string;
  git_info?: GitInfo;
  file_count?: number;
  is_favorite: number;
  exists?: boolean;
}

export interface NetworkDeviceInfo {
  host_name: string;
  server_role: string;
  lan_url: string;
  tailscale_url: string;
  localhost_url: string;
  tailscale_active: boolean;
  connected_devices: Array<{
    id: string;
    name: string;
    type: string;
    ip?: string;
    status: string;
    hint?: string;
    is_current_host?: boolean;
  }>;
}

export interface FileTreeItem {
  name: string;
  path: string;
  type: 'file' | 'directory';
  size?: number;
  extension?: string;
  children?: FileTreeItem[];
}

// --- Fase 6: agenti personalizzati -------------------------------------------

export interface CustomAgent {
  id: string;
  name: string;
  purpose: string;
  tasks: string[];
  schedule: 'off' | 'daily' | 'weekly';
  schedule_time: string;
  schedule_day: number;
  enabled: number;
  access_level: 'sandbox' | 'standard' | 'full';
  voice?: string;
  runtime?: AgentRuntimeConfig;
  unread_count?: number;
  last_run_at: string | null;
  created_at: string;
}

export interface AgentRun {
  id: string;
  agent_id: string;
  status: 'running' | 'ok' | 'error';
  trigger: 'manual' | 'schedule';
  started_at: string;
  finished_at: string | null;
  output: string | null;
}

export interface AgentMessage {
  id: string;
  agent_id: string;
  role: 'user' | 'assistant';
  content: string;
  created_at: string;
}

export interface AgentInteraction {
  id: string;
  from_agent: string;
  to_agent: string;
  message: string;
  reply: string | null;
  created_at: string;
}
