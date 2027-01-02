/**
 * Tipi condivisi del client OmniLocal AI.
 * Estratti da App.tsx (Fase 1 refactor) — nessuna logica, solo tipi.
 */

export type AppTab =
  | 'chat'
  | 'apps'
  | 'hub'
  | 'media'
  | 'cad'
  | 'projects'
  | 'agents'
  | 'team'
  | 'pantry'
  | 'health'
  | 'dashboard'
  | 'programs'
  | 'calendar'
  | 'wardrobe'
  | 'journal'
  | 'profile'
  | 'settings';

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
  workspace_path?: string;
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

export interface DeliverableItem {
  path: string;
  label: string;
  kind?: 'file' | 'report' | 'app' | 'image' | 'command' | string;
  summary?: string;
}

export interface Message {
  id: string;
  conversation_id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  reasoning_content?: string | null;
  tool_events?: ToolEvent[];
  plan_steps?: PlanStepItem[];
  deliverables?: DeliverableItem[];
  feedback?: 'up' | 'down' | null;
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
  adaptive_profile?: {
    archetype: string;
    local_only: boolean;
    wake_briefing_due: boolean;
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
  sampling_preset?: 'auto' | 'precise' | 'balanced' | 'creative' | 'custom';
  top_p?: string;
  min_p?: string;
  top_k?: string;
  repeat_penalty?: string;
  presence_penalty?: string;
  auxiliary_model?: string;
  auxiliary_provider?: string;
  sandbox_mode?: 'read-only' | 'workspace-write' | 'full-access';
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
  wake_briefing_enabled?: 'on' | 'off';
  wake_briefing_time?: string;
  user_city?: string;
  active_profile_preset?: string;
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
  media_type?: 'image' | 'video' | '3d' | string;
  colab_only?: boolean;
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
  glb_filename?: string;
  glb_url?: string;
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
  local_only?: boolean;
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

// --- Adaptive Personal OS & Hybrid Engine ----------------------------------

export type ProfileArchetype =
  | 'athlete'
  | 'musician'
  | 'entrepreneur'
  | 'student'
  | 'creative'
  | 'balanced'
  | 'custom'
  | string;

export interface AdaptiveRole {
  id: string;
  label: string;
  category: string;
  priority_weight: number;
  cadence_target_per_week: number;
  keywords: string[];
}

export interface AdaptivePreferences {
  briefing_tone?: string;
  briefing_time?: string;
  wake_briefing_enabled?: boolean;
  city?: string;
  style_preferences?: string[];
  active_modules?: string[];
  hidden_modules?: string[];
  terminology_overrides?: Record<string, string>;
}

export interface AdaptiveSignalWeights {
  sleep: number;
  recovery: number;
  activity: number;
  calendar_load: number;
  craft_cadence: number;
  wardrobe_weather: number;
  gift_lookahead: number;
  [key: string]: number;
}

export interface AdaptiveUiMetric {
  id: string;
  label_en: string;
  label_it: string;
  value?: string | number;
  unit?: string;
}

export interface AdaptiveUiManifest {
  owner_id: string;
  archetype: ProfileArchetype;
  display_role_summary: string;
  briefing_tone: string;
  module_priority: string[];
  hidden_modules: string[];
  dashboard_cards: string[];
  key_metrics: AdaptiveUiMetric[];
  terminology: Record<string, string>;
  signal_weights: AdaptiveSignalWeights;
}

export interface AdaptiveProfile {
  owner_id: string;
  archetype: ProfileArchetype;
  local_only: boolean;
  roles: AdaptiveRole[];
  goals: Array<string | Record<string, any>>;
  preferences: AdaptivePreferences;
  signal_weights: AdaptiveSignalWeights;
  ui_overrides?: Record<string, any>;
  updated_at?: string;
  created_at?: string;
}

export interface SignalHistoryItem {
  id: string;
  owner_id: string;
  date: string;
  signal_type: string;
  delta: number;
  new_weight: number;
  reason: string;
  created_at: string;
}

export interface DecisionFactor {
  name: string;
  score?: number;
  weight?: number;
  value?: string | number | boolean;
  detail?: string;
}

export interface DecisionTrace {
  engine_mode: string;
  latency_ms: number;
  deterministic_factors: DecisionFactor[];
  ai_augmented: boolean;
  ai_fallback_reason?: string | null;
  confidence?: number;
}

export interface EnergyOverloadWarning {
  kind: string;
  severity: string;
  message_en: string;
  message_it: string;
}

export interface EnergyBudgetInsight {
  energy_envelope: number;
  physical_budget: number;
  cognitive_budget: number;
  creative_budget: number;
  readiness_index?: number;
  rhythm_index?: number;
  load_index?: number;
  calendar_load_cost?: number;
  recommended_focus_window?: string;
  overload_warnings: Array<EnergyOverloadWarning | string>;
  trace?: DecisionTrace;
}

export interface PrepCascadeStep {
  id?: string;
  kind: string;
  event_id?: string;
  event_title?: string;
  source_event?: string;
  due_at?: string;
  title_en?: string;
  title_it?: string;
  detail_en?: string;
  detail_it?: string;
  title?: string;
  detail?: string;
  priority?: string;
  action_tab?: string;
  items?: string[];
}

export interface PrepCascadesPayload {
  cascades: PrepCascadeStep[];
  count?: number;
  horizon_hours?: number;
  trace?: DecisionTrace;
}

export interface CraftCadenceItem {
  role_id?: string;
  id?: string;
  label: string;
  category: string;
  priority_weight?: number;
  sessions_last_7d: number;
  sessions_last_30d?: number;
  target_per_week: number;
  streak_days: number;
  momentum_score: number;
  drift_days: number;
  decay_risk?: string;
  status: 'on_track' | 'warming_up' | 'drifting' | 'resting' | string;
}

export interface CraftCadencePayload {
  roles: CraftCadenceItem[];
  overall_momentum?: number;
  trace?: DecisionTrace;
}

export interface GiftMemoryEvidence {
  source?: string;
  date?: string;
  snippet: string;
  score?: number;
  matched_tokens?: string[];
}

export interface GiftMemoryLink {
  occasion_id: string;
  person_name: string;
  relationship?: string;
  occasion_type: string;
  month_day?: string;
  days_until: number;
  budget_hint?: string;
  evidence?: GiftMemoryEvidence[];
  evidence_snippets?: string[];
  candidate_gifts?: string[];
  gift_ideas?: string[];
}

export interface GiftLinksPayload {
  links: GiftMemoryLink[];
  upcoming_occasions_count?: number;
  trace?: DecisionTrace;
}

export interface HybridInsightsResponse {
  owner_id?: string;
  archetype?: string;
  local_only?: boolean;
  indirect_indices?: {
    readiness_index?: number;
    rhythm_index?: number;
    load_index?: number;
    observed_signals_count?: number;
  };
  energy_budget?: EnergyBudgetInsight;
  prep_cascades?: PrepCascadesPayload | PrepCascadeStep[];
  craft_cadence?: CraftCadencePayload | CraftCadenceItem[];
  gift_links?: GiftLinksPayload | GiftMemoryLink[];
  ui_manifest?: AdaptiveUiManifest;
  trace?: DecisionTrace;
}

export interface CalendarEventItem {
  id: string;
  owner_id?: string;
  uid?: string;
  title: string;
  description: string;
  location: string;
  start_at: string;
  end_at: string;
  all_day: boolean | number;
  category: string;
  recurrence: string;
  reminder_minutes: number;
  source: string;
  dress_code: string;
  energy_cost: number;
}

export interface OccasionPersonItem {
  id: string;
  owner_id?: string;
  person_name: string;
  relationship: string;
  occasion_type: string;
  month_day: string;
  year?: number | null;
  lead_days: number;
  interests: string[];
  notes: string;
  budget_hint: string;
  gift_ideas: string[];
  days_until?: number;
}

export interface WardrobeItem {
  id: string;
  owner_id?: string;
  name: string;
  category: string;
  colors: string[];
  seasons: string[];
  styles: string[];
  warmth: number;
  waterproof: boolean | number;
  clean_status: 'clean' | 'worn' | 'laundry' | string;
  wear_count: number;
  last_worn_at: string;
  image_data_url: string;
  tags: string[];
  notes: string;
}

export interface WardrobeDraft {
  name: string;
  category: string;
  colors: string[];
  seasons: string[];
  styles: string[];
  warmth: number;
  waterproof?: boolean;
  tags: string[];
  notes?: string;
  image_data_url?: string;
  needs_confirmation?: boolean;
}

export interface OutfitSuggestion {
  id?: string;
  occasion_label?: string;
  items: WardrobeItem[];
  item_ids?: string[];
  score: number;
  reason: string;
  weather_summary?: string;
  breakdown?: Record<string, number>;
  trace?: DecisionTrace;
}

export interface IndirectSignalSnapshot {
  id?: string;
  owner_id?: string;
  date: string;
  sleep_min?: number | null;
  sleep_efficiency?: number | null;
  steps?: number | null;
  active_kcal?: number | null;
  workout_min?: number | null;
  resting_hr?: number | null;
  hrv_ms?: number | null;
  calendar_events_count: number;
  calendar_busy_min: number;
  app_turns_count: number;
  craft_minutes: number;
  rhythm_index: number;
  readiness_index: number;
  load_index: number;
  signals?: Record<string, any>;
}

export interface DailyJournalEntry {
  id: string;
  owner_id?: string;
  date: string;
  title: string;
  summary_md: string;
  user_notes: string;
  mood_score?: number | null;
  energy_score?: number | null;
  tags: string[];
  signals_snapshot_id?: string;
  generation_mode: string;
  user_edited: boolean | number;
  created_at?: string;
  updated_at?: string;
}

export interface MorningBriefing {
  id: string;
  owner_id?: string;
  date: string;
  profile_archetype: string;
  tone: string;
  text_md: string;
  spoken_script: string;
  payload?: {
    lang?: string;
    city?: string;
    local_only?: boolean;
    weather?: Record<string, any>;
    outfit?: {
      target_dress_code?: string;
      outfits?: OutfitSuggestion[];
      items?: WardrobeItem[];
    } | null;
    agenda?: CalendarEventItem[];
    indirect_signals?: IndirectSignalSnapshot | null;
    indices?: {
      readiness_index?: number;
      rhythm_index?: number;
      load_index?: number;
    } | null;
    energy_budget?: EnergyBudgetInsight | null;
    prep_cascades?: PrepCascadesPayload | PrepCascadeStep[];
    cascades?: PrepCascadeStep[];
    craft_cadence?: CraftCadencePayload | CraftCadenceItem[];
    gift_nudges?: GiftLinksPayload | GiftMemoryLink[];
    trace?: DecisionTrace;
  };
  tts_voice?: string;
  acknowledged_at?: string;
  created_at?: string;
}
