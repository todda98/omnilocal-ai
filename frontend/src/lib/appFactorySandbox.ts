/**
 * App Factory opaque-origin sandbox policy & scoped postMessage bridge helpers.
 *
 * Generated App Factory micro-apps MUST run without `allow-same-origin` and
 * NEVER receive the master Omniko API token (`omnilocal_api_token`) in URL
 * fragments or localStorage. Instead, the parent Omniko host proxies only
 * `/api/apps/<slug>/state` requests for that exact app's slug.
 */

export const APP_BRIDGE_CHANNEL = 'omniko-app-bridge';

const BUILTIN_TRUSTED_SLUGS = new Set(['expense-tracker', 'allenamento-pro']);
const SLUG_PATTERN = /^[a-z0-9][a-z0-9-]{1,39}$/;
const OWNER_PATTERN = /^[a-zA-Z0-9._-]{1,64}$/;

export interface WebAppDescriptor {
  id?: string;
  name?: string;
  builtin?: boolean;
  target_url?: string;
  target_tab?: string;
}

export function extractAppSlug(targetUrl: string): string | null {
  const raw = String(targetUrl || '').trim();
  const match = raw.match(/(?:^|\/)apps\/([a-z0-9][a-z0-9-]{1,39})(?:\/|$|\?|#)/i);
  if (!match) return null;
  const slug = match[1].toLowerCase();
  return SLUG_PATTERN.test(slug) ? slug : null;
}

export function isBuiltinTrustedWebApp(app: WebAppDescriptor | null | undefined): boolean {
  if (!app) return false;
  if (app.builtin === true) return true;
  const slug = extractAppSlug(String(app.target_url || ''));
  if (slug && BUILTIN_TRUSTED_SLUGS.has(slug)) return true;
  if (app.id === 'builtin-expense-tracker' || app.id === 'allenamento-pro') return true;
  return false;
}

export function getWebAppSandboxAttr(isBuiltin: boolean): string {
  if (isBuiltin) {
    return 'allow-scripts allow-same-origin allow-forms allow-popups allow-downloads';
  }
  // True opaque-origin isolation: no allow-same-origin, no allow-top-navigation, no allow-popups.
  return 'allow-scripts allow-forms allow-downloads';
}

export function buildWebAppFrameUrl(
  targetUrl: string,
  getApi: (path: string) => string,
  isBuiltin: boolean,
  apiToken: string,
): string {
  const resolved = /^https?:\/\//i.test(targetUrl) ? targetUrl : getApi(targetUrl);
  if (!isBuiltin) {
    // Strip any accidental #token= fragment; generated apps never receive the master token.
    const [base] = resolved.split('#');
    return base;
  }
  const tok = (apiToken || '').trim();
  if (!tok) return resolved;
  const [base, hash = ''] = resolved.split('#');
  const hp = new URLSearchParams(hash);
  hp.set('token', tok);
  return `${base}#${hp.toString()}`;
}

export function sanitizeOwnerId(rawOwner: unknown): string {
  const s = String(rawOwner ?? '').trim();
  if (!s || !OWNER_PATTERN.test(s) || s.includes('..')) return 'default';
  return s;
}

/**
 * Strictly validates that an app-initiated bridge path targets ONLY the
 * state endpoint of its own slug: `/api/apps/<slug>/state` (+ optional query).
 */
export function isAllowedBridgePath(slug: string, rawPath: string): boolean {
  const cleanSlug = (slug || '').trim().toLowerCase();
  if (!SLUG_PATTERN.test(cleanSlug)) return false;
  const candidate = String(rawPath || '').trim();
  if (!candidate || candidate.includes('..') || /^https?:\/\//i.test(candidate) || candidate.startsWith('//')) {
    return false;
  }
  const [pathname] = candidate.split('?');
  return pathname === `/api/apps/${cleanSlug}/state`;
}
