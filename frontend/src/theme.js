export const THEME_STORAGE_KEY = 'agentdesk-theme'

const THEMES = new Set(['dark', 'light'])

export function getInitialTheme() {
  if (typeof window === 'undefined') return 'dark'

  try {
    const storedTheme = window.localStorage.getItem(THEME_STORAGE_KEY)
    return THEMES.has(storedTheme) ? storedTheme : 'dark'
  } catch {
    return 'dark'
  }
}

export function applyTheme(theme) {
  if (typeof document === 'undefined') return

  const safeTheme = THEMES.has(theme) ? theme : 'dark'
  document.documentElement.dataset.theme = safeTheme
  document.documentElement.style.colorScheme = safeTheme
  document.querySelector('meta[name="theme-color"]')?.setAttribute(
    'content',
    safeTheme === 'dark' ? '#0b1220' : '#f3f6fb',
  )

  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, safeTheme)
  } catch {
    // Theme selection still works when browser storage is unavailable.
  }
}

export function nextTheme(theme) {
  return theme === 'light' ? 'dark' : 'light'
}
