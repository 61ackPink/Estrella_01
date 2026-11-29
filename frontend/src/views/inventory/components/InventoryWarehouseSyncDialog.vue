<script setup lang="ts">
// 预览 ERP 仓库差异，收集管理员选中的操作并确认提交。
import { computed, onMounted, onUnmounted, ref } from 'vue'

import { getApiErrorMessage, getApiErrorStatus } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppSelectionIndicator from '@/components/data-display/AppSelectionIndicator.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppFormField from '@/components/forms/AppFormField.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import {
  confirmInventoryWarehouseSync,
  listInventorySites,
  previewInventoryWarehouseSync,
} from '@/modules/inventory/api'
import type {
  InventoryConnection,
  InventorySite,
  InventoryWarehouseSyncAction,
  InventoryWarehouseSyncPreview,
  InventoryWarehouseSyncResult,
  InventoryWarehouseSyncRow,
  InventoryWarehouseSyncStatus,
} from '@/modules/inventory/types'

const props = defineProps<{ connection: InventoryConnection }>()
const emit = defineEmits<{
  close: []
  applied: [result: InventoryWarehouseSyncResult]
}>()

const statusLabels: Record<InventoryWarehouseSyncStatus, string> = {
  new: '新增',
  missing: '缺失',
  site_changed: '站点变化',
  site_unbound: '站点待补齐',
  code_mismatch: '编码待核对',
  inactive: '已停用',
  unchanged: '一致',
}
const actionLabels = {
  register: '登记仓库',
  disable: '停用仓库',
  bind_site: '绑定站点',
  enable: '重新启用',
}
const preview = ref<InventoryWarehouseSyncPreview | null>(null)
const sites = ref<InventorySite[]>([])
const selected = ref(new Map<string, string>())
const loading = ref(false)
const submitting = ref(false)
const error = ref('')
const expiresAt = ref(0)
let expiryTimer: ReturnType<typeof setTimeout> | undefined
let mounted = true

const groups = computed(() => {
  const bySite = new Map<string | null, InventoryWarehouseSyncRow[]>()
  for (const row of preview.value?.warehouses ?? []) {
    const group = bySite.get(row.group_site_code) ?? []
    group.push(row)
    bySite.set(row.group_site_code, group)
  }
  return [...bySite.entries()]
})
const selectedRows = computed(() =>
  (preview.value?.warehouses ?? []).filter((row) => selected.value.has(row.warehouse_code)),
)
const canConfirm = computed(
  () =>
    selectedRows.value.length > 0 &&
    selectedRows.value.every((row) => !needsSite(row) || selected.value.get(row.warehouse_code)),
)

function actionFor(
  row: InventoryWarehouseSyncRow,
): InventoryWarehouseSyncAction['action'] | undefined {
  switch (row.status) {
    case 'new':
      return 'register'
    case 'missing':
      return row.current_is_active ? 'disable' : undefined
    case 'site_changed':
    case 'site_unbound':
      return 'bind_site'
    case 'inactive':
      return 'enable'
    default:
      return undefined
  }
}

function needsSite(row: InventoryWarehouseSyncRow) {
  return row.status === 'new' || row.status === 'site_changed' || row.status === 'site_unbound'
}

function siteOptions(row: InventoryWarehouseSyncRow) {
  return sites.value
    .filter((site) => row.status !== 'site_changed' || site.id !== row.current_site_id)
    .map((site) => ({ value: String(site.id), label: `${site.name}（${site.country_code}）` }))
}

function canSelect(row: InventoryWarehouseSyncRow) {
  return Boolean(actionFor(row)) && (!needsSite(row) || siteOptions(row).length > 0)
}

function actionLabel(row: InventoryWarehouseSyncRow) {
  const action = actionFor(row)
  return action ? actionLabels[action] : ''
}

function toggle(row: InventoryWarehouseSyncRow) {
  if (submitting.value || !canSelect(row)) return
  if (selected.value.has(row.warehouse_code)) selected.value.delete(row.warehouse_code)
  else selected.value.set(row.warehouse_code, '')
}

