<script setup lang="ts">
// 新版连接详情下的仓库清单。同步、启停和默认仓分别使用对应权限。
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { getApiErrorMessage } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import { useMessage } from '@/composables/useMessage'
import {
  listIntegrationWarehouses, readIntegrationDefaultWarehouse, saveIntegrationDefaultWarehouse,
  syncIntegrationWarehouses, updateIntegrationWarehouse,
  type IntegrationPage, type IntegrationWarehouse,
} from '@/modules/integrations/api'
import { usePermissionStore } from '@/stores/permission'

const props = defineProps<{ connectionId: number }>()
const emit = defineEmits<{ 'busy-change': [value: boolean] }>()
const permissions = usePermissionStore()
const message = useMessage()
const canView = computed(() => permissions.hasPermission('warehouse.catalog.view'))
const canSync = computed(() => permissions.hasPermission('warehouse.catalog.sync'))
const canChangeStatus = computed(() => permissions.hasPermission('warehouse.catalog.change_status'))
const canChangeDefault = computed(() => permissions.hasPermission('warehouse.defaults.change'))
const page = shallowRef<IntegrationPage<IntegrationWarehouse> | null>(null)
const defaultWarehouse = shallowRef<IntegrationWarehouse | null>(null)
const loading = ref(false)
const error = ref('')
const busy = ref<'sync' | 'default' | 'status' | null>(null)
const version = ref(0)
let revision = 0
let alive = true

/** 同时读取当前页和默认仓，关闭详情后丢弃旧请求。 */
async function load(target = page.value?.page ?? 1) {
  if (!canView.value) return
  const id = ++revision
  loading.value = true
  error.value = ''
  try {
    const [catalog, defaults] = await Promise.all([
      listIntegrationWarehouses(props.connectionId, target),
      readIntegrationDefaultWarehouse(props.connectionId),
    ])
    if (id !== revision) return
    page.value = catalog.data
    defaultWarehouse.value = defaults.data.default_warehouse
    version.value += 1
  } catch (cause) {
    if (id === revision) error.value = getApiErrorMessage(cause)
  } finally {
    if (id === revision) loading.value = false
  }
}

/** 同步成功后刷新清单，消息用后端实际返回的数量。 */
async function sync() {
  if (!canSync.value || busy.value || loading.value) return
  busy.value = 'sync'
  try {
    const { data } = await syncIntegrationWarehouses(props.connectionId)
    if (!alive) return
    message.success(`新增 ${data.added_count} 个，更新 ${data.updated_count} 个，未返回 ${data.missing_codes.length} 个`)
    await load(1)
  } catch (cause) {
    if (alive) message.error(getApiErrorMessage(cause))
  } finally {
    busy.value = null
  }
}

/** 保存成功才修改这一行。后端拒绝停用默认仓时保持原状态。 */
async function toggleStatus(row: IntegrationWarehouse) {
  if (!canChangeStatus.value || busy.value || loading.value) return
  busy.value = 'status'
  try {
    const { data } = await updateIntegrationWarehouse(props.connectionId, row.id, !row.is_enabled)
    if (alive && page.value) {
      page.value = { ...page.value, results: page.value.results.map((item) => item.id === row.id ? data : item) }
    }
  } catch (cause) {
    if (alive) message.error(getApiErrorMessage(cause))
  } finally {
    busy.value = null
  }
}

/** 同一按钮设置或清除默认仓，回显后端确认的结果。 */
async function changeDefault(row: IntegrationWarehouse) {
  if (!canChangeDefault.value || busy.value || loading.value) return
  const id = defaultWarehouse.value?.id === row.id ? null : row.id
  if (id !== null && !row.is_enabled) return
  busy.value = 'default'
  try {
    const { data } = await saveIntegrationDefaultWarehouse(props.connectionId, id)
    if (alive) defaultWarehouse.value = data.default_warehouse
  } catch (cause) {
    if (alive) message.error(getApiErrorMessage(cause))
  } finally {
    busy.value = null
  }
}

onMounted(() => { void load(1) })
watch(busy, (value) => emit('busy-change', !!value))
onBeforeUnmount(() => { alive = false; revision += 1; emit('busy-change', false) })
</script>

