import { computed, ref, shallowRef, watch } from 'vue'
import { useCardPagination } from '@/composables/useCardPagination'
import { useMessage } from '@/composables/useMessage'
import { useStoredViewMode } from '@/composables/useStoredViewMode'
import type { InventorySnapshot } from './types'
import { useInventoryWarehouseSelection } from './useInventoryWarehouseSelection'

const nameOrder = new Intl.Collator('zh-CN', { numeric: true, sensitivity: 'base' })

interface InventoryQueryOptions<Row> {
  permissionCode: string
  optionPermissions?: readonly string[]
  viewModeKey: string
  stockLabel: string
  fetchStock: (params: { connection_id: number; warehouse_id: number }) => Promise<{ data: InventorySnapshot<Row> }>
  matches: (row: Row, term: string, availability: string) => boolean
  nameOf: (row: Row) => string
  quantityOf: (row: Row) => number | null
}

/** 两个页面共用整仓读取和本地查询，搜索字段和排序依据由各页面决定。 */
export function useInventoryQuery<Row>(options: InventoryQueryOptions<Row>) {
  const snapshot = shallowRef<InventorySnapshot<Row> | null>(null)
  const selectedRow = shallowRef<Row | null>(null)
  const keyword = ref('')
  const availability = ref('all')
  const sortOrder = ref('original')
  const currentPage = ref(1)
  const version = ref(0)
  const viewMode = useStoredViewMode(options.viewModeKey, 'list')
  const message = useMessage()
  const { cardGridStyle, pageSize, pageSizeOptions, changePageSize } = useCardPagination(
    viewMode, [[2200, 10], [1940, 8], [1720, 7], [1510, 6], [1300, 5], [1100, 4], [661, 3], [0, 2]],
    [5, 20, 50, 100], 20,
  )
  const {
    canView, denied, error, loading, connectionId, warehouseCode, selectedWarehouseId,
    connectionOptions, warehouseOptions, selectedWarehouseLabel, selectionEmptyTitle,
    chooseConnection, chooseWarehouse, retryOptions, beginRequest, finishRequest, isCurrent, showError,
  } = useInventoryWarehouseSelection({
    permissionCode: options.permissionCode,
    optionPermissions: options.optionPermissions,
    clearResults: clearStock, readFirstPage: loadStock,
  })

  const normalizedKeyword = computed(() => keyword.value.trim().toLowerCase())
  const filtered = computed(() => (snapshot.value?.results ?? []).filter((row) =>
    options.matches(row, normalizedKeyword.value, availability.value),
  ))
  const sorted = computed(() => {
    if (sortOrder.value === 'original') return filtered.value
    // 在副本上排序，切回默认排序时还能恢复接口返回的顺序。
    return [...filtered.value].sort((left, right) => {
      if (sortOrder.value === 'name') return nameOrder.compare(options.nameOf(left), options.nameOf(right))
      const a = options.quantityOf(left)
      const b = options.quantityOf(right)
      // 数量未知的商品始终放在最后，零库存仍然参与排序。
      if (a === null || b === null) return Number(a === null) - Number(b === null)
      return (a - b) * (sortOrder.value === 'high' ? -1 : 1)
    })
  })
  const totalPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / pageSize.value)))
  const visibleRows = computed(() => sorted.value.slice(
    (currentPage.value - 1) * pageSize.value, currentPage.value * pageSize.value,
  ))
  const readTime = computed(() => snapshot.value
    ? new Date(snapshot.value.fetched_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }) : '')
  const readClock = computed(() => snapshot.value
    ? new Date(snapshot.value.fetched_at).toLocaleTimeString('zh-CN', { timeZone: 'Asia/Shanghai' }) : '')

  /** 切换仓库或失去权限时，关闭商品详情并清掉旧库存和筛选条件。 */
  function clearStock() {
    selectedRow.value = null
    snapshot.value = null
    keyword.value = ''
    availability.value = 'all'
    currentPage.value = 1
  }

  /** 只读取当前仓的库存，刷新后不再展示上一批商品的详情。 */
  async function loadStock() {
    if (!canView.value || denied.value || connectionId.value === null || selectedWarehouseId.value === undefined) return
    const id = beginRequest()
    try {
      const { data } = await options.fetchStock({ connection_id: connectionId.value, warehouse_id: selectedWarehouseId.value })
      if (!isCurrent(id)) return
      selectedRow.value = null
      snapshot.value = data
      currentPage.value = 1
      version.value += 1
      return true
    } catch (cause) {
      if (isCurrent(id)) {
        showError(cause)
        return false
      }
    } finally {
      finishRequest(id)
    }
  }

  /** 只有手动刷新显示消息，切仓继续用数据区的加载状态。 */
  async function refreshStock() {
    if (loading.value || selectedWarehouseId.value === undefined) return
    const notice = message.info('正在刷新' + options.stockLabel)
    const refreshed = await loadStock()
    message.dismiss(notice)
    if (refreshed === true) message.success(options.stockLabel + '已刷新')
    else if (refreshed === false) message.error(error.value)
  }

  /** 重试选项或当前仓库存，从失败的步骤继续。 */
  function retry() {
    if (!loading.value && !denied.value && !retryOptions()) void loadStock()
  }

  watch([keyword, availability, sortOrder, pageSize], () => { currentPage.value = 1 })

  return {
    canView, denied, error, loading, connectionId, warehouseCode, selectedWarehouseId,
    connectionOptions, warehouseOptions, selectedWarehouseLabel, selectionEmptyTitle,
    chooseConnection, chooseWarehouse, loadStock, refreshStock, retry,
    snapshot, selectedRow, keyword, normalizedKeyword, availability, sortOrder, version,
    viewMode, cardGridStyle, pageSize, pageSizeOptions, changePageSize, currentPage,
    filtered, visibleRows, totalPages, readTime, readClock,
  }
}
