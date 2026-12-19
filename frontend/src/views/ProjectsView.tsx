import React from 'react';
import {
  AlertCircle,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  FileCode,
  Folder,
  FolderGit2,
  GitBranch,
  HardDrive,
  Monitor,
  Plus,
  Radio,
  RefreshCw,
  Search,
  Server,
  Sparkles,
  Star,
  Trash2,
  Wifi,
  X,
} from 'lucide-react';
import type { FileTreeItem, NetworkDeviceInfo, ProjectItem, ServerStatus } from '../types';

interface ProjectsViewProps {
  projects: ProjectItem[];
  projectsLoading: boolean;
  projectSearch: string;
  setProjectSearch: (v: string) => void;
  projectFilter: 'all' | 'fav' | 'git' | 'local';
  setProjectFilter: (f: 'all' | 'fav' | 'git' | 'local') => void;
  networkInfo: NetworkDeviceInfo | null;
  status: ServerStatus | null;
  serverGpuName: string;
  copiedId: string | null;
  onCopy: (text: string, id: string) => void;
  onFetchProjects: (rescan: boolean) => void;
  connectModalOpen: boolean;
  setConnectModalOpen: (open: boolean) => void;
  newProjectPath: string;
  setNewProjectPath: (v: string) => void;
  newProjectName: string;
  setNewProjectName: (v: string) => void;
  newProjectDevice: string;
  setNewProjectDevice: (v: string) => void;
  connectingProject: boolean;
  connectError: string | null;
  setConnectError: (e: string | null) => void;
  projectsError: string | null;
  newProjectToken: string;
  setNewProjectToken: (v: string) => void;
  onOpenServerSettings: () => void;
  onConnectProjectSubmit: (e: React.FormEvent) => void;
  selectedProject: ProjectItem | null;
  setSelectedProject: (p: ProjectItem | null) => void;
  fileTree: FileTreeItem[];
  loadingTree: boolean;
  selectedFile: {
    name: string;
    path: string;
    content: string;
    is_binary: boolean;
    size: number;
    truncated?: boolean;
    extension?: string;
  } | null;
  setSelectedFile: (f: any) => void;
  loadingFile: boolean;
  expandedFolders: Record<string, boolean>;
  onToggleFolder: (folderPath: string) => void;
  onToggleFavorite: (pId: string, e: React.MouseEvent) => void;
  onDeleteProject: (pId: string, e: React.MouseEvent) => void;
  onOpenProjectExplorer: (proj: ProjectItem) => void;
  onSelectFile: (relPath: string) => void;
  onStartProjectChat: (proj: ProjectItem) => void;
  onDiscussFileWithAI: (proj: ProjectItem, file: { name: string; path: string }) => void;
}