<template>
  <section class="warehouse-panel">
    <div class="warehouse-toolbar">
      <div v-if="canView" class="warehouse-summary">
        <AppStatusBadge v-if="page" variant="neutral">共 {{ page.count }} 个仓库</AppStatusBadge>
        <span v-if="defaultWarehouse">默认仓库 · {{ defaultWarehouse.name || defaultWarehouse.warehouse_code }}</span>
      </div>
      <AppButton v-if="canSync" variant="secondary" :loading="busy === 'sync'" :disabled="!!busy || loading"
        loading-text="同步中" @click="sync">
        <template #icon><i class="bi bi-arrow-repeat" aria-hidden="true"></i></template>
        同步仓库
      </AppButton>
    </div>
    <AppDataRegion v-if="canView" :loading="loading && !page" :updating="loading && !!page"
      :error="error" :empty="!page?.results.length" :content-key="version" empty-title="暂无仓库"
      @retry="load()">
      <ul class="warehouse-list">
        <li v-for="row in page?.results" :key="row.id" class="app-switch-row warehouse-entry">
          <div class="warehouse-identity">
            <strong>{{ row.name || row.warehouse_code }}</strong>
            <div class="warehouse-meta">
              <span>编码 {{ row.warehouse_code }}</span>
              <AppStatusBadge v-if="row.site_code" variant="neutral" compact>{{ row.site_code }}</AppStatusBadge>
              <AppStatusBadge v-if="row.id === defaultWarehouse?.id" variant="info" compact>默认</AppStatusBadge>
            </div>
          </div>
          <div class="warehouse-actions">
            <AppButton v-if="canChangeDefault && (row.is_enabled || row.id === defaultWarehouse?.id)"
              variant="secondary" :disabled="!!busy || loading" @click="changeDefault(row)">
              {{ row.id === defaultWarehouse?.id ? '取消默认' : '设为默认' }}
            </AppButton>
            <div class="warehouse-switch">
              <span>{{ row.is_enabled ? '已启用' : '已停用' }}</span>
              <button v-if="canChangeStatus" type="button" role="switch" :aria-label="`启用仓库 ${row.warehouse_code}`"
                :aria-checked="row.is_enabled" :class="{ 'is-on': row.is_enabled }"
                :disabled="!!busy || loading" @click="toggleStatus(row)"><span></span></button>
            </div>
          </div>
        </li>
      </ul>
      <template v-if="page && page.total_pages > 1 && !error" #footer>
        <AppPagination class="warehouse-pagination" variant="integrated" aria-label="仓库分页"
          :current-page="page.page" :total-pages="page.total_pages"
          :total-items="page.count" :page-size="page.page_size" :disabled="loading || !!busy" item-label="个仓库"
          @change="load" />
      </template>
    </AppDataRegion>
  </section>
</template>

<style scoped>
.warehouse-toolbar, .warehouse-entry, .warehouse-actions, .warehouse-summary, .warehouse-meta, .warehouse-switch {
  display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-2);
}
.warehouse-toolbar, .warehouse-entry { justify-content: space-between; }
.warehouse-toolbar { margin-block-end: var(--space-3); }
.warehouse-toolbar > button { margin-inline-start: auto; flex: 0 0 auto; white-space: nowrap; }
.warehouse-summary, .warehouse-identity { min-width: 0; flex: 1; overflow-wrap: anywhere; }
.warehouse-summary, .warehouse-meta, .warehouse-switch { color: var(--color-text-secondary); font-size: var(--font-size-caption); }
.warehouse-list { display: grid; gap: var(--space-2); padding: 0; margin: 0; list-style: none; }
.warehouse-pagination { margin-block-start: var(--space-2); }
.warehouse-entry strong { display: block; margin-block-end: var(--space-1); }
.warehouse-actions { justify-content: flex-end; }
.warehouse-switch { flex-wrap: nowrap; }
.warehouse-switch button:disabled { opacity: 0.55; cursor: not-allowed; }
@media (max-width: 640px) {
  .warehouse-toolbar { flex-wrap: nowrap; }
  .warehouse-entry { flex-direction: column; align-items: stretch; }
}
</style>
