/**
 * Whether a click on a row means the row itself, e.g. to open the panel below it. Links and buttons in the row do their
 * own thing, and whoever just selected text does not want anything to open.
 */
export function isRowClick(event: MouseEvent): boolean {
  return !(event.target as Element).closest('a, button') && document.getSelection()?.type !== 'Range'
}
