import React from 'react';
import {
  Bot,
  Edit2,
  FolderGit2,
  Image as ImageIcon,
  MessageSquare,
  Plus,
  Server,
  Settings,
  Smartphone,
  Trash2,
  X,
} from 'lucide-react';
import type { Conversation, GlobalSettings, ModelItem, ServerStatus } from '../types';
import type { ClientHardwareInfo } from '../lib/webllm';
import { useI18n } from '../lib/i18n';
import { GeminiSparkle } from './GeminiSparkle';

interface SidebarProps {
  sidebarOpen: boolean;
  setSidebarOpen: (open: boolean) => void;
  activeTab: 'chat' | 'media' | 'projects' | 'agents' | 'settings';
  setActiveTab: (tab: 'chat' | 'media' | 'projects' | 'agents' | 'settings') => void;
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
}: SidebarProps) {
  const { t, lang, setLang } = useI18n();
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
        className={`fixed md:static inset-y-0 left-0 z-50 flex w-72 flex-col border-r border-[#E2DDD4] bg-white transition-transform duration-300 ease-in-out md:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        {/* BRAND / GPU STATUS */}
        <div className="safe-top-padding p-4 border-b border-[#E2DDD4]">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#EFECE6] border border-[#E2DDD4]">
                <GeminiSparkle size="sm" />
              </div>
              <div>
                <h1 className="font-semibold text-sm tracking-tight text-zinc-900">OmniLocal</h1>
                <p className="text-[11px] text-zinc-500">
                  {status?.context_size ? `${Math.round(status.context_size / 1024)}K ctx` : `${Math.round((settings.context_window || 51200) / 1024)}K ctx`} • {t('tagLocal')}
                </p>
              </div>
            </div>
            <button
              onClick={() => setSidebarOpen(false)}
              className="p-1.5 rounded-full text-zinc-500 hover:text-zinc-900 hover:bg-[#EFECE6] md:hidden"
            >
              <X className="h-5 w-5" />
            </button>
          </div>

          {/* TELEMETRIA HARDWARE COMPATTA */}
          <div className="mt-3 rounded-2xl bg-[#F7F5F0] p-2.5 border border-[#E2DDD4] text-xs space-y-2">
            <div className="flex items-center justify-between pb-1 border-b border-[#E2DDD4]">
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => {
                    setDeviceTarget('device');
                    if (deviceModels.length > 0) setSelectedModel(deviceModels[0].id);
                  }}
                  className={`px-2 py-0.5 rounded text-[10px] font-semibold transition-colors cursor-pointer ${
                    deviceTarget === 'device'
                      ? 'bg-emerald-600/15 text-emerald-800 border border-emerald-600/30'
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
                      ? 'bg-blue-600/12 text-blue-700 border border-blue-600/30'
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
                <div className="w-full bg-[#E2DDD4] h-1.5 rounded-full overflow-hidden my-1">
                  <div
                    className="bg-gradient-to-r from-emerald-600 to-blue-600 h-full rounded-full transition-all duration-500"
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
                    <span className="h-2 w-2 rounded-full bg-blue-600 animate-pulse" />
                    {serverGpuName} ({serverGpuVram})
                  </span>
                  <span className="text-[10px] text-zinc-500 font-mono">
                    {status?.gpu?.memory_used_mb ? `${(status.gpu.memory_used_mb / 1024).toFixed(1)} GB` : '0 GB'}
                  </span>
                </div>
                <div className="w-full bg-[#E2DDD4] h-1.5 rounded-full overflow-hidden my-1">
                  <div
                    className="bg-[#2563EB] h-full rounded-full transition-all duration-500"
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

        {/* NAV TABS */}
        <div className="p-2.5 space-y-1">
          <button
            onClick={() => { setActiveTab('chat'); setSidebarOpen(false); }}
            className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-full text-sm font-medium transition-colors ${
              activeTab === 'chat'
                ? 'bg-blue-600/12 text-blue-700 font-semibold'
                : 'text-zinc-600 hover:text-zinc-900 hover:bg-[#EFECE6]'
            }`}
          >
            <MessageSquare className="h-4 w-4" />
            {t('navChat')}
          </button>
          <button
            onClick={() => { setActiveTab('media'); setSidebarOpen(false); }}
            className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-full text-sm font-medium transition-colors ${
              activeTab === 'media'
                ? 'bg-blue-600/12 text-blue-700 font-semibold'
                : 'text-zinc-600 hover:text-zinc-900 hover:bg-[#EFECE6]'
            }`}
          >
            <ImageIcon className="h-4 w-4" />
            {t('navMedia')}
          </button>
          <button
            onClick={() => { setActiveTab('projects'); setSidebarOpen(false); }}
            className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-full text-sm font-medium transition-colors cursor-pointer ${
              activeTab === 'projects'
                ? 'bg-blue-600/12 text-blue-700 font-semibold'
                : 'text-zinc-600 hover:text-zinc-900 hover:bg-[#EFECE6]'
            }`}
          >
            <FolderGit2 className="h-4 w-4" />
            {t('navProjects')}
          </button>
          <button
            onClick={() => { setActiveTab('agents'); setSidebarOpen(false); }}
            className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-full text-sm font-medium transition-colors cursor-pointer ${
              activeTab === 'agents'
                ? 'bg-blue-600/12 text-blue-700 font-semibold'
                : 'text-zinc-600 hover:text-zinc-900 hover:bg-[#EFECE6]'
            }`}
          >
            <Bot className="h-4 w-4" />
            {t('navAgents')}
          </button>
          <button
            onClick={() => { setActiveTab('settings'); setSidebarOpen(false); }}
            className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-full text-sm font-medium transition-colors cursor-pointer ${
              activeTab === 'settings'
                ? 'bg-blue-600/12 text-blue-700 font-semibold'
                : 'text-zinc-600 hover:text-zinc-900 hover:bg-[#EFECE6]'
            }`}
          >
            <span className="flex items-center gap-3">
              <Settings className="h-4 w-4" />
              {t('navSettings')}
            </span>
            <span className="text-[10px] text-blue-700 bg-blue-600/10 px-2 py-0.5 rounded-full font-mono">
              {Math.round((settings.context_window || 51200) / 1024)}K
            </span>
          </button>
        </div>

        {/* NUOVA CHAT */}
        <div className="px-3 pt-1">
          <button
            onClick={onNewChat}
            className="w-full flex items-center justify-center gap-2 rounded-full bg-[#18181B] hover:bg-zinc-800 px-4 py-2.5 text-sm font-medium text-white shadow-xs transition-colors cursor-pointer"
          >
            <Plus className="h-4 w-4" />
            {t('newChat')}
          </button>
        </div>

        {/* CRONOLOGIA CHAT (raggruppata per progetto, stile Strata) */}
        <div className="flex-1 overflow-y-auto px-2 py-3 space-y-1">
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
                    ? 'bg-[#EFECE6] text-zinc-900 font-semibold'
                    : 'text-zinc-600 hover:bg-[#EFECE6]/70 hover:text-zinc-900'
                }`}
              >
                <div className="flex items-center gap-2 overflow-hidden pr-6">
                  {conv.project_id
                    ? <FolderGit2 className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                    : <MessageSquare className="h-3.5 w-3.5 shrink-0 text-zinc-400 group-hover:text-zinc-700" />}
                  {editingTitleId === conv.id ? (
                    <input
                      type="text"
                      value={editTitleValue}
                      onChange={e => setEditTitleValue(e.target.value)}
                      onKeyDown={e => e.key === 'Enter' && onSaveTitle(conv.id)}
                      onBlur={() => onSaveTitle(conv.id)}
                      autoFocus
                      className="w-full bg-white px-1 py-0.5 text-xs text-zinc-900 rounded-sm border border-blue-600 outline-none"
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
                    className="p-1 text-zinc-500 hover:text-zinc-900 hover:bg-[#E5E0D6] rounded-sm"
                    title={t('rename')}
                  >
                    <Edit2 className="h-3 w-3" />
                  </button>
                  <button
                    onClick={e => onDeleteConversation(conv.id, e)}
                    className="p-1 text-zinc-500 hover:text-red-600 hover:bg-[#E5E0D6] rounded-sm"
                    title={t('delete')}
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              </div>
            );
            return (
              <>
                {groups.map(g => (
                  <React.Fragment key={g.id}>
                    <div className="px-2 pt-2 pb-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-400 flex items-center gap-1">
                      <FolderGit2 className="h-3 w-3 text-amber-600 shrink-0" />
                      <span className="truncate">{g.name}</span>
                    </div>
                    {g.convs.map(renderConv)}
                  </React.Fragment>
                ))}
                <div className="px-2 pt-2 pb-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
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

        {/* FOOTER DISPOSITIVO */}
        <div className="safe-bottom-padding p-3 border-t border-[#E2DDD4] text-[11px] text-zinc-500 flex items-center justify-between">
          <span className="flex items-center gap-1.5">
            {deviceTarget === 'device' ? (
              <>
                <Smartphone className="h-3.5 w-3.5 text-blue-600" />
                <span className="text-blue-700 font-medium">{clientDevice.short} {t('localDevice')} (~{phoneRam.modelGb} GB RAM)</span>
              </>
            ) : (
              <>
                <Server className="h-3.5 w-3.5 text-emerald-600" />
                <span>{serverGpuName} {t('online')}</span>
              </>
            )}
          </span>
          <span className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => setLang(lang === 'it' ? 'en' : 'it')}
              className="px-2.5 py-1 rounded-full border border-[#E2DDD4] hover:bg-[#EFECE6] font-mono font-semibold text-[11px] text-zinc-600 cursor-pointer"
              title={lang === 'it' ? 'Passa a English' : 'Passa a Italiano'}
            >
              {lang === 'it' ? 'IT' : 'EN'}
            </button>
            <span className="text-zinc-400">v2.7.3</span>
          </span>
        </div>
      </aside>
    </>
  );
}
