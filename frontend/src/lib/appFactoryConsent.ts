/**
 * Consenso esplicito prima di aprire un'app generata dall'App Factory.
 *
 * La preferenza è locale al browser (localStorage) e NON è un controllo di
 * sicurezza lato server: l'app generata gira stessa origine di OmniLocal.
 * Serve a rendere visibile il rischio e a ricordare la scelta all'utente.
 */
export const APP_FACTORY_CONSENT_KEY = 'omnilocal_allow_app_factory';
export const APP_FACTORY_CONSENT_EVENT = 'omnilocal-app-factory-consent';

function getStorage(): Storage | null {
  try {
    return typeof localStorage !== 'undefined' ? localStorage : null;
  } catch {
    return null;
  }
}

export function isAppFactoryAllowed(): boolean {
  try {
    return getStorage()?.getItem(APP_FACTORY_CONSENT_KEY) === 'on';
  } catch {
    return false;
  }
}

export function setAppFactoryAllowed(allowed: boolean): void {
  const storage = getStorage();
  if (!storage) return;
  try {
    if (allowed) storage.setItem(APP_FACTORY_CONSENT_KEY, 'on');
    else storage.removeItem(APP_FACTORY_CONSENT_KEY);
  } catch {
    return;
  }
  if (typeof window !== 'undefined' && typeof window.dispatchEvent === 'function') {
    window.dispatchEvent(new CustomEvent(APP_FACTORY_CONSENT_EVENT));
  }
}
