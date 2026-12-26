import { useCallback, useEffect, useState } from 'react';
import {
  Check,
  Code2,
  Copy,
  ExternalLink,
  FileCode2,
  FolderOpen,
  Globe,
  Image as ImageIcon,
  RefreshCw,
  X,
} from 'lucide-react';
import { appendApiTokenQuery } from '../lib/token';

export interface WorkspaceFileInfo {
  ok: boolean;
  path: string;
  rel_path: string;
  name: string;
  ext: string;
  mime: string;
  size: number;
  kind: 'html' | 'image' | 'markdown' | 'code' | 'binary';
  raw_url: string;
  content?: string | null;
}

export interface RecentWorkspaceItem {
  name: string;
  rel_path: string;
  kind: string;
  size: number;
  mtime: number;
  raw_url: string;
}

interface WorkspacePreviewDrawerProps {
  open: boolean;
  targetPath: string | null;
  getApi?: (path: string) => string;
  onSelectPath: (path: string) => void;
  onClose: () => void;
}

export function WorkspacePreviewDrawer({
  open,
  targetPath,
  getApi,
  onSelectPath,
  onClose,
}: WorkspacePreviewDrawerProps) {
  const [fileInfo, setFileInfo] = useState<WorkspaceFileInfo | null>(null);
  const [recentFiles, setRecentFiles] = useState<RecentWorkspaceItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [htmlMode, setHtmlMode] = useState<'preview' | 'code'>('preview');
  const [nonce, setNonce] = useState(0);
  const [copied, setCopied] = useState(false);

  const resolveUrl = useCallback((p: string) => (getApi ? getApi(p) : p), [getApi]);

  const loadRecent = useCallback(async () => {
    try {
      const res = await fetch(resolveUrl('/api/workspace/recent?limit=16'));
      if (!res.ok) return;
      const data = await res.json();
      setRecentFiles(data.files || []);
    } catch {
      // ignora errori transitori
    }
  }, [resolveUrl]);

  const loadFile = useCallback(
    async (pathToLoad: string) => {
      setLoading(true);
      setErrorMsg(null);
      try {
        const res = await fetch(resolveUrl(`/api/workspace/file?path=${encodeURIComponent(pathToLoad)}`));
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          setErrorMsg(err.detail || `Errore HTTP ${res.status}`);
          setFileInfo(null);
          return;
        }
        const data: WorkspaceFileInfo = await res.json();
        setFileInfo(data);
        if (data.kind === 'html') setHtmlMode('preview');
      } catch (e: any) {
        setErrorMsg(e?.message || 'Impossibile caricare il file');
        setFileInfo(null);
      } finally {
        setLoading(false);
      }
    },
    [resolveUrl],
  );

  useEffect(() => {
    if (!open) return;
    const t = window.setTimeout(() => {
      void loadRecent();
      if (targetPath) {
        void loadFile(targetPath);
      }
    }, 0);
    return () => window.clearTimeout(t);
  }, [open, targetPath, nonce, loadRecent, loadFile]);

  if (!open) return null;

  const rawHref = fileInfo ? appendApiTokenQuery(resolveUrl(`${fileInfo.raw_url}?t=${nonce}`)) : '';

  const copyContent = () => {
    if (!fileInfo?.content) return;
    navigator.clipboard.writeText(fileInfo.content).catch(() => {});
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <aside className="fixed inset-y-0 right-0 z-40 w-full sm:w-[500px] lg:w-[600px] bg-white border-l border-[#ECE9E2] shadow-2xl flex flex-col">
      <div className="px-4 py-3 border-b border-[#ECE9E2] bg-[#FFFFFF] flex items-center justify-between gap-2 shrink-0">
        <div className="flex items-center gap-2 min-w-0">
          {fileInfo?.kind === 'html' ? (
            <Globe className="h-4 w-4 text-blue-600 shrink-0" />
          ) : fileInfo?.kind === 'image' ? (
            <ImageIcon className="h-4 w-4 text-emerald-600 shrink-0" />
          ) : (
            <FileCode2 className="h-4 w-4 text-zinc-700 shrink-0" />
          )}
          <div className="min-w-0">
            <div className="text-xs font-semibold text-zinc-900 truncate">
              {fileInfo?.name || 'Anteprima File & Web'}
            </div>
            <div className="text-[11px] font-mono text-zinc-500 truncate">
              {fileInfo?.rel_path || targetPath || 'Seleziona un file recente'}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          {fileInfo?.kind === 'html' && (
            <button
              type="button"
              onClick={() => setHtmlMode(m => (m === 'preview' ? 'code' : 'preview'))}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#F3F1EA] hover:bg-[#ECE9E2] text-[11px] font-medium text-zinc-800 cursor-pointer"
              title="Alterna anteprima live e codice sorgente"
            >
              {htmlMode === 'preview' ? <Code2 className="h-3.5 w-3.5" /> : <Globe className="h-3.5 w-3.5" />}
              <span>{htmlMode === 'preview' ? 'Codice' : 'Live'}</span>
            </button>
          )}

          {fileInfo && (
            <a
              href={appendApiTokenQuery(resolveUrl(fileInfo.raw_url))}
              target="_blank"
              rel="noreferrer"
              className="p-1.5 rounded-lg text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA]"
              title="Apri in nuova scheda browser"
            >
              <ExternalLink className="h-4 w-4" />
            </a>
          )}

          <button
            type="button"
            onClick={() => setNonce(n => n + 1)}
            className="p-1.5 rounded-lg text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA] cursor-pointer"
            title="Ricarica"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
          </button>

          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA] cursor-pointer"
            title="Chiudi anteprima"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      {recentFiles.length > 0 && (
        <div className="px-3 py-2 border-b border-[#F3F1EA] bg-[#FBFAF7] flex items-center gap-1.5 overflow-x-auto shrink-0">
          <FolderOpen className="h-3.5 w-3.5 text-zinc-400 shrink-0" />
          {recentFiles.slice(0, 10).map(item => {
            const active = fileInfo?.rel_path === item.rel_path;
            return (
              <button
                key={item.rel_path}
                type="button"
                onClick={() => onSelectPath(item.rel_path)}
                className={`px-2.5 py-1 rounded-full text-[11px] font-medium whitespace-nowrap border transition-colors cursor-pointer shrink-0 ${
                  active
                    ? 'bg-zinc-900 text-white border-zinc-900'
                    : 'bg-white text-zinc-700 border-[#ECE9E2] hover:bg-[#F3F1EA]'
                }`}
                title={item.rel_path}
              >
                {item.rel_path.replace(/^scratch\//, '')}
              </button>
            );
          })}
        </div>
      )}

      <div className="flex-1 min-h-0 overflow-auto bg-[#FBFAF7] flex flex-col">
        {loading && !fileInfo && (
          <div className="m-auto text-xs text-zinc-500 flex items-center gap-2">
            <RefreshCw className="h-4 w-4 animate-spin" /> Caricamento anteprima...
          </div>
        )}

        {errorMsg && (
          <div className="m-4 p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
            {errorMsg}
          </div>
        )}

        {!loading && !errorMsg && !fileInfo && (
          <div className="m-auto px-6 text-center space-y-2 max-w-sm">
            <Globe className="h-8 w-8 text-blue-600 mx-auto opacity-80" />
            <p className="text-sm font-medium text-zinc-800">Nessun file selezionato</p>
            <p className="text-xs text-zinc-500">
              Clicca un percorso file in chat, un risultato tool, oppure scegli una delle pagine recenti qui sopra.
            </p>
          </div>
        )}

        {fileInfo && fileInfo.kind === 'html' && htmlMode === 'preview' && (
          <iframe
            key={rawHref}
            src={rawHref}
            title={fileInfo.name}
            sandbox="allow-scripts allow-same-origin allow-modals allow-forms allow-popups"
            className="w-full h-full flex-1 border-0 bg-white"
          />
        )}

        {fileInfo && fileInfo.kind === 'image' && (
          <div className="flex-1 flex flex-col items-center justify-center p-4 gap-3">
            <img
              src={rawHref}
              alt={fileInfo.name}
              className="max-w-full max-h-[75vh] object-contain rounded-xl border border-[#ECE9E2] bg-white shadow-sm"
            />
            <span className="text-[11px] font-mono text-zinc-500">
              {(fileInfo.size / 1024).toFixed(1)} KB · {fileInfo.mime}
            </span>
          </div>
        )}

        {fileInfo && (fileInfo.kind === 'code' || fileInfo.kind === 'markdown' || (fileInfo.kind === 'html' && htmlMode === 'code')) && (
          <div className="flex-1 flex flex-col min-h-0">
            <div className="px-4 py-2 bg-zinc-900 text-zinc-300 flex items-center justify-between text-[11px] font-mono shrink-0">
              <span>{(fileInfo.size / 1024).toFixed(1)} KB</span>
              <button
                type="button"
                onClick={copyContent}
                className="inline-flex items-center gap-1 hover:text-white cursor-pointer"
              >
                {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                <span>{copied ? 'Copiato' : 'Copia'}</span>
              </button>
            </div>
            <pre className="flex-1 p-4 text-xs font-mono text-zinc-100 bg-[#18181B] overflow-auto whitespace-pre-wrap break-words">
              {fileInfo.content || '(vuoto)'}
            </pre>
          </div>
        )}

        {fileInfo && fileInfo.kind === 'binary' && (
          <div className="m-auto p-6 text-center space-y-3">
            <FileCode2 className="h-8 w-8 text-zinc-500 mx-auto" />
            <p className="text-xs text-zinc-600">
              File binario ({fileInfo.mime}, {(fileInfo.size / 1024).toFixed(1)} KB)
            </p>
            <a
              href={rawHref}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-zinc-900 text-white text-xs font-medium hover:bg-zinc-800"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              Apri / Scarica file
            </a>
          </div>
        )}
      </div>
    </aside>
  );
}
