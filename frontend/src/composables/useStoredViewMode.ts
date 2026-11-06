// 记住管理页面上次选择的卡片或列表显示方式

import { ref, watch } from 'vue'

export type StoredViewMode = 'grid' | 'list'

export function useStoredViewMode(storageKey: string, fallback: StoredViewMode = 'grid') {
  let initialValue = fallback

  try {
    const storedValue = window.localStorage.getItem(storageKey)

    if (storedValue === 'grid' || storedValue === 'list') {
      initialValue = storedValue
    }
  } catch {
    // 浏览器不允许使用本地存储时，继续使用默认显示方式
  }

  const viewMode = ref<StoredViewMode>(initialValue)

  watch(viewMode, (value) => {
    try {
      window.localStorage.setItem(storageKey, value)
    } catch {
      // 保存失败不影响页面正常切换显示方式
    }
  })

  return viewMode
}
