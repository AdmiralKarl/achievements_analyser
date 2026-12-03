import { ref, watch, type WatchSource } from 'vue'

/** Key of an achievement in a list that mixes games */
export const achievementKey = (item: { app_id: number; api_name: string }): string => `${item.app_id}/${item.api_name}`

/** Which row of a list has its panel open, by the row's key: only one at a time, and none once `closeOn` changes */
export function useOpenRow(closeOn: WatchSource) {
  const open = ref<string | null>(null)
  watch(closeOn, () => (open.value = null))
  return {
    isOpen: (key: string): boolean => open.value === key,
    toggleRow: (key: string): void => {
      open.value = open.value === key ? null : key
    },
  }
}
