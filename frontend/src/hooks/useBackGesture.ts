import { useEffect } from 'react';
import { triggerAppBack } from '../lib/backNavigation';

interface UseBackGestureOptions {
  /** Chiamato quando si fa swipe dal bordo sinistro sulla schermata radice (es. apre la sidebar). */
  onRootLeftEdgeSwipe?: () => void;
}

/**
 * Gesture tattili "Indietro" globali per OmniLocal AI (APK Android, PWA, browser mobile):
 *  - Swipe dal bordo sinistro verso destra (o dal bordo destro verso sinistra) con
 *    indicatore pillola `←` fluido che segue il dito;
 *  - Espone `window.__omniLocalHandleBack()` chiamato dalla gesture Indietro nativa
 *    di Android (`MainActivity.java` OnBackPressedDispatcher).
 */
export function useBackGesture({ onRootLeftEdgeSwipe }: UseBackGestureOptions = {}): void {
  useEffect(() => {
    const w = window as any;
    w.__omniLocalHandleBack = (): 'handled' | 'exit' => (triggerAppBack() ? 'handled' : 'exit');
    return () => {
      if (w.__omniLocalHandleBack) delete w.__omniLocalHandleBack;
    };
  }, []);

  useEffect(() => {
    let pill: HTMLDivElement | null = null;
    const ensurePill = () => {
      if (pill && pill.parentNode) return pill;
      pill = document.createElement('div');
      pill.setAttribute('aria-hidden', 'true');
      pill.style.cssText =
        'position:fixed;top:50%;left:0;transform:translate(-56px,-50%);width:42px;height:42px;' +
        'border-radius:9999px;background:rgba(24,24,27,0.88);color:#fff;' +
        'border:1px solid rgba(255,255,255,0.2);display:flex;align-items:center;justify-content:center;' +
        'font:600 18px/1 system-ui,sans-serif;z-index:2147483647;pointer-events:none;' +
        'box-shadow:0 8px 24px rgba(0,0,0,0.32);opacity:0;transition:opacity 120ms ease;';
      pill.textContent = '\u2190';
      document.body.appendChild(pill);
      return pill;
    };

    let activeEdge: 'left' | 'right' | null = null;
    let sx = 0;
    let sy = 0;
    let lastDx = 0;
    let locked = false;
    const LEFT_EDGE = 28;
    const RIGHT_EDGE = 24;
    const THRESH = 64;

    const onTouchStart = (ev: TouchEvent) => {
      if (!ev.touches || ev.touches.length !== 1) return;
      const t = ev.touches[0];
      const vw = window.innerWidth || document.documentElement.clientWidth || 400;
      if (t.clientX <= LEFT_EDGE) {
        activeEdge = 'left';
      } else if (t.clientX >= vw - RIGHT_EDGE) {
        activeEdge = 'right';
      } else {
        activeEdge = null;
        return;
      }
      sx = t.clientX;
      sy = t.clientY;
      lastDx = 0;
      locked = false;
    };

    const onTouchMove = (ev: TouchEvent) => {
      if (!activeEdge || !ev.touches || ev.touches.length !== 1) return;
      const t = ev.touches[0];
      const dx = t.clientX - sx;
      const dy = t.clientY - sy;
      const dirDx = activeEdge === 'left' ? dx : -dx;
      if (!locked) {
        if (Math.abs(dy) > 18 && Math.abs(dy) > Math.abs(dx)) {
          activeEdge = null;
          return;
        }
        if (dirDx > 14 && dirDx > Math.abs(dy) * 1.35) {
          locked = true;
        } else {
          return;
        }
      }
      lastDx = dirDx;
      const p = ensurePill();
      const prog = Math.min(1, Math.max(0, dirDx / THRESH));
      p.style.opacity = String(0.35 + prog * 0.65);
      if (activeEdge === 'left') {
        p.style.left = '0';
        p.style.right = 'auto';
        p.style.transform = `translate(${Math.round(-44 + prog * 58)}px,-50%) scale(${0.85 + prog * 0.2})`;
      } else {
        p.style.right = '0';
        p.style.left = 'auto';
        p.style.transform = `translate(${Math.round(44 - prog * 58)}px,-50%) scale(${0.85 + prog * 0.2})`;
      }
      p.style.background = prog >= 1 ? 'rgba(16,185,129,0.92)' : 'rgba(24,24,27,0.88)';
    };

    const finish = () => {
      const triggered = Boolean(activeEdge && locked && lastDx >= THRESH);
      const edge = activeEdge;
      activeEdge = null;
      locked = false;
      lastDx = 0;
      if (pill) {
        pill.style.opacity = '0';
        pill.style.transform = 'translate(-56px,-50%)';
      }
      if (triggered) {
        const handled = triggerAppBack();
        if (!handled && edge === 'left' && onRootLeftEdgeSwipe) {
          onRootLeftEdgeSwipe();
        }
      }
    };

    document.addEventListener('touchstart', onTouchStart, { passive: true });
    document.addEventListener('touchmove', onTouchMove, { passive: true });
    document.addEventListener('touchend', finish, { passive: true });
    document.addEventListener('touchcancel', finish, { passive: true });

    return () => {
      document.removeEventListener('touchstart', onTouchStart);
      document.removeEventListener('touchmove', onTouchMove);
      document.removeEventListener('touchend', finish);
      document.removeEventListener('touchcancel', finish);
      if (pill && pill.parentNode) pill.parentNode.removeChild(pill);
    };
  }, [onRootLeftEdgeSwipe]);
}
