import React, { useRef, useState } from 'react';
import type { FileTreeItem, NetworkDeviceInfo, ProjectItem } from '../types';
import { isNativeApp } from '../lib/apkUpdate';

export function useProjects(
  serverUrl: string,
  callbacks: {
    fetchConversations: () => Promise<void>;
    loadConversation: (id: string) => Promise<void>;
    setActiveTab: (tab: 'chat' | 'media' | 'projects' | 'settings') => void;
    setInputText: (text: string) => void;
  },
) {
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(false);
  const [projectSearch, setProjectSearch] = useState('');
  const [projectFilter, setProjectFilter] = useState<'all' | 'fav' | 'git' | 'local'>('all');
  const [networkInfo, setNetworkInfo] = useState<NetworkDeviceInfo | null>(null);

  const [connectModalOpen, setConnectModalOpen] = useState(false);
  const [newProjectPath, setNewProjectPath] = useState('');
  const [newProjectName, setNewProjectName] = useState('');
  const [newProjectDevice, setNewProjectDevice] = useState('Workstation V100');
  const [newProjectToken, setNewProjectToken] = useState('');
  const [connectingProject, setConnectingProject] = useState(false);
  const [connectError, setConnectError] = useState<string | null>(null);
  const [projectsError, setProjectsError] = useState<string | null>(null);

  const [selectedProject, setSelectedProject] = useState<ProjectItem | null>(null);
  const [fileTree, setFileTree] = useState<FileTreeItem[]>([]);
  const [loadingTree, setLoadingTree] = useState(false);
  const [selectedFile, setSelectedFile] = useState<{
    name: string;
    path: string;
    content: string;
    is_binary: boolean;
    size: number;
    truncated?: boolean;
    extension?: string;
  } | null>(null);
  const [loadingFile, setLoadingFile] = useState(false);
  const [expandedFolders, setExpandedFolders] = useState<Record<string, boolean>>({});

  const toggleFolder = (folderPath: string) => {
    setExpandedFolders(prev => ({ ...prev, [folderPath]: !prev[folderPath] }));
  };

  const inflightRef = useRef<AbortController | null>(null);

  const fetchProjects = async (rescan = false) => {
    // Sul client nativo "localhost" indica il telefono stesso, non il PC server:
    // evitiamo la chiamata inutile e mostriamo un'istruzione chiara.
    if (isNativeApp() && /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(:\d+)?(\/|$)/i.test(serverUrl)) {
      setProjectsLoading(false);
      setProjectsError(
        'Indirizzo server non valido su questo dispositivo: "localhost" indica il telefono, non il PC. Apri Impostazioni → Connessione server e inserisci l\'indirizzo del PC (Tailscale 100.x.x.x oppure LAN 192.168.x.x).',
      );
      return;
    }
    // Annulla eventuali richieste pendenti: niente scan "in loop" o spinner infiniti.
    inflightRef.current?.abort();
    const ctrl = new AbortController();
    inflightRef.current = ctrl;
    const timeout = setTimeout(() => ctrl.abort(), 10000);
    setProjectsLoading(true);
    setProjectsError(null);
    try {
      const res = await fetch(`${serverUrl}/api/projects?rescan=${rescan ? 'true' : 'false'}`, { signal: ctrl.signal });
      if (inflightRef.current !== ctrl) return;
      if (res.ok) {
        const data = await res.json();
        setProjects(data.projects || []);
        if (data.network) {
          setNetworkInfo(data.network);
        }
      } else {
        setProjectsError(
          res.status === 401
            ? 'Token non valido o mancante: aggiornalo nelle Impostazioni.'
            : `Il server ha risposto ${res.status}.`,
        );
      }
    } catch {
      if (inflightRef.current !== ctrl) return;
      setProjectsError(
        `Server non raggiungibile (${serverUrl.replace(/\/+$/, '')}). Controlla l'indirizzo o la connessione.`,
      );
    } finally {
      clearTimeout(timeout);
      if (inflightRef.current === ctrl) setProjectsLoading(false);
    }
  };

  const handleToggleFavorite = async (pId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      const res = await fetch(`${serverUrl}/api/projects/${pId}/favorite`, { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        setProjects(prev => prev.map(p => (p.id === pId ? { ...p, is_favorite: data.is_favorite ? 1 : 0 } : p)));
      }
    } catch (err) {
      console.error(err);
    }
  };

  const handleDeleteProject = async (pId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!confirm('Vuoi rimuovere questo progetto dal workspace?')) return;
    try {
      const res = await fetch(`${serverUrl}/api/projects/${pId}`, { method: 'DELETE' });
      if (res.ok) {
        setProjects(prev => prev.filter(p => p.id !== pId));
        if (selectedProject?.id === pId) {
          setSelectedProject(null);
        }
      }
    } catch (err) {
      console.error(err);
    }
  };

  const handleConnectProjectSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newProjectPath.trim()) return;
    setConnectingProject(true);
    setConnectError(null);
    try {
      const res = await fetch(`${serverUrl}/api/projects`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          path_or_url: newProjectPath.trim(),
          name: newProjectName.trim() || undefined,
          device_origin: newProjectDevice.trim() || undefined,
          token: newProjectToken.trim() || undefined,
        }),
      });
      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || 'Impossibile connettere il progetto');
      }
      setConnectModalOpen(false);
      setNewProjectPath('');
      setNewProjectName('');
      setNewProjectToken('');
      fetchProjects(false);
    } catch (err: any) {
      setConnectError(err.message || 'Errore di connessione al progetto');
    } finally {
      setConnectingProject(false);
    }
  };

  const handleOpenProjectExplorer = async (proj: ProjectItem) => {
    setSelectedProject(proj);
    setSelectedFile(null);
    setLoadingTree(true);
    try {
      const res = await fetch(`${serverUrl}/api/projects/${proj.id}/tree`);
      if (res.ok) {
        const data = await res.json();
        setFileTree(data.tree || []);
      }
    } catch (err) {
      console.error('Errore caricamento albero file:', err);
    } finally {
      setLoadingTree(false);
    }
  };

  const handleSelectFile = async (relPath: string) => {
    if (!selectedProject) return;
    setLoadingFile(true);
    try {
      const res = await fetch(`${serverUrl}/api/projects/${selectedProject.id}/file?path=${encodeURIComponent(relPath)}`);
      if (res.ok) {
        const data = await res.json();
        setSelectedFile(data);
      }
    } catch (err) {
      console.error('Errore lettura file:', err);
    } finally {
      setLoadingFile(false);
    }
  };

  const handleStartProjectChat = async (proj: ProjectItem) => {
    try {
      // Riapre la chat del progetto se esiste già (niente conversazioni duplicate
      // a ogni click); altrimenti la crea. GET assente sui server vecchi: fallback 404.
      let convId: string | null = null;
      try {
        const res = await fetch(`${serverUrl}/api/projects/${proj.id}/chat`);
        if (res.ok) convId = (await res.json()).conversation_id || null;
      } catch {
        /* server vecchio o irraggiungibile: si prova la POST */
      }
      if (!convId) {
        const res = await fetch(`${serverUrl}/api/projects/${proj.id}/chat`, { method: 'POST' });
        if (!res.ok) return;
        convId = (await res.json()).conversation_id;
      }
      if (!convId) return;
      await callbacks.fetchConversations();
      callbacks.loadConversation(convId);
      callbacks.setActiveTab('chat');
      setSelectedProject(null);
    } catch (err) {
      console.error('Errore avvio chat con contesto progetto:', err);
    }
  };

  const handleDiscussFileWithAI = (proj: ProjectItem, file: { name: string; path: string }) => {
    handleStartProjectChat(proj);
    callbacks.setInputText(
      `Analizziamo il file \`${file.path}\` di questo progetto. Puoi spiegarmi come funziona e se ci sono punti di miglioramento o bug?`,
    );
  };

  return {
    projects,
    projectsLoading,
    projectSearch,
    setProjectSearch,
    projectFilter,
    setProjectFilter,
    networkInfo,
    connectModalOpen,
    setConnectModalOpen,
    newProjectPath,
    setNewProjectPath,
    newProjectName,
    setNewProjectName,
    newProjectDevice,
    setNewProjectDevice,
    newProjectToken,
    setNewProjectToken,
    connectingProject,
    connectError,
    setConnectError,
    projectsError,
    selectedProject,
    setSelectedProject,
    fileTree,
    loadingTree,
    selectedFile,
    setSelectedFile,
    loadingFile,
    expandedFolders,
    toggleFolder,
    fetchProjects,
    handleToggleFavorite,
    handleDeleteProject,
    handleConnectProjectSubmit,
    handleOpenProjectExplorer,
    handleSelectFile,
    handleStartProjectChat,
    handleDiscussFileWithAI,
  };
}
