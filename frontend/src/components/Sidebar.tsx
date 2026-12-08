import React from 'react';
import {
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
import { GeminiSparkle } from './GeminiSparkle';

interface SidebarProps {
  sidebarOpen: boolean;
  setSidebarOpen: (open: boolean) => void;
  activeTab: 'chat' | 'media' | 'projects' | 'settings';
  setActiveTab: (tab: 'chat' | 'media' | 'projects' | 'settings') => void;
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
  return (
    <>
      {/* SIDEBAR OVERLAY MOBILE */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/70 backdrop-blur-xs md:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* SIDEBAR (GEMINI DARK SURFACE) */}
      <aside
        className={`fixed md:static inset-y-0 left-0 z-50 flex w-72 flex-col border-r border-white/[0.06] bg-[#1e1f20] transition-transform duration-300 ease-in-out md:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        {/* BRAND / GPU STATUS */}
        <div className="safe-top-padding p-4 border-b border-white/[0.06]">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#282a2c]">
                <GeminiSparkle size="sm" />
              </div>
              <div>
                <h1 className="font-semibold text-sm tracking-tight text-[#e3e3e3]">OmniLocal</h1>
                <p className="text-[11px] text-[#8e918f]">
                  {status?.context_size ? `${Math.round(status.context_size / 1024)}K ctx` : `${Math.round((settings.context_window || 51200) / 1024)}K ctx`} • Locale & Privato
                </p>
              </div>
            </div>
            <button
              onClick={() => setSidebarOpen(false)}
              className="p-1.5 rounded-full text-[#9aa0a6] hover:text-[#e3e3e3] hover:bg-[#282a2c] md:hidden"
            >
              <X className="h-5 w-5" />
            </button>
          </div>

          {/* TELEMETRIA HARDWARE COMPATTA */}
          <div className="mt-3 rounded-2xl bg-[#131314] p-2.5 border border-white/[0.06] text-xs space-y-2">
            <div className="flex items-center justify-between pb-1 border-b border-zinc-800/60">
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => {
                    setDeviceTarget('device');
                    if (deviceModels.length > 0) setSelectedModel(deviceModels[0].id);
                  }}
                  className={`px-2 py-0.5 rounded text-[10px] font-semibold transition-colors cursor-pointer ${
                    deviceTarget === 'device'
                      ? 'bg-emerald-600/30 text-emerald-300 border border-emerald-500/40'
                      : 'text-zinc-500 hover:text-zinc-300'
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
                      ? 'bg-purple-600/30 text-purple-300 border border-purple-500/40'
                      : 'text-zinc-500 hover:text-zinc-300'
                  }`}
                >
                  🖥️ {serverGpuName}
                </button>
              </div>
              <span className="text-[10px] text-zinc-400 font-mono">
                {deviceTarget === 'device' ? clientDevice.tag : (status?.gpu?.temp_c ? `${status.gpu.temp_c}°C` : '40°C')}
              </span>
            </div>

            {deviceTarget === 'device' ? (
              <div>
                <div className="flex items-center justify-between text-zinc-300 font-medium mb-1">
                  <span className="flex items-center gap-1.5 text-[11px] text-emerald-400 truncate max-w-[140px]">
                    <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
                    {clientDevice.npu}
                  </span>
                  <span className="text-[10px] text-zinc-400 font-mono">~{phoneRam.modelGb} GB Modello</span>
                </div>
                <div className="w-full bg-zinc-800 h-1.5 rounded-full overflow-hidden my-1">
                  <div
                    className="bg-gradient-to-r from-emerald-500 to-cyan-400 h-full rounded-full transition-all duration-500"
                    style={{ width: `${phoneRam.pct}%` }}
                  />
                </div>
                <div className="flex justify-between text-[10px] text-zinc-400 font-mono">
                  <span>RAM: {phoneRam.totalUsedGb} / {phoneRam.totalRamGb} GB</span>
                  <span className="text-emerald-400 font-semibold">100% Locale</span>
                </div>
              </div>
            ) : (
              <div>
                <div className="flex items-center justify-between text-zinc-300 font-medium mb-1">
                  <span className="flex items-center gap-1.5 text-[11px] truncate max-w-[150px]">
                    <span className="h-2 w-2 rounded-full bg-purple-400 animate-pulse" />
                    {serverGpuName} ({serverGpuVram})
                  </span>
                  <span className="text-[10px] text-zinc-400 font-mono">
                    {status?.gpu?.memory_used_mb ? `${(status.gpu.memory_used_mb / 1024).toFixed(1)} GB` : '0 GB'}
                  </span>
                </div>
                <div className="w-full bg-zinc-800 h-1.5 rounded-full overflow-hidden my-1">
                  <div
                    className="bg-purple-500 h-full rounded-full transition-all duration-500"
                    style={{
                      width: `${status && status.gpu.memory_total_mb > 0 ? Math.round((status.gpu.memory_used_mb / status.gpu.memory_total_mb) * 100) : 50}%`,
                    }}
                  />
                </div>
                <div className="flex justify-between text-[10px] text-zinc-400">
                  <span>VRAM: {status ? Math.round(status.gpu.memory_used_mb / 1024) : 0} / {status?.gpu?.memory_total_mb ? Math.round(status.gpu.memory_total_mb / 1024) : 32} GB</span>
                  <span>{serverOnline ? 'Online' : 'Offline'}</span>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* NAV TABS (GEMINI PILLS) */}
        <div className="p-2.5 space-y-1">
          <button
            onClick={() => { setActiveTab('chat'); setSidebarOpen(false); }}
            className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-full text-sm font-medium transition-colors ${
              activeTab === 'chat'
                ? 'bg-[#004a77]/65 text-[#c2e7ff]'
                : 'text-[#c4c7c5] hover:text-[#e3e3e3] hover:bg-[#282a2c]'
            }`}
          >
            <MessageSquare className="h-4 w-4" />
            Chat
          </button>
          <button
            onClick={() => { setActiveTab('media'); setSidebarOpen(false); }}
            className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-full text-sm font-medium transition-colors ${
              activeTab === 'media'
                ? 'bg-[#004a77]/65 text-[#c2e7ff]'
                : 'text-[#c4c7c5] hover:text-[#e3e3e3] hover:bg-[#282a2c]'
            }`}
          >
            <ImageIcon className="h-4 w-4" />
            Media Studio
          </button>
          <button
            onClick={() => { setActiveTab('projects'); setSidebarOpen(false); }}
            className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-full text-sm font-medium transition-colors cursor-pointer ${
              activeTab === 'projects'
                ? 'bg-[#004a77]/65 text-[#c2e7ff]'
                : 'text-[#c4c7c5] hover:text-[#e3e3e3] hover:bg-[#282a2c]'
            }`}
          >
            <FolderGit2 className="h-4 w-4" />
            Progetti & Agente
          </button>
          <button
            onClick={() => { setActiveTab('settings'); setSidebarOpen(false); }}
            className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-full text-sm font-medium transition-colors cursor-pointer ${
              activeTab === 'settings'
                ? 'bg-[#004a77]/65 text-[#c2e7ff]'
                : 'text-[#c4c7c5] hover:text-[#e3e3e3] hover:bg-[#282a2c]'
            }`}
          >
            <span className="flex items-center gap-3">
              <Settings className="h-4 w-4" />
              Impostazioni
            </span>
            <span className="text-[10px] text-[#c2e7ff] bg-[#131314]/80 px-2 py-0.5 rounded-full font-mono">
              {Math.round((settings.context_window || 51200) / 1024)}K
            </span>
          </button>
        </div>

        {/* NUOVA CHAT (GEMINI PILL) */}
        <div className="px-3 pt-1">
          <button
            onClick={onNewChat}
            className="w-full flex items-center justify-center gap-2 rounded-full bg-[#282a2c] hover:bg-[#333537] border border-white/[0.06] px-4 py-2.5 text-sm font-medium text-[#e3e3e3] transition-colors cursor-pointer"
          >
            <Plus className="h-4 w-4" />
            Nuova chat
          </button>
        </div>

        {/* CRONOLOGIA CHAT */}
        <div className="flex-1 overflow-y-auto px-2 py-3 space-y-1">
          <div className="px-2 pb-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
            Cronologia
          </div>
          {conversations.map(conv => (
            <div
              key={conv.id}
              onClick={() => onLoadConversation(conv.id)}
              className={`group relative flex items-center justify-between rounded-lg px-2.5 py-2 text-sm cursor-pointer transition-colors ${
                activeConvId === conv.id
                  ? 'bg-zinc-800 text-zinc-100 font-medium'
                  : 'text-zinc-400 hover:bg-zinc-800/50 hover:text-zinc-200'
              }`}
            >
              <div className="flex items-center gap-2 overflow-hidden pr-6">
                <MessageSquare className="h-3.5 w-3.5 shrink-0 text-zinc-500 group-hover:text-zinc-300" />
                {editingTitleId === conv.id ? (
                  <input
                    type="text"
                    value={editTitleValue}
                    onChange={e => setEditTitleValue(e.target.value)}
                    onKeyDown={e => e.key === 'Enter' && onSaveTitle(conv.id)}
                    onBlur={() => onSaveTitle(conv.id)}
                    autoFocus
                    className="w-full bg-zinc-950 px-1 py-0.5 text-xs text-white rounded-sm border border-purple-500 outline-none"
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
                  className="p-1 text-zinc-400 hover:text-zinc-100 hover:bg-zinc-700 rounded-sm"
                  title="Rinomina"
                >
                  <Edit2 className="h-3 w-3" />
                </button>
                <button
                  onClick={e => onDeleteConversation(conv.id, e)}
                  className="p-1 text-zinc-400 hover:text-red-400 hover:bg-zinc-700 rounded-sm"
                  title="Elimina"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            </div>
          ))}
          {conversations.length === 0 && (
            <p className="px-3 py-4 text-center text-xs text-zinc-500 italic">
              Nessuna chat recente
            </p>
          )}
        </div>

        {/* FOOTER DISPOSITIVO */}
        <div className="safe-bottom-padding p-3 border-t border-zinc-800 text-[11px] text-zinc-500 flex items-center justify-between">
          <span className="flex items-center gap-1.5">
            {deviceTarget === 'device' ? (
              <>
                <Smartphone className="h-3.5 w-3.5 text-blue-400" />
                <span className="text-blue-300 font-medium">{clientDevice.short} Locale (~{phoneRam.modelGb} GB RAM)</span>
              </>
            ) : (
              <>
                <Server className="h-3.5 w-3.5 text-emerald-400" />
                <span>{serverGpuName} Online</span>
              </>
            )}
          </span>
          <span className="text-zinc-400">v2.3.0</span>
        </div>
      </aside>
    </>
  );
}