function setSite(row: InventoryWarehouseSyncRow, value: string) {
  if (!submitting.value && selected.value.has(row.warehouse_code)) {
    selected.value.set(row.warehouse_code, value)
  }
}

function clearPreview() {
  clearTimeout(expiryTimer)
  preview.value = null
  selected.value.clear()
  expiresAt.value = 0
}

function invalidatePreview(reason: string) {
  clearPreview()
  error.value = reason
}

async function loadPreview() {
  if (loading.value || submitting.value) return
  clearPreview()
  sites.value = []
  error.value = ''
  loading.value = true
  try {
    const { data } = await previewInventoryWarehouseSync(props.connection.id)
    if (!mounted) return
    if (data.warehouses.some(needsSite)) {
      for (let page = 1; ; page += 1) {
        const response = await listInventorySites({
          provider_id: data.provider_id,
          is_active: true,
          page_size: 100,
          page,
        })
        if (!mounted) return
        sites.value.push(
          ...response.data.results.filter(
            (site) => site.provider_id === data.provider_id && site.is_active,
          ),
        )
        if (page >= response.data.total_pages) break
      }
    }
    expiresAt.value = Date.parse(data.previewed_at) + 15 * 60_000
    if (Date.now() >= expiresAt.value) {
      invalidatePreview('本次预览已过期，请重新预览。')
      return
    }
    preview.value = data
    expiryTimer = setTimeout(() => {
      if (!submitting.value) invalidatePreview('本次预览已过期，请重新预览。')
    }, expiresAt.value - Date.now())
  } catch (cause) {
    if (mounted) {
      const detail = getApiErrorMessage(cause)
      error.value = getApiErrorStatus(cause) === 409 ? `${detail} 请重新预览。` : detail
    }
  } finally {
    loading.value = false
  }
}

async function confirm() {
  if (!preview.value || !canConfirm.value || submitting.value) return
  if (Date.now() >= expiresAt.value) {
    invalidatePreview('本次预览已过期，请重新预览。')
    return
  }
  const actions: InventoryWarehouseSyncAction[] = []
  for (const row of selectedRows.value) {
    const action = actionFor(row)
    if (!action) continue
    if (action === 'register' || action === 'bind_site') {
      actions.push({
        warehouse_code: row.warehouse_code,
        action,
        site_id: Number(selected.value.get(row.warehouse_code)),
      })
    } else {
      actions.push({ warehouse_code: row.warehouse_code, action })
    }
  }
  error.value = ''
  submitting.value = true
  try {
    const { data } = await confirmInventoryWarehouseSync(props.connection.id, {
      preview_token: preview.value.preview_token,
      actions,
    })
    if (mounted) emit('applied', data)
  } catch (cause) {
    if (!mounted) return
    if (getApiErrorStatus(cause) === 409 || Date.now() >= expiresAt.value) {
      invalidatePreview('预览已过期或仓库配置发生变化。请重新预览，再勾选要执行的操作。')
    } else {
      error.value = getApiErrorMessage(cause)
    }
  } finally {
    submitting.value = false
  }
}

function close(value: boolean) {
  if (!value && !submitting.value) emit('close')
}

onMounted(loadPreview)
onUnmounted(() => {
  mounted = false
  clearTimeout(expiryTimer)
})
</script>

