import { createI18n } from 'vue-i18n'

import type english from '@/locales/english.json'

/**
 * The languages of the interface: one file per value of the backend's Language enum (game_enums.py),
 * e.g. locales/german.json. tests/test_frontend_locales.py checks that files and enum stay in sync.
 * Each file names its own BCP 47 code (used by vue-i18n and the browser's Intl formatting) and its own name.
 */
type MessageSchema = typeof english
export type Language = string

const files = import.meta.glob<MessageSchema>('./locales/*.json', { eager: true, import: 'default' })

/** Language (file name without .json) → its messages */
const MESSAGES: Record<Language, MessageSchema> = Object.fromEntries(
  Object.entries(files).map(([path, messages]) => [path.replace(/^.*\/(.*)\.json$/, '$1'), messages]),
)
export const LANGUAGES: Language[] = Object.keys(MESSAGES).sort()

const STORAGE_KEY = 'language'
const FALLBACK: Language = 'english'

export function localeOf(language: Language): string {
  return MESSAGES[language]?.language.code ?? MESSAGES[FALLBACK]!.language.code
}

/** The language's name in itself, e.g. "Deutsch" */
export function nameOf(language: Language): string {
  return MESSAGES[language]?.language.name ?? language
}

/** The Language of a vue-i18n locale such as 'de'. */
export function languageOf(locale: string): Language {
  return LANGUAGES.find((language) => localeOf(language) === locale) ?? FALLBACK
}

export const i18n = createI18n<[MessageSchema], string, false>({
  legacy: false,
  locale: localeOf(FALLBACK),
  fallbackLocale: localeOf(FALLBACK),
  messages: Object.fromEntries(LANGUAGES.map((language) => [localeOf(language), MESSAGES[language]!])),
})

/** The language chosen before (stored in the browser), else the first browser language we support. */
function initialLanguage(): Language {
  const stored = localStorage.getItem(STORAGE_KEY)
  if (stored !== null && LANGUAGES.includes(stored)) {
    return stored
  }
  for (const browserLocale of navigator.languages) {
    const code = browserLocale.split('-')[0]
    const match = LANGUAGES.find((language) => localeOf(language) === code)
    if (match !== undefined) {
      return match
    }
  }
  return FALLBACK
}

export function setLanguage(language: Language, remember = true): void {
  const locale = localeOf(language)
  i18n.global.locale.value = locale
  document.documentElement.lang = locale
  if (remember) {
    localStorage.setItem(STORAGE_KEY, language)
  }
}

/** Called once at startup, before the app is mounted. */
export function initLanguage(): void {
  setLanguage(initialLanguage(), false)
}
