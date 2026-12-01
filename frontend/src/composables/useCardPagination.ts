import { computed, onMounted, onUnmounted, ref, type Ref } from 'vue'

import type { StoredViewMode } from '@/composables/useStoredViewMode'

const cardRows = [2, 3, 6]

/** 让卡片的列数和每页条数用同一套屏幕断点。列表式保留原有每页选项。 */
export function useCardPagination(
  viewMode: Ref<StoredViewMode>,
  columnsByWidth: ReadonlyArray<readonly [minWidth: number, columns: number]>,
  listSizes: readonly number[],
  defaultListSize: number,
  unit = '条',
) {
  const viewportWidth = ref(typeof window === 'undefined' ? 0 : window.innerWidth)
  const listSize = ref(defaultListSize)
  const cardPageOption = ref(1)
  const columns = computed(
    () => columnsByWidth.find(([minWidth]) => viewportWidth.value >= minWidth)?.[1] ?? 1,
  )
  const isCardView = computed(() => viewMode.value === 'grid')
  const cardGridStyle = computed(() => (
    isCardView.value ? { '--card-columns': columns.value } : undefined
  ))
  // 一到两列时也保留足够的卡片，手机端不用因为每页太少反复翻页。
  const cardSizes = computed(() => (
    columns.value <= 2 ? [8, 12, 24] : cardRows.map((rows) => rows * columns.value)
  ))
  const pageSize = computed(() => (
    isCardView.value ? cardSizes.value[cardPageOption.value]! : listSize.value
  ))
  const pageSizeOptions = computed(() => {
    const sizes = isCardView.value ? cardSizes.value : listSizes
    return sizes.map((size) => ({ label: `每页 ${size} ${unit}`, value: String(size) }))
  })

  /** 记住卡片的分页档位，窗口变宽或变窄后用新的列数重新算条数。 */
  function changePageSize(value: string) {
    const index = pageSizeOptions.value.findIndex((option) => option.value === value)
    if (index < 0) return
    if (isCardView.value) cardPageOption.value = index
    else listSize.value = Number(value)
  }

  /** 列数只看窗口宽度，侧边栏的伸缩不会触发重新分页。 */
  function updateViewportWidth() {
    viewportWidth.value = window.innerWidth
  }

  onMounted(() => {
    updateViewportWidth()
    window.addEventListener('resize', updateViewportWidth)
  })
  onUnmounted(() => window.removeEventListener('resize', updateViewportWidth))

  return { cardGridStyle, pageSize, pageSizeOptions, changePageSize }
}