<template>
  <AppModal
    :model-value="true"
    :title="`同步可用仓库 · ${connection.name}`"
    size="wide"
    :close-disabled="submitting"
    @update:model-value="close"
  >
    <div class="sync-content" :aria-busy="loading || submitting">
      <AppDataState v-if="loading" title="正在读取 ERP 仓库清单" variant="loading" embedded />
      <AppDataState
        v-if="error"
        :title="preview ? '同步确认失败' : '仓库预览不可用'"
        :description="error"
        variant="error"
        embedded
      />
      <template v-if="preview">
        <p class="sync-note">预览有效期 15 分钟。勾选要执行的操作后，再确认同步。</p>
        <AppDataState
          v-if="!groups.length"
          title="仓库清单为空"
          description="当前连接没有返回可同步的仓库差异。"
          embedded
        />
        <section v-for="([siteCode, rows], index) in groups" :key="index" class="sync-group">
          <h3>{{ siteCode ? `ERP 站点 ${siteCode}` : '未提供 ERP 站点' }}</h3>
          <article v-for="(row, rowIndex) in rows" :key="row.warehouse_code" class="sync-row">
            <div class="sync-row-heading">
              <strong>{{ row.warehouse_code }} {{ row.warehouse_name }}</strong>
              <AppStatusBadge :variant="row.status === 'unchanged' ? 'success' : 'neutral'">
                {{ statusLabels[row.status] }}
              </AppStatusBadge>
              <button
                v-if="canSelect(row)"
                type="button"
                class="sync-choice"
                :aria-label="`${actionLabel(row)} ${row.warehouse_code}`"
                :aria-pressed="selected.has(row.warehouse_code)"
                :disabled="submitting"
                @click="toggle(row)"
              >
                {{ actionLabel(row) }}
                <AppSelectionIndicator :selected="selected.has(row.warehouse_code)" />
              </button>
            </div>
            <p v-if="needsSite(row)" class="sync-note">
              原平台站点 {{ row.current_site_name ?? '未绑定' }} · 原 ERP 站点
              {{ row.current_external_site_code || '未填写' }} · ERP 本次返回
              {{ row.erp_site_code || '未提供' }}
            </p>
            <p v-if="needsSite(row) && !siteOptions(row).length" class="sync-note">
              请先在国家站点设置中配置可选的同服务商启用站点。
            </p>
            <p v-if="row.status === 'code_mismatch'" class="sync-note">
              本地编码 {{ row.current_warehouse_code }} · ERP 编码
              {{ row.warehouse_code }}。请人工核对。
            </p>
            <p v-if="row.status === 'missing' && !row.current_is_active" class="sync-note">
              此仓库已停用。
            </p>
            <p v-else-if="row.status === 'missing'" class="sync-note">
              确认停用后，该仓库将不再出现在库存列表的选仓范围内。
            </p>
            <AppFormField
              v-if="needsSite(row) && selected.has(row.warehouse_code)"
              :control-id="`sync-site-${index}-${rowIndex}`"
              label="绑定平台站点"
              required
            >
              <AppSelect
                :model-value="selected.get(row.warehouse_code) ?? ''"
                :control-id="`sync-site-${index}-${rowIndex}`"
                :options="siteOptions(row)"
                :disabled="submitting"
                placeholder="选择同服务商的启用站点"
                @update:model-value="setSite(row, $event)"
              />
            </AppFormField>
          </article>
        </section>
      </template>
    </div>
    <template #footer>
      <AppButton variant="secondary" :disabled="submitting" @click="emit('close')">关闭</AppButton>
      <AppButton variant="secondary" :disabled="loading || submitting" @click="loadPreview">
        重新预览
      </AppButton>
      <AppButton :disabled="!preview || !canConfirm" :loading="submitting" @click="confirm">
        确认同步{{ selectedRows.length ? `（${selectedRows.length}）` : '' }}
      </AppButton>
    </template>
  </AppModal>
</template>

<style scoped>
.sync-content,
.sync-group,
.sync-row {
  display: grid;
  gap: var(--space-3);
}

.sync-group h3,
.sync-note {
  margin: 0;
}

.sync-group h3 {
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.sync-row {
  padding: var(--space-3);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
}

.sync-row-heading {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2);
  overflow-wrap: anywhere;
}

.sync-choice {
  position: relative;
  min-height: var(--control-height-default);
  padding-inline: var(--space-2) calc(var(--space-6) + var(--space-3));
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  color: var(--color-primary);
  font: inherit;
  cursor: pointer;
}

.sync-choice[aria-pressed='true'] {
  border-color: var(--color-primary);
}

.sync-choice:disabled {
  cursor: not-allowed;
}

.sync-note {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}
</style>
