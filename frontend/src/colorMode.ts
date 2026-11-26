import { readonly, ref } from 'vue'

/**
 * Light, dark or following the operating system, as in Bootstrap's color mode examples
 * (https://getbootstrap.com/docs/5.3/customize/color-modes/). Bootstrap switches its colors by the
 * data-bs-theme attribute on <html>.
 *
 * Bootstrap's examples set the attribute in an inline script at the top of <head>; our CSP forbids inline
 * scripts, so main.ts calls initColorMode() before mounting the app. The page is still empty until then.
 *
 * Without a stored choice the page is dark (decided 2026-11-26, PLAN_frontend/PLAN.md); "auto" stays selectable.
 */
export const COLOR_MODES = ['light', 'dark', 'auto'] as const
export type ColorMode = (typeof COLOR_MODES)[number]

/** Bootstrap Icons class per mode, the same as in Bootstrap's own color mode switcher */
export const COLOR_MODE_ICONS: Record<ColorMode, string> = {
  light: 'bi-sun-fill',
  dark: 'bi-moon-stars-fill',
  auto: 'bi-circle-half',
}

const STORAGE_KEY = 'color-mode'
const DEFAULT_MODE: ColorMode = 'dark'
const systemPrefersDark = window.matchMedia('(prefers-color-scheme: dark)')

const current = ref<ColorMode>(DEFAULT_MODE)
/** The chosen mode, for the switcher */
export const colorMode = readonly(current)

function isColorMode(value: string | null): value is ColorMode {
  return value !== null && (COLOR_MODES as readonly string[]).includes(value)
}

function apply(): void {
  const dark = current.value === 'dark' || (current.value === 'auto' && systemPrefersDark.matches)
  document.documentElement.dataset.bsTheme = dark ? 'dark' : 'light'
}

export function setColorMode(mode: ColorMode): void {
  current.value = mode
  localStorage.setItem(STORAGE_KEY, mode)
  apply()
}

/** Called once at startup, before the app is mounted. */
export function initColorMode(): void {
  const stored = localStorage.getItem(STORAGE_KEY)
  current.value = isColorMode(stored) ? stored : DEFAULT_MODE
  apply()
  // "auto" follows the system setting also when it changes while the page is open
  systemPrefersDark.addEventListener('change', apply)
}
