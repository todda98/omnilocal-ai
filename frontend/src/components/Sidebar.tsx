import React from 'react';
import {
  Bot,
  Boxes,
  ChevronDown,
  Database,
  DatabaseBackup,
  Download,
  Edit2,
  FolderGit2,
  Image as ImageIcon,
  MessageSquare,
  MoreHorizontal,
  QrCode,
  Search,
  Server,
  Settings,
  Trash2,
  X,
} from 'lucide-react';
import type { AppTab, Conversation, GlobalSettings, ModelItem, ServerStatus } from '../types';
import type { ClientHardwareInfo } from '../lib/webllm';
import { useI18n } from '../lib/i18n';
import { GeminiSparkle } from './GeminiSparkle';

interface SidebarProps {
  sidebarOpen: boolean;
  setSidebarOpen: (open: boolean) => void;
  activeTab: AppTab;
  setActiveTab: (tab: AppTab) => void;
  status: ServerStatus | null;
  settings: GlobalSettings;
  serverOnline: boolean;
  deviceTarget: 'server' | 'device' | 'hybrid';
  setDeviceTarget: (t: 'server' | 'device' | 'hybrid') => void;
  deviceModels: ModelItem[];
  models: ModelItem[];
  setSelectedModel: (id: string) => void;
  pickBestServerModelId: (list: ModelItem[]) => string;
  clientDevice: ClientHardwareInfo;
  phoneRam: { modelName: string; modelGb: string; totalUsedGb: string; totalRamGb: number; pct: number };
  serverGpuName: string;
  serverGpuVram: string;
  conversations: Conversation[];
  activeConvId: string | null;
  editingTitleId: string | null;
  setEditingTitleId: (id: string | null) => void;
  editTitleValue: string;
  setEditTitleValue: (v: string) => void;
  onNewChat: () => void;
  onLoadConversation: (id: string) => void;
  onSaveTitle: (id: string) => void;
  onDeleteConversation: (id: string, e: React.MouseEvent) => void;
  onOpenPersonaInChat?: (personaId: string) => void;
  onOpenSettingsModal?: () => void;
  onManagePersona?: (personaId: string) => void;
}

