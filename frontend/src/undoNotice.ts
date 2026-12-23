/** What UndoToast shows */
export interface UndoNotice {
  text: string
  failed: boolean
  undo: (() => void) | null
}
