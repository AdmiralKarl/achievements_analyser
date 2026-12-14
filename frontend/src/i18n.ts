import type { WritableComputedRef } from 'vue'
import { createI18n } from 'vue-i18n'

import english from '@/locales/english.json'

/**
 * The languages of the interface: one file per value of the backend's Language enum (core/game_enums.py),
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
  return (MESSAGES[language] ?? english).language.code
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
  // eslint-disable-next-line @typescript-eslint/no-deprecated -- needed until vue-i18n 12, which only has this mode
  legacy: false,
  locale: localeOf(FALLBACK),
  fallbackLocale: localeOf(FALLBACK),
  messages: Object.fromEntries(Object.values(MESSAGES).map((messages) => [messages.language.code, messages])),
})

/** Dotted paths of all texts, e.g. 'home.welcome.title' */
type TextPaths<T> = { [K in keyof T & string]: T[K] extends string ? K : `${K}.${TextPaths<T[K]>}` }[keyof T & string]
export type MessageKey = TextPaths<MessageSchema>

/** vue-i18n's t() takes any string as key, whatever types it is given; this one only takes keys that exist. */
type Translate = (key: MessageKey, named?: Record<string, unknown>, plural?: number) => string

/**
 * Texts and language for components and composables; use it instead of vue-i18n's function of the same name. A wrong
 * key is a type error, also in keys put together from parts, as long as the parts have literal types. All texts are
 * global (no component has its own), so this needs no component around it either.
 */
export function useI18n(): { t: Translate; locale: WritableComputedRef<string> } {
  return { t: i18n.global.t, locale: i18n.global.locale }
}

/** For keys that are only known at runtime, e.g. from an answer of the API */
export function isMessageKey(key: string): key is MessageKey {
  return i18n.global.te(key)
}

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