export function Sidebar({
  sidebarOpen,
  setSidebarOpen,
  activeTab,
  setActiveTab,
  status,
  settings,
  serverOnline,
  deviceTarget,
  setDeviceTarget,
  deviceModels,
  models,
  setSelectedModel,
  pickBestServerModelId,
  clientDevice,
  phoneRam,
  serverGpuName,
  serverGpuVram,
  conversations,
  activeConvId,
  editingTitleId,
  setEditingTitleId,
  editTitleValue,
  setEditTitleValue,
  onNewChat,
  onLoadConversation,
  onSaveTitle,
  onDeleteConversation,
  onOpenPersonaInChat,
  onOpenSettingsModal,
  onManagePersona,
}: SidebarProps) {
  const { t, lang, setLang } = useI18n();
  // Sottomenu espandibili (stile Unsloth: "Immagini" / "Altro → Audio")
  const [agentsMenuOpen, setAgentsMenuOpen] = React.useState(false);
  const [moreMenuOpen, setMoreMenuOpen] = React.useState(false);
  const goToSettingsSection = (sectionId: string) => {
    setActiveTab('settings');
    setSidebarOpen(false);
    setTimeout(
      () => document.getElementById(sectionId)?.scrollIntoView({ behavior: 'smooth', block: 'start' }),
      90,
    );
  };
  const navItemCls = (active: boolean) =>
    `w-full flex items-center gap-3 px-3.5 py-2 rounded-full text-sm transition-colors cursor-pointer ${
      active
        ? 'bg-[#F1EFE9] text-zinc-900 font-medium'
        : 'text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA]'
    }`;
  const subItemCls =
    'w-full flex items-center gap-2.5 pl-11 pr-3 py-1.5 rounded-full text-[13px] text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA] transition-colors cursor-pointer text-left';
  return (
    <>
      {/* SIDEBAR OVERLAY MOBILE */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-zinc-900/40 backdrop-blur-xs md:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* SIDEBAR (ALABASTER CERAMIC SURFACE) */}
      <aside
        className={`fixed md:static inset-y-0 left-0 z-50 flex w-72 flex-col border-r border-[#ECE9E2] bg-white transition-transform duration-300 ease-in-out md:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        {/* BRAND / GPU STATUS */}
        <div className="safe-top-padding p-4 border-b border-[#ECE9E2]">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#F3F1EA] border border-[#ECE9E2]">
                <GeminiSparkle size="sm" />
              </div>
              <div>
                <h1 className="font-semibold text-sm tracking-tight text-zinc-900">OmniLocal</h1>
                <p className="text-[11px] text-zinc-500">
                  {status?.context_size ? `${Math.round(status.context_size / 1024)}K ctx` : `${Math.round((settings.context_window || 51200) / 1024)}K ctx`} • {t('tagLocal')}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => { setActiveTab('settings'); setSidebarOpen(false); }}
                className="p-1.5 rounded-full text-zinc-500 hover:text-zinc-900 hover:bg-[#F3F1EA] cursor-pointer"
                title="Cerca nelle impostazioni"
              >
                <Search className="h-4 w-4" />
              </button>
              <button
                onClick={() => setSidebarOpen(false)}
                className="p-1.5 rounded-full text-zinc-500 hover:text-zinc-900 hover:bg-[#F3F1EA] md:hidden"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
          </div>

          {/* TELEMETRIA HARDWARE COMPATTA */}
          <div className="mt-3 rounded-2xl bg-[#FBFAF7] p-2.5 border border-[#ECE9E2] text-xs space-y-2">
            <div className="flex items-center justify-between pb-1 border-b border-[#ECE9E2]">
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => {
                    setDeviceTarget('device');
                    if (deviceModels.length > 0) setSelectedModel(deviceModels[0].id);
                  }}
                  className={`px-2 py-0.5 rounded text-[10px] font-semibold transition-colors cursor-pointer ${
                    deviceTarget === 'device'
                      ? 'bg-zinc-900 text-white'
                      : 'text-zinc-500 hover:text-zinc-900'
                  }`}
                >
                  📱 {clientDevice.short}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setDeviceTarget('server');
                    const best = pickBestServerModelId(models);
                    if (best) setSelectedModel(best);
                  }}
                  className={`px-2 py-0.5 rounded text-[10px] font-semibold transition-colors cursor-pointer ${
                    deviceTarget === 'server'
                      ? 'bg-zinc-900 text-white'
                      : 'text-zinc-500 hover:text-zinc-900'
                  }`}
                >
                  🖥️ {serverGpuName}
                </button>
              </div>
              <span className="text-[10px] text-zinc-500 font-mono">
                {deviceTarget === 'device' ? clientDevice.tag : (status?.gpu?.temp_c ? `${status.gpu.temp_c}°C` : '40°C')}
              </span>
            </div>

            {deviceTarget === 'device' ? (
              <div>
                <div className="flex items-center justify-between text-zinc-800 font-medium mb-1">
                  <span className="flex items-center gap-1.5 text-[11px] text-emerald-700 truncate max-w-[140px]">
                    <span className="h-2 w-2 rounded-full bg-emerald-600 animate-pulse" />
                    {clientDevice.npu}
                  </span>
                  <span className="text-[10px] text-zinc-500 font-mono">~{phoneRam.modelGb} GB Modello</span>
                </div>
                <div className="w-full bg-[#ECE9E2] h-1.5 rounded-full overflow-hidden my-1">
                  <div
                    className="bg-zinc-900 h-full rounded-full transition-all duration-500"
                    style={{ width: `${phoneRam.pct}%` }}
                  />
                </div>
                <div className="flex justify-between text-[10px] text-zinc-500 font-mono">
                  <span>RAM: {phoneRam.totalUsedGb} / {phoneRam.totalRamGb} GB</span>
                  <span className="text-emerald-700 font-semibold">100% Locale</span>
                </div>
              </div>
            ) : (
              <div>
                <div className="flex items-center justify-between text-zinc-800 font-medium mb-1">
                  <span className="flex items-center gap-1.5 text-[11px] truncate max-w-[150px]">
                    <span className="h-2 w-2 rounded-full bg-zinc-900 animate-pulse" />
                    {serverGpuName} ({serverGpuVram})
                  </span>
                  <span className="text-[10px] text-zinc-500 font-mono">
                    {status?.gpu?.memory_used_mb ? `${(status.gpu.memory_used_mb / 1024).toFixed(1)} GB` : '0 GB'}
                  </span>
                </div>
                <div className="w-full bg-[#ECE9E2] h-1.5 rounded-full overflow-hidden my-1">
                  <div
                    className="bg-zinc-900 h-full rounded-full transition-all duration-500"
                    style={{
                      width: `${status && status.gpu.memory_total_mb > 0 ? Math.round((status.gpu.memory_used_mb / status.gpu.memory_total_mb) * 100) : 50}%`,
                    }}
                  />
                </div>
                <div className="flex justify-between text-[10px] text-zinc-500">
                  <span>VRAM: {status ? Math.round(status.gpu.memory_used_mb / 1024) : 0} / {status?.gpu?.memory_total_mb ? Math.round(status.gpu.memory_total_mb / 1024) : 32} GB</span>
                  <span className={serverOnline ? 'text-emerald-700 font-semibold' : 'text-zinc-500'}>{serverOnline ? 'Online' : 'Offline'}</span>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* NAV PRINCIPALE — stile Unsloth: Nuova chat in testa, voci con sottomenu espandibili */}
        <div className="p-2.5 space-y-0.5">
          <button
            type="button"
            onClick={() => { onNewChat(); setSidebarOpen(false); }}
            className={navItemCls(false)}
          >
            <Edit2 className="h-4 w-4 shrink-0" />
            {t('newChat')}
          </button>
          <button
            type="button"
            onClick={() => { setActiveTab('chat'); setSidebarOpen(false); }}
            className={navItemCls(activeTab === 'chat')}
          >
            <MessageSquare className="h-4 w-4 shrink-0" />
            {t('navChat')}
          </button>
          <button
            type="button"
            onClick={() => { setActiveTab('hub'); setSidebarOpen(false); }}
            className={navItemCls(activeTab === 'hub')}
          >
            <Boxes className="h-4 w-4 shrink-0" />
            Hub dei modelli
          </button>
          <button
            type="button"
            onClick={() => { setActiveTab('media'); setSidebarOpen(false); }}
            className={navItemCls(activeTab === 'media')}
          >
            <ImageIcon className="h-4 w-4 shrink-0" />
            {t('navMedia')}
          </button>
          <button
            type="button"
            onClick={() => { setActiveTab('projects'); setSidebarOpen(false); }}
            className={navItemCls(activeTab === 'projects')}
          >
            <FolderGit2 className="h-4 w-4 shrink-0" />
            {t('navProjects')}
          </button>

          {/* Agenti: voce principale + sottomenu con i profili (@tag) */}
          <div>
            <div className={navItemCls(activeTab === 'agents')}>
              <button
                type="button"
                className="flex items-center gap-3 flex-1 min-w-0 cursor-pointer text-left"
                onClick={() => { setActiveTab('agents'); setSidebarOpen(false); }}
              >
                <Bot className="h-4 w-4 shrink-0" />
                <span className="truncate">{t('navAgents')}</span>
              </button>
              <button
                type="button"
                aria-label="Sottomenu agenti"
                onClick={() => setAgentsMenuOpen(v => !v)}
                className="p-0.5 text-zinc-400 hover:text-zinc-800 cursor-pointer shrink-0"
              >
                <ChevronDown className={`h-4 w-4 transition-transform ${agentsMenuOpen ? 'rotate-180' : ''}`} />
              </button>
            </div>
            {agentsMenuOpen && (
              <div className="mt-0.5 space-y-0.5 max-h-64 overflow-y-auto pr-0.5 pb-0.5">
                {(status?.personas || []).filter(p => p.id !== 'default').map(p => (
                  <div key={p.id} className="flex items-center pr-1">
                    <button
                      type="button"
                      title={p.label}
                      className="flex items-center gap-2.5 flex-1 min-w-0 pl-9 pr-1 py-1.5 rounded-full text-[13px] text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA] transition-colors cursor-pointer text-left"
                      onClick={() => {
                        if (onOpenPersonaInChat) onOpenPersonaInChat(p.id);
                        else setActiveTab('agents');
                        setSidebarOpen(false);
                      }}
                    >
                      <Bot className="h-3.5 w-3.5 shrink-0 text-zinc-400" />
                      <span className="truncate">{p.label}</span>
                      <span className="ml-auto text-[10px] text-zinc-400 font-mono max-sm:hidden">@{p.id}</span>
                    </button>
                    <button
                      type="button"
                      className="p-1.5 rounded-full text-zinc-400 hover:text-zinc-900 hover:bg-[#F3F1EA] transition-colors cursor-pointer shrink-0"
                      title={`Gestisci ${p.label}: memorie, stile, umore, voce`}
                      aria-label={`Gestisci ${p.label}`}
                      onClick={() => {
                        onManagePersona?.(p.id);
                        setSidebarOpen(false);
                      }}
                    >
                      <Settings className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Altro: sottomenu rapido alle sezioni chiave (come "Altro → Audio" in Unsloth) */}
          <div>
            <button
              type="button"
              onClick={() => setMoreMenuOpen(v => !v)}
              className={navItemCls(activeTab === 'settings')}
            >
              <MoreHorizontal className="h-4 w-4 shrink-0" />
              <span className="flex-1 text-left">Altro</span>
              <ChevronDown className={`h-4 w-4 text-zinc-400 transition-transform ${moreMenuOpen ? 'rotate-180' : ''}`} />
            </button>
            {moreMenuOpen && (
              <div className="mt-0.5 space-y-0.5 max-h-64 overflow-y-auto pr-0.5 pb-0.5">
                <button type="button" className={subItemCls} onClick={() => { setActiveTab('settings'); setSidebarOpen(false); }}>
                  <Settings className="h-3.5 w-3.5 shrink-0 text-zinc-400" /> Impostazioni
                </button>
                <button type="button" className={subItemCls} onClick={() => goToSettingsSection('sec-apk')}>
                  <Download className="h-3.5 w-3.5 shrink-0 text-zinc-400" /> Aggiorna app
                </button>
                <button type="button" className={subItemCls} onClick={() => goToSettingsSection('sec-memoria')}>
                  <Database className="h-3.5 w-3.5 shrink-0 text-zinc-400" /> Memoria
                </button>
                <button type="button" className={subItemCls} onClick={() => goToSettingsSection('sec-connessioni')}>
                  <Server className="h-3.5 w-3.5 shrink-0 text-zinc-400" /> Connessioni esterne
                </button>
                <button type="button" className={subItemCls} onClick={() => goToSettingsSection('sec-server')}>
                  <QrCode className="h-3.5 w-3.5 shrink-0 text-zinc-400" /> Pairing telefono
                </button>
                <button type="button" className={subItemCls} onClick={() => goToSettingsSection('sec-backup')}>
                  <DatabaseBackup className="h-3.5 w-3.5 shrink-0 text-zinc-400" /> Backup
                </button>
              </div>
            )}
          </div>
        </div>

        {/* CRONOLOGIA CHAT (raggruppata per progetto, stile Strata) */}
        <div className="flex-1 min-h-0 overflow-y-auto px-2 py-3 space-y-1">
          {(() => {
            const groups: { id: string; name: string; convs: Conversation[] }[] = [];
            const plain: Conversation[] = [];
            for (const conv of conversations) {
              if (conv.project_id) {
                let g = groups.find(x => x.id === conv.project_id);
                if (!g) {
                  g = {
                    id: conv.project_id,
                    name: conv.project_name ||
                      (conv.title.startsWith('Progetto: ') ? conv.title.slice(9) : conv.title),
                    convs: [],
                  };
                  groups.push(g);
                }
                g.convs.push(conv);
              } else {
                plain.push(conv);
              }
            }
            const renderConv = (conv: Conversation) => (
              <div
                key={conv.id}
                onClick={() => onLoadConversation(conv.id)}
                className={`group relative flex items-center justify-between rounded-lg px-2.5 py-2 text-sm cursor-pointer transition-colors ${
                  activeConvId === conv.id
                    ? 'bg-[#F3F1EA] text-zinc-900 font-semibold'
                    : 'text-zinc-600 hover:bg-[#F3F1EA]/70 hover:text-zinc-900'
                }`}
              >
                <div className="flex items-center gap-2 overflow-hidden pr-6">
                  {conv.project_id
                    ? <FolderGit2 className="h-3.5 w-3.5 shrink-0 text-zinc-400" />
                    : <MessageSquare className="h-3.5 w-3.5 shrink-0 text-zinc-400 group-hover:text-zinc-700" />}
                  {editingTitleId === conv.id ? (
                    <input
                      type="text"
                      value={editTitleValue}
                      onChange={e => setEditTitleValue(e.target.value)}
                      onKeyDown={e => e.key === 'Enter' && onSaveTitle(conv.id)}
                      onBlur={() => onSaveTitle(conv.id)}
                      autoFocus
                      className="w-full bg-white px-1 py-0.5 text-xs text-zinc-900 rounded-sm border border-zinc-400 outline-none"
                      onClick={e => e.stopPropagation()}
                    />
                  ) : (
                    <span className="truncate text-xs">{conv.title}</span>
                  )}
                </div>

                <div className="absolute right-1 flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity">
                  <button
                    onClick={e => {
                      e.stopPropagation();
                      setEditingTitleId(conv.id);
                      setEditTitleValue(conv.title);
                    }}
                    className="p-1 text-zinc-500 hover:text-zinc-900 hover:bg-[#ECE9E2] rounded-sm"
                    title={t('rename')}
                  >
                    <Edit2 className="h-3 w-3" />
                  </button>
                  <button
                    onClick={e => onDeleteConversation(conv.id, e)}
                    className="p-1 text-zinc-500 hover:text-red-600 hover:bg-[#ECE9E2] rounded-sm"
                    title={t('delete')}
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              </div>
            );
            return (
              <>
                {groups.length > 0 && (
                  <div className="px-2 pt-1 pb-1 text-[12px] text-zinc-400">Progetti</div>
                )}
                {groups.map(g => (
                  <React.Fragment key={g.id}>
                    <div className="px-2 pt-1.5 pb-1 text-[13px] font-medium text-zinc-700 flex items-center gap-1.5">
                      <FolderGit2 className="h-3.5 w-3.5 text-zinc-400 shrink-0" />
                      <span className="truncate">{g.name}</span>
                    </div>
                    {g.convs.map(renderConv)}
                  </React.Fragment>
                ))}
                <div className="px-2 pt-3 pb-1 text-[12px] text-zinc-400">
                  {t('history')}
                </div>
                {plain.map(renderConv)}
                {conversations.length === 0 && (
                  <p className="px-3 py-4 text-center text-xs text-zinc-400 italic">
                    {t('noChats')}
                  </p>
                )}
              </>
            );
          })()}
        </div>

        {/* FOOTER UTENTE — stile Unsloth: avatar + nome/stato, lingua, ingranaggio */}
        <div className="safe-bottom-padding px-3 py-2.5 border-t border-[#ECE9E2] flex items-center gap-2.5">
          <div className="relative shrink-0">
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-zinc-900 text-white text-xs font-semibold">
              O
            </div>
            <span className={`absolute bottom-0 right-0 h-2.5 w-2.5 rounded-full border-2 border-white ${serverOnline ? 'bg-emerald-500' : 'bg-zinc-300'}`} />
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[13px] font-medium text-zinc-900 truncate">
              {deviceTarget === 'device' ? clientDevice.short : serverGpuName}
            </div>
            <div className="text-[11px] text-zinc-400 truncate">
              OmniLocal · {serverOnline ? t('online') : 'Offline'} · v2.7.10
            </div>
          </div>
          <button
            type="button"
            onClick={() => setLang(lang === 'it' ? 'en' : 'it')}
            className="px-2 py-1 rounded-full border border-[#ECE9E2] hover:bg-[#F3F1EA] font-mono font-semibold text-[11px] text-zinc-600 cursor-pointer shrink-0"
            title={lang === 'it' ? 'Passa a English' : 'Passa a Italiano'}
          >
            {lang === 'it' ? 'IT' : 'EN'}
          </button>
          <button
            type="button"
            onClick={() => onOpenSettingsModal?.()}
            className="p-1.5 rounded-full text-zinc-500 hover:text-zinc-900 hover:bg-[#F3F1EA] cursor-pointer shrink-0"
            title="Impostazioni rapide"
          >
            <Settings className="h-4 w-4" />
          </button>
        </div>
      </aside>
    </>
  );
}
