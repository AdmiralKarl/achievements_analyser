import { ref, shallowRef, watch, type Ref } from 'vue'

import { useReauthStore } from '@/stores/reauth'

/**
 * Sends the change of a user dialog (T14). If the server wants the password first, it is asked for and the change
 * sent once more, so the inputs stay. Done, the dialog closes and `done` gets the message for the page.
 * `reset` fills the inputs anew each time the dialog opens, also if it is already open when it is created: the page
 * creates its dialogs only once a user is chosen, and that is the moment the first one opens.
 */
export function useUserChange(open: Ref<boolean>, done: (message: string) => void, reset: () => void = () => undefined) {
  const reauth = useReauthStore()
  const busy = ref(false)
  const error = shallowRef<unknown>(null)

  watch(
    open,
    (isOpen) => {
      if (!isOpen) return
      error.value = null
      reset()
    },
    { immediate: true },
  )

  async function send(change: () => Promise<unknown>, message: () => string): Promise<void> {
    if (busy.value) return
    busy.value = true
    error.value = null
    try {
      await reauth.withFreshLogin(change)
      open.value = false
      done(message())
    } catch (caught) {
      error.value = caught
    } finally {
      busy.value = false
    }
  }

  return { busy, error, send }
}