export function ProjectsView(props: ProjectsViewProps) {
  const {
    projects,
    projectsLoading,
    projectSearch,
    setProjectSearch,
    projectFilter,
    setProjectFilter,
    networkInfo,
    status,
    serverGpuName,
    copiedId,
    onCopy,
    onFetchProjects,
    connectModalOpen,
    setConnectModalOpen,
    newProjectPath,
    setNewProjectPath,
    newProjectName,
    setNewProjectName,
    newProjectDevice,
    setNewProjectDevice,
    connectingProject,
    connectError,
    setConnectError,
    projectsError,
    newProjectToken,
    setNewProjectToken,
    onOpenServerSettings,
    onConnectProjectSubmit,
    selectedProject,
    setSelectedProject,
    fileTree,
    loadingTree,
    selectedFile,
    setSelectedFile,
    loadingFile,
    expandedFolders,
    onToggleFolder,
    onToggleFavorite,
    onDeleteProject,
    onOpenProjectExplorer,
    onSelectFile,
    onStartProjectChat,
    onDiscussFileWithAI,
  } = props;

  return (
    <div className="flex-1 p-4 sm:p-6 pb-28 safe-bottom-padding overflow-y-auto max-w-6xl mx-auto w-full space-y-6">
      {/* 1. BANNER TELEMETRIA RETE & MULTI-DISPOSITIVO */}
      <div className="rounded-2xl border border-[#ECE9E2] bg-linear-to-r from-blue-50/70 via-white to-emerald-50/50 p-5 shadow-lg backdrop-blur-sm space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-[#ECE9E2] pb-4">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-600/10 text-blue-700 border border-blue-600/30 shrink-0">
              <FolderGit2 className="h-6 w-6" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-zinc-900 flex items-center gap-2">
                Workspace Progetti Multi-Dispositivo
                <span className="hidden sm:inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium bg-emerald-500/10 text-emerald-700 border border-emerald-500/30">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-600 animate-pulse"></span>
                  LAN & Tailscale Attivi
                </span>
              </h2>
              <p className="text-xs text-zinc-600 mt-0.5">
                Accedi a tutti i tuoi progetti da qualsiasi dispositivo (telefoni, tablet, laptop e workstation) ed esegui modifiche con l&apos;Agente AI.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 self-start md:self-auto">
            <button
              type="button"
              onClick={() => onFetchProjects(true)}
              disabled={projectsLoading}
              className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-800 text-xs font-semibold border border-[#ECE9E2] shadow-sm transition-all cursor-pointer disabled:opacity-50"
              title="Esegui una nuova scansione delle cartelle progetti sul disco"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${projectsLoading ? 'animate-spin text-blue-700' : ''}`} />
              <span>{projectsLoading ? 'Scansione...' : 'Riscansiona'}</span>
            </button>

            <button
              type="button"
              onClick={() => setConnectModalOpen(true)}
              className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#2563EB] hover:bg-blue-700 text-white text-xs font-semibold shadow-md shadow-blue-900/15 transition-all cursor-pointer"
            >
              <Plus className="h-4 w-4" />
              <span>Collega Progetto</span>
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
          <div className="p-3 rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Monitor className="h-4 w-4 text-blue-700 shrink-0" />
              <div>
                <div className="text-[10px] uppercase font-semibold text-zinc-500">Host Server</div>
                <div className="font-mono text-zinc-800 text-xs font-medium">{networkInfo?.host_name || 'Workstation Host'}</div>
              </div>
            </div>
            <span className="text-[10px] bg-purple-500/10 text-blue-700 px-2 py-0.5 rounded border border-blue-600/20 font-mono">
              {serverGpuName}
            </span>
          </div>

          <div className="p-3 rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Wifi className="h-4 w-4 text-emerald-700 shrink-0" />
              <div>
                <div className="text-[10px] uppercase font-semibold text-zinc-500">Rete Locale (LAN)</div>
                <div className="font-mono text-zinc-800 text-xs font-medium">
                  {networkInfo?.lan_url || (status?.lan_ip ? `http://${status.lan_ip}:8000` : 'http://127.0.0.1:8000')}
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={() =>
                onCopy(
                  networkInfo?.lan_url || (status?.lan_ip ? `http://${status.lan_ip}:8000` : 'http://127.0.0.1:8000'),
                  'lan-url',
                )
              }
              className="text-zinc-500 hover:text-zinc-800 p-1"
              title="Copia URL LAN"
            >
              {copiedId === 'lan-url' ? <Check className="h-3.5 w-3.5 text-emerald-700" /> : <Copy className="h-3.5 w-3.5" />}
            </button>
          </div>

          <div className="p-3 rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Radio className="h-4 w-4 text-blue-700 shrink-0" />
              <div>
                <div className="text-[10px] uppercase font-semibold text-zinc-500">Tailscale (Da ovunque)</div>
                <div className="font-mono text-zinc-800 text-xs font-medium">
                  {networkInfo?.tailscale_url || (status?.tailscale_ip ? `http://${status.tailscale_ip}:8000` : 'Non rilevato')}
                </div>
              </div>
            </div>
            {(networkInfo?.tailscale_url || status?.tailscale_ip) && (
              <button
                type="button"
                onClick={() => onCopy(networkInfo?.tailscale_url || `http://${status?.tailscale_ip}:8000`, 'ts-url')}
                className="text-zinc-500 hover:text-zinc-800 p-1"
                title="Copia URL Tailscale"
              >
                {copiedId === 'ts-url' ? <Check className="h-3.5 w-3.5 text-emerald-700" /> : <Copy className="h-3.5 w-3.5" />}
              </button>
            )}
          </div>
        </div>
      </div>

      {/* 2. BARRA DI RICERCA & FILTRI */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-zinc-500" />
          <input
            type="text"
            value={projectSearch}
            onChange={e => setProjectSearch(e.target.value)}
            placeholder="Cerca progetti per nome, stack (es. React, Python, FastAPI)..."
            className="w-full bg-white border border-[#ECE9E2] rounded-xl pl-10 pr-4 py-2.5 text-xs text-zinc-800 placeholder-zinc-400 focus:outline-none focus:border-blue-600 transition-colors"
          />
          {projectSearch && (
            <button
              type="button"
              onClick={() => setProjectSearch('')}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-zinc-500 hover:text-zinc-700"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        <div className="flex items-center gap-1.5 overflow-x-auto pb-1 sm:pb-0 shrink-0">
          <button
            type="button"
            onClick={() => setProjectFilter('all')}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer ${
              projectFilter === 'all' ? 'bg-[#2563EB] text-white shadow-xs' : 'bg-white text-zinc-600 hover:text-zinc-800 border border-[#ECE9E2]'
            }`}
          >
            Tutti ({projects.length})
          </button>
          <button
            type="button"
            onClick={() => setProjectFilter('fav')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer ${
              projectFilter === 'fav' ? 'bg-amber-600 text-white shadow-xs' : 'bg-white text-zinc-600 hover:text-zinc-800 border border-[#ECE9E2]'
            }`}
          >
            <Star className={`h-3 w-3 fill-current ${projectFilter === 'fav' ? 'text-white' : 'text-amber-600'}`} />
            Preferiti ({projects.filter(p => p.is_favorite).length})
          </button>
          <button
            type="button"
            onClick={() => setProjectFilter('git')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer ${
              projectFilter === 'git' ? 'bg-blue-600 text-white shadow-xs' : 'bg-white text-zinc-600 hover:text-zinc-800 border border-[#ECE9E2]'
            }`}
          >
            <GitBranch className="h-3 w-3" />
            Git Repos ({projects.filter(p => p.git_url || p.git_branch).length})
          </button>
          <button
            type="button"
            onClick={() => setProjectFilter('local')}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer ${
              projectFilter === 'local' ? 'bg-zinc-900 text-white shadow-xs' : 'bg-white text-zinc-600 hover:text-zinc-800 border border-[#ECE9E2]'
            }`}
          >
            Locali ({projects.filter(p => p.type === 'local').length})
          </button>
        </div>
      </div>

      {/* 3. GRIGLIA SCHEDE PROGETTO */}
      {projectsLoading && projects.length === 0 ? (
        <div className="flex flex-col items-center justify-center p-16 rounded-2xl border border-[#ECE9E2] bg-white text-center space-y-3">
          <RefreshCw className="h-8 w-8 text-blue-700 animate-spin" />
          <p className="text-sm font-medium text-zinc-700">Scansione e indicizzazione progetti in corso...</p>
          <p className="text-xs text-zinc-500">Rilevamento stack tecnologico, branch Git e file di configurazione.</p>
        </div>
      ) : projectsError && projects.length === 0 ? (
        <div className="flex flex-col items-center justify-center p-16 rounded-2xl border border-red-200 bg-red-50/60 text-center space-y-3">
          <AlertCircle className="h-10 w-10 text-red-600" />
          <h4 className="text-sm font-semibold text-zinc-700">Impossibile caricare i progetti</h4>
          <p className="text-xs text-red-700 max-w-md">{projectsError}</p>
          <div className="flex items-center justify-center gap-2 flex-wrap">
            <button
              type="button"
              onClick={() => onFetchProjects(false)}
              className="flex items-center gap-2 px-4 py-2 rounded-xl bg-[#2563EB] hover:bg-blue-700 text-white text-xs font-semibold shadow-md transition-colors"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Riprova
            </button>
            <button
              type="button"
              onClick={onOpenServerSettings}
              className="flex items-center gap-2 px-4 py-2 rounded-xl bg-white border border-[#ECE9E2] hover:bg-[#F3F1EA] text-zinc-700 text-xs font-semibold transition-colors"
            >
              <Server className="h-3.5 w-3.5" />
              Apri impostazioni server
            </button>
          </div>
        </div>
      ) : projects.length === 0 ? (
        <div className="flex flex-col items-center justify-center p-16 rounded-2xl border border-dashed border-[#ECE9E2] bg-white text-center space-y-3">
          <FolderGit2 className="h-10 w-10 text-zinc-600" />
          <h4 className="text-sm font-semibold text-zinc-700">Nessun progetto trovato</h4>
          <p className="text-xs text-zinc-500 max-w-md">
            Non sono stati rilevati progetti nelle cartelle predefinite. Clicca su &quot;Collega Progetto&quot; per aggiungere una directory locale, una share di rete o un repository Git.
          </p>
          <button
            type="button"
            onClick={() => setConnectModalOpen(true)}
            className="px-4 py-2 rounded-xl bg-[#2563EB] hover:bg-blue-700 text-white text-xs font-semibold shadow-md transition-colors"
          >
            Collega il tuo primo progetto
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {projects
            .filter(p => {
              if (projectFilter === 'fav' && !p.is_favorite) return false;
              if (projectFilter === 'git' && !p.git_url && !p.git_branch) return false;
              if (projectFilter === 'local' && p.type === 'git') return false;
              if (projectSearch.trim()) {
                const q = projectSearch.toLowerCase();
                return (
                  p.name.toLowerCase().includes(q) ||
                  p.path.toLowerCase().includes(q) ||
                  p.tech_stack?.some(t => t.toLowerCase().includes(q)) ||
                  p.description?.toLowerCase().includes(q)
                );
              }
              return true;
            })
            .map(project => {
              const hasGit = !!project.git_branch || !!project.git_info;
              return (
                <div
                  key={project.id}
                  onClick={() => onStartProjectChat(project)}
                  title="Apri la chat AI su questo progetto"
                  className="group relative rounded-2xl border border-[#ECE9E2] bg-white hover:bg-white hover:border-blue-600/40 p-4 transition-all duration-200 shadow-md hover:shadow-purple-950/20 flex flex-col justify-between space-y-3 cursor-pointer"
                >
                  <div className="space-y-2">
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2 overflow-hidden">
                        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#2563EB]/15 text-blue-700 border border-blue-600/20 shrink-0">
                          {project.type === 'git' ? <GitBranch className="h-4 w-4" /> : <Folder className="h-4 w-4" />}
                        </div>
                        <div className="overflow-hidden">
                          <h4 className="text-sm font-semibold text-zinc-900 truncate group-hover:text-blue-700 transition-colors" title={project.name}>
                            {project.name}
                          </h4>
                          <div className="flex items-center gap-1.5 text-[10px] text-zinc-500 font-mono truncate">
                            <span>{project.device_origin}</span>
                          </div>
                        </div>
                      </div>

                      <div className="flex items-center gap-1 shrink-0">
                        <button
                          type="button"
                          onClick={e => onToggleFavorite(project.id, e)}
                          className={`p-1.5 rounded-lg transition-colors ${
                            project.is_favorite ? 'text-amber-700 bg-amber-600/10' : 'text-zinc-600 hover:text-amber-700 hover:bg-[#F3F1EA]'
                          }`}
                          title={project.is_favorite ? 'Rimuovi dai preferiti' : 'Aggiungi ai preferiti'}
                        >
                          <Star className={`h-4 w-4 ${project.is_favorite ? 'fill-current' : ''}`} />
                        </button>
                        <button
                          type="button"
                          onClick={e => onDeleteProject(project.id, e)}
                          className="p-1.5 rounded-lg text-zinc-600 hover:text-red-700 hover:bg-[#F3F1EA] transition-colors"
                          title="Rimuovi dal workspace"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>

                    <p className="text-[11px] text-zinc-600 line-clamp-2 leading-relaxed">
                      {project.description || 'Nessuna descrizione disponibile.'}
                    </p>
                  </div>

                  <div className="space-y-2.5 pt-1">
                    <div className="flex flex-wrap gap-1">
                      {project.tech_stack?.slice(0, 4).map(tech => (
                        <span key={tech} className="px-2 py-0.5 rounded-md text-[10px] font-medium bg-[#F3F1EA] text-zinc-700 border border-[#ECE9E2]">
                          {tech}
                        </span>
                      ))}
                      {project.tech_stack?.length > 4 && (
                        <span className="px-1.5 py-0.5 rounded-md text-[10px] text-zinc-500 bg-[#F3F1EA]">
                          +{project.tech_stack.length - 4}
                        </span>
                      )}
                    </div>

                    {hasGit && (
                      <div className="flex items-center justify-between text-[10px] font-mono p-1.5 rounded-lg bg-[#FBFAF7] border border-[#ECE9E2]">
                        <span className="flex items-center gap-1 text-blue-700 truncate">
                          <GitBranch className="h-3 w-3 shrink-0" />
                          <span className="truncate">{project.git_branch || project.git_info?.branch || 'main'}</span>
                        </span>
                        {project.git_info?.is_clean ? (
                          <span className="text-emerald-700 text-[9px] font-sans px-1.5 rounded bg-emerald-500/10">Pulito</span>
                        ) : project.git_info?.modified_count ? (
                          <span className="text-amber-700 text-[9px] font-sans px-1.5 rounded bg-amber-500/10">
                            {project.git_info.modified_count} mod
                          </span>
                        ) : null}
                      </div>
                    )}

                    <div className="flex items-center justify-between gap-1 text-[10px] text-zinc-500 font-mono pt-1 border-t border-[#ECE9E2]">
                      <span className="truncate" title={project.path}>{project.path}</span>
                      <button
                        type="button"
                        onClick={e => {
                          e.stopPropagation();
                          onCopy(project.path, `path-${project.id}`);
                        }}
                        className="text-zinc-500 hover:text-zinc-800 shrink-0 p-1"
                        title="Copia percorso"
                      >
                        {copiedId === `path-${project.id}` ? <Check className="h-3 w-3 text-emerald-700" /> : <Copy className="h-3 w-3" />}
                      </button>
                    </div>

                    <div className="grid grid-cols-2 gap-2 pt-1">
                      <button
                        type="button"
                        onClick={e => {
                          e.stopPropagation();
                          onOpenProjectExplorer(project);
                        }}
                        className="flex items-center justify-center gap-1.5 py-2 px-2.5 rounded-xl bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-800 text-xs font-semibold transition-colors cursor-pointer"
                        title="Esplora cartelle e file di codice sorgente"
                      >
                        <FileCode className="h-3.5 w-3.5 text-blue-700" />
                        <span>Esplora Codice</span>
                      </button>

                      <button
                        type="button"
                        onClick={e => {
                          e.stopPropagation();
                          onStartProjectChat(project);
                        }}
                        className="flex items-center justify-center gap-1.5 py-2 px-2.5 rounded-xl bg-[#2563EB]/90 hover:bg-[#2563EB] text-white text-xs font-semibold shadow-xs transition-colors cursor-pointer"
                        title="Apri una sessione chat con l'Agente AI su questo progetto"
                      >
                        <Sparkles className="h-3.5 w-3.5" />
                        <span>Chiedi ad AI</span>
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
        </div>
      )}

      {/* 4. MODALE EXPLORER FILE & CODICE SORGENTE */}
      {selectedProject && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-900/45 backdrop-blur-sm p-2 sm:p-4 animate-in fade-in duration-200">
          <div className="flex flex-col h-[90dvh] w-full max-w-5xl rounded-2xl border border-[#ECE9E2] bg-[#FBFAF7] shadow-2xl overflow-hidden">
            <div className="flex items-center justify-between px-4 py-3 border-b border-[#ECE9E2] bg-white shrink-0">
              <div className="flex items-center gap-2.5 overflow-hidden">
                <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600/10 text-blue-700 border border-blue-600/30 shrink-0">
                  <FolderGit2 className="h-4 w-4" />
                </div>
                <div className="overflow-hidden">
                  <div className="flex items-center gap-2">
                    <h3 className="text-sm font-bold text-zinc-900 truncate">{selectedProject.name}</h3>
                    <span className="text-[10px] text-zinc-600 bg-[#F3F1EA] px-2 py-0.5 rounded font-mono">
                      {selectedProject.device_origin}
                    </span>
                  </div>
                  <div className="text-[10px] text-zinc-500 font-mono truncate">{selectedProject.path}</div>
                </div>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => onStartProjectChat(selectedProject)}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#2563EB] hover:bg-blue-700 text-white text-xs font-semibold shadow-md transition-colors"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  <span>Apri Chat con Agente AI</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedProject(null);
                    setSelectedFile(null);
                  }}
                  className="p-1.5 rounded-lg text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA]"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
            </div>

            <div className="flex-1 flex flex-col md:flex-row overflow-hidden">
              <div className="w-full md:w-72 border-r border-[#ECE9E2] bg-[#FBFAF7] p-3 overflow-y-auto shrink-0 flex flex-col">
                <div className="flex items-center justify-between pb-2 mb-2 border-b border-[#ECE9E2] text-[11px] font-semibold text-zinc-600 uppercase tracking-wider">
                  <span>File Progetto</span>
                  <span className="text-[10px] text-zinc-600 font-mono">{fileTree.length} elementi</span>
                </div>

                {loadingTree ? (
                  <div className="flex flex-col items-center justify-center py-10 space-y-2">
                    <RefreshCw className="h-5 w-5 text-blue-700 animate-spin" />
                    <span className="text-xs text-zinc-500">Lettura albero directory...</span>
                  </div>
                ) : fileTree.length === 0 ? (
                  <div className="text-center py-8 text-xs text-zinc-500">Nessun file accessibile in questa directory.</div>
                ) : (
                  <div className="space-y-0.5 text-xs">
                    {(() => {
                      const renderTreeNodes = (nodes: FileTreeItem[], level = 0): React.ReactNode => {
                        return nodes.map(node => {
                          if (node.type === 'directory') {
                            const isExp = !!expandedFolders[node.path];
                            return (
                              <div key={node.path} style={{ paddingLeft: `${level * 10}px` }}>
                                <button
                                  type="button"
                                  onClick={() => onToggleFolder(node.path)}
                                  className="w-full flex items-center gap-1.5 py-1 px-1.5 rounded text-xs text-zinc-700 hover:bg-[#F3F1EA] hover:text-zinc-900 transition-colors text-left"
                                >
                                  {isExp ? <ChevronDown className="h-3 w-3 text-zinc-600 shrink-0" /> : <ChevronRight className="h-3 w-3 text-zinc-500 shrink-0" />}
                                  <Folder className="h-3.5 w-3.5 text-blue-700 shrink-0" />
                                  <span className="truncate font-medium">{node.name}</span>
                                </button>
                                {isExp && node.children && node.children.length > 0 && (
                                  <div className="border-l border-[#ECE9E2] ml-2 pl-1">
                                    {renderTreeNodes(node.children, level + 1)}
                                  </div>
                                )}
                              </div>
                            );
                          }
                          const isSel = selectedFile?.path === node.path;
                          return (
                            <button
                              key={node.path}
                              type="button"
                              onClick={() => onSelectFile(node.path)}
                              style={{ paddingLeft: `${level * 10 + 14}px` }}
                              className={`w-full flex items-center justify-between py-1 px-1.5 rounded text-xs transition-colors text-left ${
                                isSel
                                  ? 'bg-blue-600/10 text-blue-700 font-medium border border-blue-600/30'
                                  : 'text-zinc-600 hover:bg-[#F3F1EA] hover:text-zinc-800'
                              }`}
                            >
                              <div className="flex items-center gap-1.5 truncate">
                                <FileCode className="h-3 w-3 text-blue-700 shrink-0" />
                                <span className="truncate">{node.name}</span>
                              </div>
                              {node.size !== undefined && (
                                <span className="text-[10px] text-zinc-500 font-mono shrink-0 ml-1">
                                  {node.size > 1024 ? `${(node.size / 1024).toFixed(0)}k` : `${node.size}b`}
                                </span>
                              )}
                            </button>
                          );
                        });
                      };
                      return renderTreeNodes(fileTree);
                    })()}
                  </div>
                )}
              </div>

              <div className="flex-1 flex flex-col bg-[#FBFAF7] overflow-hidden">
                {loadingFile ? (
                  <div className="flex-1 flex flex-col items-center justify-center space-y-2">
                    <RefreshCw className="h-6 w-6 text-blue-700 animate-spin" />
                    <span className="text-xs text-zinc-500">Caricamento contenuto file...</span>
                  </div>
                ) : selectedFile ? (
                  <div className="flex-1 flex flex-col overflow-hidden">
                    <div className="flex items-center justify-between px-4 py-2 border-b border-[#ECE9E2] bg-white text-xs">
                      <div className="flex items-center gap-2 overflow-hidden">
                        <FileCode className="h-4 w-4 text-blue-700 shrink-0" />
                        <span className="font-mono text-zinc-800 font-medium truncate">{selectedFile.path}</span>
                        <span className="text-[10px] text-zinc-500 font-mono shrink-0">
                          ({Math.round((selectedFile.size || 0) / 1024)} KB)
                        </span>
                      </div>

                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => onDiscussFileWithAI(selectedProject, selectedFile)}
                          className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-blue-600/10 hover:bg-[#2563EB]/30 text-blue-700 border border-blue-600/30 text-[11px] font-semibold transition-colors"
                        >
                          <Sparkles className="h-3 w-3" />
                          <span>Chiedi ad AI su questo file</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => onCopy(selectedFile.content, 'file-content')}
                          className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-700 text-[11px] transition-colors"
                        >
                          {copiedId === 'file-content' ? <Check className="h-3 w-3 text-emerald-700" /> : <Copy className="h-3 w-3" />}
                          <span>Copia</span>
                        </button>
                      </div>
                    </div>

                    <div className="flex-1 overflow-auto p-4 font-mono text-xs leading-relaxed bg-[#FBFAF7] text-zinc-700 selection:bg-[#2563EB]/40">
                      {selectedFile.is_binary ? (
                        <div className="flex flex-col items-center justify-center h-full text-zinc-500 space-y-2">
                          <HardDrive className="h-8 w-8 text-zinc-600" />
                          <span>{selectedFile.content}</span>
                        </div>
                      ) : (
                        <pre className="whitespace-pre">
                          <code>{selectedFile.content}</code>
                        </pre>
                      )}
                    </div>
                  </div>
                ) : (
                  <div className="flex-1 flex flex-col items-center justify-center p-8 text-center text-zinc-500 space-y-2">
                    <FileCode className="h-10 w-10 text-zinc-700" />
                    <p className="text-xs">Seleziona un file dall&apos;albero a sinistra per visualizzarne il codice sorgente o analizzarlo con l&apos;AI.</p>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* 5. MODALE COLLEGA PROGETTO O REPOSITORY GIT */}
      {connectModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-900/45 backdrop-blur-sm p-4 animate-in fade-in duration-200">
          <div className="w-full max-w-lg rounded-2xl border border-[#ECE9E2] bg-white p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between border-b border-[#ECE9E2] pb-3">
              <div className="flex items-center gap-2.5">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-600/10 text-blue-700 border border-blue-600/30">
                  <FolderGit2 className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-zinc-900">Collega Progetto o Git</h3>
                  <p className="text-xs text-zinc-600">Aggiungi una cartella locale, share di rete o repo Git.</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => {
                  setConnectModalOpen(false);
                  setConnectError(null);
                }}
                className="p-1 rounded-lg text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA]"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {connectError && (
              <div className="p-3 rounded-xl bg-red-50/80 border border-red-500/30 text-red-700 text-xs flex items-center gap-2">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{connectError}</span>
              </div>
            )}

            <form onSubmit={onConnectProjectSubmit} className="space-y-4">
              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-zinc-700">Percorso o URL Repository Git</label>
                <input
                  type="text"
                  required
                  value={newProjectPath}
                  onChange={e => setNewProjectPath(e.target.value)}
                  placeholder="Es: C:\progetti\mio-app oppure https://github.com/utente/repo.git"
                  className="w-full bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl px-3.5 py-2.5 text-xs text-zinc-800 placeholder-zinc-400 focus:outline-none focus:border-blue-600 font-mono"
                />
                <span className="text-[10px] text-zinc-500">
                  Supporta percorsi assoluti, cartelle condivise di rete (\\server\share) o link HTTPS Git.
                </span>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-zinc-700">Nome Progetto (Opzionale)</label>
                <input
                  type="text"
                  value={newProjectName}
                  onChange={e => setNewProjectName(e.target.value)}
                  placeholder="Viene dedotto automaticamente se lasciato vuoto"
                  className="w-full bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl px-3.5 py-2.5 text-xs text-zinc-800 placeholder-zinc-400 focus:outline-none focus:border-blue-600"
                />
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-zinc-700">Token GitHub (opzionale — solo per repo privati)</label>
                <input
                  type="password"
                  value={newProjectToken}
                  onChange={e => setNewProjectToken(e.target.value)}
                  placeholder="ghp_… / github_pat_… (non viene salvato)"
                  className="w-full bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl px-3.5 py-2.5 text-xs text-zinc-800 placeholder-zinc-400 focus:outline-none focus:border-blue-600 font-mono"
                />
                <span className="text-[10px] text-zinc-500">
                  I repo Git vengono clonati in <span className="font-mono">~/OmniLocalProjects</span> sul PC server; il token serve solo per i repository privati e non viene memorizzato.
                </span>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-zinc-700">Etichetta Dispositivo / Origine</label>
                <input
                  type="text"
                  value={newProjectDevice}
                  onChange={e => setNewProjectDevice(e.target.value)}
                  placeholder="Es: Workstation, PC Laptop, Server Linux..."
                  className="w-full bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl px-3.5 py-2.5 text-xs text-zinc-800 placeholder-zinc-400 focus:outline-none focus:border-blue-600"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-[#ECE9E2]">
                <button
                  type="button"
                  onClick={() => {
                    setConnectModalOpen(false);
                    setConnectError(null);
                  }}
                  className="px-4 py-2 rounded-xl bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-700 text-xs font-semibold transition-colors"
                >
                  Annulla
                </button>
                <button
                  type="submit"
                  disabled={connectingProject || !newProjectPath.trim()}
                  className="flex items-center gap-2 px-4 py-2 rounded-xl bg-[#2563EB] hover:bg-blue-700 text-white text-xs font-semibold shadow-md transition-colors disabled:opacity-50"
                >
                  {connectingProject ? (
                    <>
                      <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                      <span>Connessione in corso...</span>
                    </>
                  ) : (
                    <>
                      <Check className="h-3.5 w-3.5" />
                      <span>Collega e Salva</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
