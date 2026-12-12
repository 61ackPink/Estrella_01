// 库存和组合查询共用账号、仓库和默认值。每个页面各自读取选中仓的结果。

import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'

import { getApiErrorMessage, getApiErrorStatus } from '@/api/error'
import { getInventoryConnectionOptions, getInventoryWarehouseOptions } from '@/modules/inventory/api'
import type { InventoryConnectionOptions, InventoryWarehouseOptions } from '@/modules/inventory/types'
import { usePermissionStore } from '@/stores/permission'

const regionNames = new Intl.DisplayNames('zh-CN', { type: 'region', fallback: 'none' })

/** 地区编码转成中文名称，接口没给地区时显示提示。 */
function regionLabel(code: string | null) {
  if (!code) return '地区未提供'
  return /^[a-z]{2}$/i.test(code) ? (regionNames.of(code.toUpperCase()) ?? code) : code
}

/** 复用选仓流程，由调用页指定查看权限，以及切仓后清理和读取哪些数据。 */
export function useInventoryWarehouseSelection({
  permissionCode,
  clearResults,
  readFirstPage,
  readConnections = getInventoryConnectionOptions,
  readWarehouses = getInventoryWarehouseOptions,
}: {
  permissionCode: string
  clearResults: () => void
  readFirstPage: () => void
  readConnections?: () => Promise<{ data: InventoryConnectionOptions }>
  readWarehouses?: (id: number) => Promise<{ data: Omit<InventoryWarehouseOptions, 'synced_at'> & { synced_at?: string | null } }>
}) {
  const permissionStore = usePermissionStore()
  const canView = computed(() => permissionStore.hasPermission(permissionCode))
  const connections = shallowRef<InventoryConnectionOptions | null>(null)
  const warehouses = shallowRef<(Omit<InventoryWarehouseOptions, 'synced_at'> & { synced_at?: string | null }) | null>(null)
  const connectionId = ref<number | null>(null)
  const warehouseCode = ref('')
  const loading = ref(false)
  const denied = ref(false)
  const error = ref('')
  let revision = 0

  const connectionOptions = computed(() =>
    (connections.value?.connections ?? []).map((item) => ({
      value: String(item.id),
      label: item.name,
    })),
  )
  const warehouseOptions = computed(() =>
    (warehouses.value?.warehouses ?? []).map((item) => ({
      value: item.warehouse_code,
      label: `${item.name || `仓库 ${item.warehouse_code}`} · ${regionLabel(item.site_code)}`,
    })),
  )
  const selectedWarehouseLabel = computed(() =>
    warehouseOptions.value.find((option) => option.value === warehouseCode.value)?.label,
  )
  const selectedWarehouseId = computed(() =>
    warehouses.value?.warehouses.find((item) => item.warehouse_code === warehouseCode.value)?.id,
  )
  const selectionEmptyTitle = computed(() => {
    if (!connectionOptions.value.length) return '暂无启用的海外仓账号'
    if (connectionId.value === null) return '请选择库存账号'
    if (warehouses.value?.synced_at === null) return '尚未同步仓库'
    if (!warehouseOptions.value.length) return '该账号暂无可用仓库'
    return ''
  })
  const selectionEmptyDescription = computed(() =>
    warehouses.value?.synced_at === null ? '请联系管理员同步仓库。' : '',
  )

  /** 每次新请求都作废上一次请求，切仓后不会收到旧仓的数据。 */
  function beginRequest() {
    loading.value = true
    error.value = ''
    return ++revision
  }

  /** 只有最新且仍有权限的请求能更新数据。 */
  function isCurrent(requestRevision: number) {
    return requestRevision === revision && canView.value
  }

  /** 旧请求结束时不能关掉新请求的加载提示。 */
  function finishRequest(requestRevision: number) {
    if (isCurrent(requestRevision)) loading.value = false
  }

  /** 普通错误保留后端提示。权限失效还要清除选项和查询结果。 */
  function showError(cause: unknown) {
    error.value = getApiErrorMessage(cause)
    const status = getApiErrorStatus(cause)
    if (status === 401 || status === 403) {
      denied.value = true
      connections.value = null
      warehouses.value = null
      clearResults()
    }
  }

  /** 读取库存账号，只自动选择后端确认有效的默认账号。 */
  async function loadConnections() {
    const requestRevision = beginRequest()
    try {
      const { data } = await readConnections()
      if (!isCurrent(requestRevision)) return
      connections.value = data
      const defaultId = data.default_connection_id
      if (defaultId !== null && data.connections.some((item) => item.id === defaultId)) {
        void loadWarehouses(defaultId)
      }
    } catch (cause) {
      if (isCurrent(requestRevision)) showError(cause)
    } finally {
      finishRequest(requestRevision)
    }
  }

  /** 换账号先清掉旧仓和结果，再加载新账号下的有效仓库。 */
  async function loadWarehouses(id: number) {
    const requestRevision = beginRequest()
    connectionId.value = id
    warehouses.value = null
    warehouseCode.value = ''
    clearResults()
    try {
      const { data } = await readWarehouses(id)
      if (!isCurrent(requestRevision)) return
      warehouses.value = data
      if (data.default_warehouse_code) chooseWarehouse(data.default_warehouse_code)
    } catch (cause) {
      if (isCurrent(requestRevision)) showError(cause)
    } finally {
      finishRequest(requestRevision)
    }
  }

  /** 以接口返回的账号编号为准，忽略空选项和当前账号。 */
  function chooseConnection(value: string) {
    const id = connections.value?.connections.find((item) => String(item.id) === value)?.id
    if (id !== undefined && id !== connectionId.value) void loadWarehouses(id)
  }

  /** 手选和默认仓走同样的校验，选中后从新仓第一页开始。 */
  function chooseWarehouse(code: string) {
    if (code === warehouseCode.value || !warehouseOptions.value.some((item) => item.value === code))
      return
    warehouseCode.value = code
    clearResults()
    readFirstPage()
  }

  /** 账号或仓库选项加载失败时，从失败的步骤继续。 */
  function retryOptions() {
    if (!connections.value) void loadConnections()
    else if (!warehouses.value && connectionId.value !== null) void loadWarehouses(connectionId.value)
    else return false
    return true
  }

  /** 权限变化时作废当前请求，获得查看权限后重新加载选项。 */
  function resetAccess(allowed: boolean) {
    revision += 1
    connections.value = null
    warehouses.value = null
    clearResults()
    connectionId.value = null
    warehouseCode.value = ''
    loading.value = false
    denied.value = false
    error.value = ''
    if (allowed) void loadConnections()
  }

  watch(canView, resetAccess, { immediate: true })
  onBeforeUnmount(() => {
    revision += 1
  })

  return {
    canView, denied, error, loading,
    connectionId, warehouseCode, connectionOptions, warehouseOptions, selectedWarehouseLabel, selectedWarehouseId,
    selectionEmptyTitle, selectionEmptyDescription,
    chooseConnection, chooseWarehouse, retryOptions,
    beginRequest, finishRequest, isCurrent, showError,
  }
}
