import { useCallback, useEffect, useState } from 'react';
import {
  APP_FACTORY_CONSENT_EVENT,
  isAppFactoryAllowed,
  setAppFactoryAllowed,
} from '../lib/appFactoryConsent';

/**
 * Legge e aggiorna la preferenza "consenti App Factory" del browser,
 * sincronizzandola tra le viste e tra le schede aperte.
 */
export function useAppFactoryConsent(): readonly [boolean, (allowed: boolean) => void] {
  const [allowed, setAllowed] = useState<boolean>(() => isAppFactoryAllowed());

  useEffect(() => {
    const sync = () => setAllowed(isAppFactoryAllowed());
    window.addEventListener(APP_FACTORY_CONSENT_EVENT, sync);
    window.addEventListener('storage', sync);
    return () => {
      window.removeEventListener(APP_FACTORY_CONSENT_EVENT, sync);
      window.removeEventListener('storage', sync);
    };
  }, []);

  const update = useCallback((next: boolean) => {
    setAppFactoryAllowed(next);
    setAllowed(next);
  }, []);

  return [allowed, update] as const;
}
