import { create } from 'zustand'

type Theme = 'dark' | 'light'

const STORAGE_KEY = 'expense-theme'

function initial(): Theme {
  const saved = localStorage.getItem(STORAGE_KEY)
  if (saved === 'light' || saved === 'dark') return saved
  return 'dark' // dark-first, the hero look
}

function apply(theme: Theme) {
  document.documentElement.classList.toggle('dark', theme === 'dark')
}

interface ThemeState {
  theme: Theme
  toggle: () => void
  set: (t: Theme) => void
}

export const useTheme = create<ThemeState>((set, get) => ({
  theme: initial(),
  toggle: () => get().set(get().theme === 'dark' ? 'light' : 'dark'),
  set: (t) => {
    localStorage.setItem(STORAGE_KEY, t)
    apply(t)
    set({ theme: t })
  },
}))

// Apply the stored theme as early as possible.
apply(useTheme.getState().theme)

/**
 * Chart chrome and series colors for the active theme.
 *
 * `series` is deliberately small: money in, money out, a neutral for the
 * secondary line, and one accent. Green and red stay — on a statement they
 * carry meaning, not decoration — but every other series is grey, so a chart
 * says one thing rather than competing for attention with the figures.
 */
export function chartChrome(theme: Theme) {
  return theme === 'dark'
    ? {
        grid: '#2c2c2a',
        axis: '#71717a',
        tooltipBg: '#1e1e22',
        tooltipFg: '#f4f4f5',
        series: {
          positive: '#34d399',
          negative: '#f87171',
          neutral: '#6b7280',
          accent: '#60a5fa',
        },
      }
    : {
        grid: '#e4e4e7',
        axis: '#a1a1aa',
        tooltipBg: '#ffffff',
        tooltipFg: '#0a0a0b',
        series: {
          positive: '#16a34a',
          negative: '#dc2626',
          neutral: '#9ca3af',
          accent: '#2563eb',
        },
      }
}
