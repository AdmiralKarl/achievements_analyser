import { defineStore } from 'pinia'
import { ref } from 'vue'

import { ApiError, getJson, postJson } from '@/api/client'
import type { Freshness } from '@/api/types'

/** As FRESHNESS in web/auth/security.py: how long the password counts after it was entered, for the dialog's text */
export const FRESH_MINUTES = 10

const FRESHNESS_PATH = '/api/me/freshness'
/** Flask-Security's endpoint (web/auth/security.py); counts wrong passwords like the login */
const VERIFY_PATH = '/api/auth/verify'

/** The server wants the password again before this change (403, web/auth/security.py) */
export const isReauthRequired = (error: unknown): boolean => error instanceof ApiError && error.code === 'reauth_required'

/**
 * Asking for the password again before sensitive changes (PLAN_frontend/PLAN.md, T14). ReauthDialog in AppLayout
 * shows the question while `asking` is true; everyone who asks at the same time gets the same answer.
 *
 * Two ways in, both needed:
 * - `ensureFresh` before a dialog opens, so its inputs are not typed in vain
 * - `withFreshLogin` when the change is sent: the server checks again, and the time may have run out while typing
 */
export const useReauthStore = defineStore('reauth', () => {
  const asking = ref(false)
  let question: Promise<boolean> | null = null
  let answer: ((confirmed: boolean) => void) | null = null

  /** Shows the password dialog. true once the password is confirmed, false if the user cancelled. */
  function askPassword(): Promise<boolean> {
    question ??= new Promise<boolean>((resolve) => {
      answer = resolve
      asking.value = true
    })
    return question
  }

  function finish(confirmed: boolean): void {
    const resolve = answer
    question = answer = null
    asking.value = false
    resolve?.(confirmed)
  }

  /** Throws ApiError if the server refuses: 400 wrong password, 429 locked. */
  async function verify(password: string): Promise<void> {
    await postJson(VERIFY_PATH, { password })
  }

  /** From the dialog. Throws ApiError and leaves it open if the server refuses. */
  async function confirm(password: string): Promise<void> {
    await verify(password)
    finish(true)
  }

  function cancel(): void {
    finish(false)
  }

  /** For a dialog that asks for the password itself, with verify, instead of in a second dialog */
  async function needsPassword(): Promise<boolean> {
    const { fresh_seconds: freshSeconds } = await getJson<Freshness>(FRESHNESS_PATH)
    return freshSeconds <= 0
  }

  /** Before a dialog opens: true if the password needs no prompt or was just confirmed, false if cancelled. */
  async function ensureFresh(): Promise<boolean> {
    return !(await needsPassword()) || askPassword()
  }

  /**
   * Sends a change; if the server wants the password first, asks for it and sends the change once more.
   * Cancelled, the server's 403 is thrown, so the form shows errors.reauth_required.
   */
  async function withFreshLogin<T>(change: () => Promise<T>): Promise<T> {
    try {
      return await change()
    } catch (error) {
      if (!isReauthRequired(error) || !(await askPassword())) throw error
      return change()
    }
  }

  return { asking, askPassword, verify, confirm, cancel, needsPassword, ensureFresh, withFreshLogin }
})
