import { useEffect, useState } from 'react';
import { Download, X } from 'lucide-react';
import { isNativeApp } from '../lib/apkUpdate';
import { useI18n } from '../lib/i18n';

const CURRENT_VERSION = '3.2.0';
const RELEASES_API = 'https://api.github.com/repos/todda98/omniko/releases?per_page=1';
const DISMISS_KEY = 'omnilocal_release_dismissed_tag';

interface ReleaseInfo {
  tag: string;
  url: string;
  patchSizeMb?: number | null;
}

function parseSemver(tag: string): [number, number, number] {
  const m = String(tag || '').match(/(\d+)\.(\d+)\.(\d+)/);
  if (!m) return [0, 0, 0];
  return [Number(m[1]), Number(m[2]), Number(m[3])];
}

function isNewerVersion(latestTag: string, current: string): boolean {
  const a = parseSemver(latestTag);
  const b = parseSemver(current);
  for (let i = 0; i < 3; i++) {
    if (a[i] > b[i]) return true;
    if (a[i] < b[i]) return false;
  }
  return false;
}

/**
 * Read-only, zero-telemetry update banner for desktop/web clients.
 * Checks the latest public GitHub Release tag (including beta prereleases).
 */
export function DesktopUpdateBanner() {
  const { L } = useI18n();
  const [release, setRelease] = useState<ReleaseInfo | null>(null);
  const [downloadHint, setDownloadHint] = useState(false);
  const [dismissedTag, setDismissedTag] = useState<string>(() => {
    try {
      return localStorage.getItem(DISMISS_KEY) || '';
    } catch {
      return '';
    }
  });

  useEffect(() => {
    if (isNativeApp()) return;
    let cancelled = false;

    const check = async () => {
      try {
        const res = await fetch(RELEASES_API, {
          headers: { Accept: 'application/vnd.github+json' },
        });
        if (!res.ok) return;
        const list = await res.json();
        const latest = Array.isArray(list) ? list[0] : list;
        const tag = String(latest?.tag_name || '').trim();
        const assets = Array.isArray(latest?.assets) ? latest.assets : [];
        const exeAsset = assets.find((a: any) => String(a?.name || '').toLowerCase().endsWith('.exe'));
        const patchAsset = assets.find((a: any) => String(a?.name || '').endsWith('.zip') && String(a?.name || '').includes('Patch'));
        const url = String(exeAsset?.browser_download_url || 'https://omniko.space/download/windows').trim();
        const patchSizeMb = patchAsset?.size
          ? Math.round((Number(patchAsset.size) / (1024 * 1024)) * 10) / 10
          : exeAsset?.size
            ? Math.round((Number(exeAsset.size) / (1024 * 1024)) * 10) / 10
            : null;
        if (!cancelled && tag && url && isNewerVersion(tag, CURRENT_VERSION)) {
          setRelease({ tag, url, patchSizeMb });
        }
      } catch {
        // Offline or rate-limited: fail silently
      }
    };

    void check();
    const timer = window.setInterval(check, 6 * 60 * 60 * 1000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, []);

  if (isNativeApp() || !release || release.tag === dismissedTag) return null;

  return (
    <div
      className="fixed left-3 right-3 bottom-20 z-50 flex items-center justify-between gap-2 p-2.5 rounded-2xl bg-white/95 border border-emerald-500/40 shadow-lg backdrop-blur-xl text-xs text-emerald-950 transition-all md:left-auto md:right-4 md:bottom-4 md:max-w-sm"
    >
      <div className="flex items-center gap-2 min-w-0">
        <span className="relative flex h-2.5 w-2.5 shrink-0">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-500 opacity-75"></span>
          <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-emerald-600"></span>
        </span>
        <span className="font-medium text-[11px] sm:text-xs truncate">
          {downloadHint
            ? L(
                'Download avviato... apri il file Setup per aggiornare.',
                'Download started... run the Setup installer to update.',
              )
            : L(
                `Nuova versione: ${release.tag}${release.patchSizeMb ? ` (${release.patchSizeMb} MB)` : ''}`,
                `New version: ${release.tag}${release.patchSizeMb ? ` (${release.patchSizeMb} MB)` : ''}`,
              )}
        </span>
      </div>

      <div className="flex items-center gap-1.5 shrink-0">
        <a
          href={release.url}
          target="_blank"
          rel="noopener noreferrer"
          onClick={() => setDownloadHint(true)}
          className="px-2.5 py-1 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-[10px] font-semibold transition-all flex items-center gap-1"
        >
          <Download className="h-3 w-3" />
          <span>{L('Aggiorna', 'Update')}</span>
        </a>
        <button
          type="button"
          onClick={() => {
            setDismissedTag(release.tag);
            try {
              localStorage.setItem(DISMISS_KEY, release.tag);
            } catch {
              /* ignore */
            }
          }}
          className="p-1 rounded-xl bg-emerald-600/10 hover:bg-emerald-600/20 text-emerald-800 cursor-pointer"
          title={L('Nascondi per questa versione', 'Dismiss for this version')}
          aria-label={L('Chiudi avviso aggiornamento', 'Dismiss update notice')}
        >
          <X className="h-3 w-3" />
        </button>
      </div>
    </div>
  );
}
