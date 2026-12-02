<script setup lang="ts">
// 这个详情面板负责：查看连接资料，设置库存默认仓并管理单仓状态。

import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'

import { getApiErrorMessage } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppDetailFields from '@/components/data-display/AppDetailFields.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppFormField from '@/components/forms/AppFormField.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { useMessage } from '@/composables/useMessage'
import {
  getAvailableWarehouses,
  getConnectionInventoryDefaults,
  getOverseasWarehouseConnectionDetail,
  saveConnectionWebAccount,
  syncConnectionWarehouses,
  testConnectionWebAccount,
  updateConnectionInventoryDefaults,
  updateWarehouseStatus,
} from '@/modules/overseas-warehouse/api'
import type {
  AvailableWarehouse,
  ConnectionInventoryDefaults,
  ConnectionWarehouseCatalog,
  OverseasWarehouseConnection,
} from '@/modules/overseas-warehouse/types'

const props = defineProps<{
  modelValue: boolean
  connectionId: number
  canManage: boolean
}>()
const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'web-account-saved': [connectionId: number, configured: boolean]
}>()
const basicTab = { value: 'basic', label: '基本信息' }
const warehousesTab = { value: 'warehouses', label: '仓库' }
const webTab = { value: 'web', label: '网页采集' }
const tabs = [basicTab, warehousesTab, webTab]
const activeTab = ref(basicTab.value)
const detail = shallowRef<OverseasWarehouseConnection | null>(null)
const isDetailLoading = ref(false)
const detailError = ref('')
const warehouseCatalog = shallowRef<ConnectionWarehouseCatalog | null>(null)
const isWarehousesLoading = ref(false)
const isSyncingWarehouses = ref(false)
const warehousesError = ref('')
const savingWarehouseCodes = ref(new Set<string>())
const savedDefaults = shallowRef<ConnectionInventoryDefaults | null>(null)
const loadingDefaults = ref(false)
const savingDefaultCode = ref<string | null>(null)
const defaultsError = ref('')
const webUsername = ref('')
const webPassword = ref('')
const webAction = ref<'save' | 'test' | null>(null)
const webTestedAt = ref('')
const canSyncWarehouses = computed(() =>
  props.modelValue &&
  props.canManage &&
  activeTab.value === warehousesTab.value &&
  !isWarehousesLoading.value &&
  !isSyncingWarehouses.value &&
  !savingWarehouseCodes.value.size &&
  savingDefaultCode.value === null,
)
const message = useMessage()
let revision = 0

/** 保存当前网页账号，成功后清空输入并通知连接列表更新配置状态。 */
async function saveWebAccount() {
  const username = webUsername.value.trim()
  const password = webPassword.value
  if (!props.canManage || !props.modelValue || !detail.value || webAction.value || !username || !password) return

  const requestRevision = revision
  const connectionId = props.connectionId
  webAction.value = 'save'
  try {
    const { data, message: resultMessage } = await saveConnectionWebAccount(connectionId, { username, password })
    if (!isCurrentRequest(requestRevision, connectionId) || !detail.value) return
    detail.value = { ...detail.value, web_account_configured: data.web_account_configured }
    webUsername.value = ''
    webPassword.value = ''
    // 换过凭据后，上一次登录测试不能代表新账号。
    webTestedAt.value = ''
    emit('web-account-saved', connectionId, data.web_account_configured)
    message.success(resultMessage)
  } catch (error) {
    if (isCurrentRequest(requestRevision, connectionId)) message.error(getApiErrorMessage(error))
  } finally {
    if (isCurrentRequest(requestRevision, connectionId)) webAction.value = null
  }
}

/** 用已保存的账号测试网页登录，只显示这次实际返回的结果。 */
async function testWebAccount() {
  if (!props.canManage || !props.modelValue || !detail.value?.web_account_configured || webAction.value) return

  const requestRevision = revision
  const connectionId = props.connectionId
  webAction.value = 'test'
  webTestedAt.value = ''
  try {
    const { data, message: resultMessage } = await testConnectionWebAccount(connectionId)
    if (!isCurrentRequest(requestRevision, connectionId)) return
    webTestedAt.value = data.tested_at
    message.success(resultMessage)
  } catch (error) {
    if (isCurrentRequest(requestRevision, connectionId)) message.error(getApiErrorMessage(error))
  } finally {
    if (isCurrentRequest(requestRevision, connectionId)) webAction.value = null
  }
}

const dateTimeFormatter = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai',
  dateStyle: 'short',
  timeStyle: 'medium',
})

/** 按上海时区显示连接时间，时间无效时显示短横线。 */
function formatConnectionTime(value: string) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : dateTimeFormatter.format(date)
}

/** 只接收当前打开的连接的响应，关窗或切换后忽略旧请求。 */
function isCurrentRequest(requestRevision: number, connectionId: number) {
  return requestRevision === revision && props.modelValue && props.connectionId === connectionId
}

/** 读取这条连接的基本信息，失败时留在面板里提示并允许重试。 */
async function loadDetail() {
  if (!props.modelValue || isDetailLoading.value) return
  const requestRevision = revision
  const connectionId = props.connectionId
  isDetailLoading.value = true
  detailError.value = ''
  try {
    const response = await getOverseasWarehouseConnectionDetail(connectionId)
    if (isCurrentRequest(requestRevision, connectionId)) detail.value = response.data
  } catch (error) {
    if (isCurrentRequest(requestRevision, connectionId))
      detailError.value = getApiErrorMessage(error)
  } finally {
    if (isCurrentRequest(requestRevision, connectionId)) isDetailLoading.value = false
  }
}

/** 从本地读取账号仓库和最近同步时间，旧清单在重新读取时仍可显示。 */
async function loadWarehouses() {
  if (!props.modelValue || !props.canManage || isWarehousesLoading.value) return
  const requestRevision = revision
  const connectionId = props.connectionId
  isWarehousesLoading.value = true
  warehousesError.value = ''
  try {
    const response = await getAvailableWarehouses(connectionId)
    if (props.canManage && isCurrentRequest(requestRevision, connectionId)) {
      warehouseCatalog.value = response.data
    }
  } catch (error) {
    if (isCurrentRequest(requestRevision, connectionId))
      warehousesError.value = getApiErrorMessage(error)
  } finally {
    if (isCurrentRequest(requestRevision, connectionId)) isWarehousesLoading.value = false
  }
}

/** 点击后同步当前账号，成功再回读本地清单，失败时保留上次结果。 */
async function syncWarehouses() {
  if (!canSyncWarehouses.value) return
  const requestRevision = revision
  const connectionId = props.connectionId
  isSyncingWarehouses.value = true
  try {
    const { message: resultMessage } = await syncConnectionWarehouses(connectionId)
    if (!isCurrentRequest(requestRevision, connectionId)) return

    // 同步只返回时间和数量，清单和启停状态要重新读取。
    await loadWarehouses()
    if (isCurrentRequest(requestRevision, connectionId))
      message.success(resultMessage || '仓库同步成功')
  } catch (error) {
    if (isCurrentRequest(requestRevision, connectionId)) message.error(getApiErrorMessage(error))
  } finally {
    if (isCurrentRequest(requestRevision, connectionId)) isSyncingWarehouses.value = false
  }
}

/** 读取本地保存的默认值，只读账号也能执行这一步。 */
async function loadDefaults() {
  if (!props.modelValue || loadingDefaults.value) return
  const requestRevision = revision
  const connectionId = props.connectionId
  loadingDefaults.value = true
  defaultsError.value = ''
  try {
    const { data } = await getConnectionInventoryDefaults(connectionId)
    if (isCurrentRequest(requestRevision, connectionId)) savedDefaults.value = data
  } catch (error) {
    if (isCurrentRequest(requestRevision, connectionId))
      defaultsError.value = getApiErrorMessage(error)
  } finally {
    if (isCurrentRequest(requestRevision, connectionId)) loadingDefaults.value = false
  }
}

/** 判断这行是不是后端已保存的默认仓，禁用后也能找到并取消。 */
function isDefaultWarehouse(warehouse: AvailableWarehouse) {
  return savedDefaults.value?.default_warehouse_code === warehouse.warehouse_code
}

/** 设置或取消当前行的默认仓，等后端确认后再更新标记。 */
async function saveWarehouseDefault(warehouse: AvailableWarehouse) {
  if (
    !props.modelValue ||
    !props.canManage ||
    activeTab.value !== warehousesTab.value ||
    isSyncingWarehouses.value ||
    isWarehousesLoading.value ||
    !savedDefaults.value ||
    savingDefaultCode.value !== null
  )
    return
  const clearing = isDefaultWarehouse(warehouse)
  // 设为默认需要有效地区和启用状态。取消默认只清除已保存的两项值。
  if (!clearing && (!warehouse.is_active || !warehouse.site_code)) return

  const requestRevision = revision
  const connectionId = props.connectionId
  // 每个连接只有一个默认仓，保存时暂时停用其他默认按钮，启停开关仍独立工作。
  savingDefaultCode.value = warehouse.warehouse_code
  try {
    const { data } = await updateConnectionInventoryDefaults(connectionId, {
      default_site_code: clearing ? null : warehouse.site_code,
      default_warehouse_code: clearing ? null : warehouse.warehouse_code,
    })
    if (!isCurrentRequest(requestRevision, connectionId)) return
    savedDefaults.value = data
    message.success(clearing ? '已取消默认仓库' : '已设为默认仓库')
  } catch (error) {
    if (isCurrentRequest(requestRevision, connectionId)) message.error(getApiErrorMessage(error))
  } finally {
    if (isCurrentRequest(requestRevision, connectionId)) savingDefaultCode.value = null
  }
}

/** 保存一座仓库的开关，拿到后端结果后再更新这一行。 */
async function saveWarehouseStatus(warehouse: AvailableWarehouse) {
  const warehouseCode = warehouse.warehouse_code
  if (
    !props.modelValue ||
    !props.canManage ||
    activeTab.value !== warehousesTab.value ||
    isSyncingWarehouses.value ||
    isWarehousesLoading.value ||
    savingWarehouseCodes.value.has(warehouseCode)
  )
    return

  const requestRevision = revision
  const connectionId = props.connectionId
  // 按文本编码锁住当前仓，其他仓可以独立保存。
  savingWarehouseCodes.value.add(warehouseCode)
  try {
    const { data } = await updateWarehouseStatus(connectionId, {
      warehouse_code: warehouseCode,
      is_active: !warehouse.is_active,
    })
    if (!props.canManage || !isCurrentRequest(requestRevision, connectionId)) return

    // 用最新清单替换这一行，避免覆盖其他仓库先返回的结果。
    if (warehouseCatalog.value) {
      warehouseCatalog.value = {
        ...warehouseCatalog.value,
        warehouses: warehouseCatalog.value.warehouses.map((item) =>
          item.warehouse_code === warehouseCode ? { ...item, is_active: data.is_active } : item,
        ),
      }
    }
  } catch (error) {
    if (props.canManage && isCurrentRequest(requestRevision, connectionId)) {
      message.error(getApiErrorMessage(error))
    }
  } finally {
    if (isCurrentRequest(requestRevision, connectionId))
      savingWarehouseCodes.value.delete(warehouseCode)
  }
}

/** 打开或切换连接时，从基本信息重新开始，清掉上个账号的结果。 */
function resetDetail() {
  revision += 1
  webUsername.value = ''
  webPassword.value = ''
  webAction.value = null
  webTestedAt.value = ''
  // 关闭时先作废请求，保留当前画面直到面板退场结束。
  if (!props.modelValue) return
  activeTab.value = basicTab.value
  detail.value = null
  detailError.value = ''
  isDetailLoading.value = false
  warehouseCatalog.value = null
  warehousesError.value = ''
  isWarehousesLoading.value = false
  isSyncingWarehouses.value = false
  savingWarehouseCodes.value.clear()
  savedDefaults.value = null
  loadingDefaults.value = false
  savingDefaultCode.value = null
  defaultsError.value = ''
  void loadDetail()
}

watch([() => props.modelValue, () => props.connectionId, () => props.canManage], resetDetail, {
  immediate: true,
})

/** 首次打开仓库 Tab 时读取默认设置，只有管理员另外读取本地仓库清单。 */
function loadWarehousesOnFirstVisit() {
  if (activeTab.value !== warehousesTab.value) return
  if (!savedDefaults.value && !defaultsError.value) void loadDefaults()
  if (warehouseCatalog.value === null && !warehousesError.value && !isSyncingWarehouses.value)
    void loadWarehouses()
}

watch(activeTab, (tab) => {
  if (tab !== webTab.value) {
    webUsername.value = ''
    webPassword.value = ''
  }
  loadWarehousesOnFirstVisit()
})

onBeforeUnmount(() => {
  // 页面卸载后，旧请求也不能再更新清单。
  revision += 1
})
</script>

<template>
  <AppModal
    :model-value="modelValue"
    title="连接详情"
    size="medium"
    stable-body
    :close-disabled="savingDefaultCode !== null || isSyncingWarehouses || webAction === 'save'"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <!-- 连接变化时一起替换 Tab 内容，避免过渡期间露出旧账号。 -->
    <div :key="connectionId" class="connection-detail">
      <AppTabs v-model="activeTab" :options="tabs" variant="underline" aria-label="连接详情切换" />
      <Transition name="app-fade-slide" mode="out-in">
        <section
          v-if="activeTab === basicTab.value"
          key="basic"
          class="detail-tab-panel"
          role="tabpanel"
          aria-label="基本信息"
        >
          <Transition name="app-fade-slide" mode="out-in">
            <AppDataState
              v-if="isDetailLoading"
              title="正在读取连接详情"
              variant="loading"
              icon="bi bi-arrow-repeat"
              compact
              embedded
            />
            <AppDataState
              v-else-if="detailError"
              title="连接详情读取失败"
              variant="error"
              :description="detailError"
              action-text="重试"
              compact
              embedded
              @action="loadDetail"
            />
            <AppDetailFields v-else-if="detail">
              <div class="is-full">
                <dt>连接名称</dt>
                <dd>{{ detail.name }}</dd>
              </div>
              <div>
                <dt>服务商</dt>
                <dd>{{ detail.provider_code === 'yc' ? '元仓' : detail.provider_code }}</dd>
              </div>
              <div>
                <dt>启用状态</dt>
                <dd>
                  <AppStatusBadge :variant="detail.is_active ? 'success' : 'neutral'">
                    {{ detail.is_active ? '已启用' : '已停用' }}
                  </AppStatusBadge>
                </dd>
              </div>
              <div class="is-full">
                <dt>开放平台 API</dt>
                <dd>
                  <AppStatusBadge :variant="detail.credentials_configured ? 'info' : 'warning'">
                    {{ detail.credentials_configured ? '已配置' : '未配置' }}
                  </AppStatusBadge>
                </dd>
              </div>
              <div>
                <dt>创建时间</dt>
                <dd>{{ formatConnectionTime(detail.created_at) }}</dd>
              </div>
              <div>
                <dt>更新时间</dt>
                <dd>{{ formatConnectionTime(detail.updated_at) }}</dd>
              </div>
            </AppDetailFields>
          </Transition>
        </section>
        <section
          v-else-if="activeTab === warehousesTab.value"
          key="warehouses"
          class="detail-tab-panel account-warehouses"
          role="tabpanel"
          aria-label="仓库"
        >
          <AppDataState
            v-if="loadingDefaults"
            title="正在读取默认仓库"
            variant="loading"
            icon="bi bi-arrow-repeat"
            compact
            embedded
          />
          <AppDataState
            v-else-if="defaultsError"
            title="默认仓库读取失败"
            variant="error"
            :description="defaultsError"
            action-text="重试"
            compact
            embedded
            @action="loadDefaults"
          />
          <AppDetailFields v-else-if="savedDefaults && !canManage">
            <div class="is-full">
              <dt>库存默认仓库</dt>
              <dd>{{ savedDefaults.default_warehouse_code ?? '未设置' }}</dd>
            </div>
          </AppDetailFields>
          <div v-if="canManage" class="warehouse-toolbar">
            <div v-if="warehouseCatalog?.synced_at" class="warehouse-sync-info">
              <AppStatusBadge variant="neutral">
                共 {{ warehouseCatalog.warehouses.length }} 个仓库
              </AppStatusBadge>
              <span>
                最近同步
                <time :datetime="warehouseCatalog.synced_at">
                  {{ formatConnectionTime(warehouseCatalog.synced_at) }}
                </time>
              </span>
            </div>
            <AppButton
              class="warehouse-sync-action"
              variant="secondary"
              :loading="isSyncingWarehouses"
              :disabled="!canSyncWarehouses"
              loading-text="正在同步"
              @click="syncWarehouses"
            >
              <template #icon><i class="bi bi-arrow-repeat" aria-hidden="true"></i></template>
              同步仓库
            </AppButton>
          </div>
          <!-- 同步或保存期间先收起重试，避免清单回读和写操作交叉。 -->
          <AppDataState
            v-if="canManage && warehousesError"
            title="元仓仓库读取失败"
            variant="error"
            :description="warehousesError"
            :action-text="canSyncWarehouses ? '重试' : ''"
            compact
            embedded
            @action="loadWarehouses"
          />
          <Transition v-if="canManage" name="app-fade-slide" mode="out-in">
            <AppDataState
              v-if="isWarehousesLoading && !warehouseCatalog"
              title="正在读取元仓仓库"
              variant="loading"
              icon="bi bi-arrow-repeat"
              compact
              embedded
            />
            <AppDataState
              v-else-if="warehouseCatalog && !warehouseCatalog.warehouses.length"
              :title="warehouseCatalog.synced_at === null ? '尚未同步仓库' : '该账号暂无可用仓库'"
              compact
              embedded
            />
            <ul v-else-if="warehouseCatalog" class="account-warehouse-list">
              <li
                v-for="warehouse in warehouseCatalog.warehouses"
                :key="warehouse.warehouse_code"
                class="app-switch-row warehouse-row"
              >
                <div class="warehouse-identity">
                  <strong>{{ warehouse.name || '未命名仓库' }}</strong>
                  <div class="warehouse-row-meta">
                    <span>编码 {{ warehouse.warehouse_code }}</span>
                    <AppStatusBadge v-if="warehouse.site_code" variant="neutral" compact>
                      {{ warehouse.site_code }}
                    </AppStatusBadge>
                    <AppStatusBadge v-if="isDefaultWarehouse(warehouse)" variant="info" compact>
                      默认
                    </AppStatusBadge>
                  </div>
                </div>
                <AppButton
                  v-if="savedDefaults && (warehouse.is_active || isDefaultWarehouse(warehouse))"
                  class="warehouse-default-action"
                  variant="secondary"
                  :disabled="
                    savingDefaultCode !== null ||
                    isSyncingWarehouses ||
                    isWarehousesLoading ||
                    (!warehouse.site_code && !isDefaultWarehouse(warehouse))
                  "
                  :loading="savingDefaultCode === warehouse.warehouse_code"
                  loading-text="保存中"
                  :title="
                    !warehouse.site_code && !isDefaultWarehouse(warehouse)
                      ? '仓库缺少地区编码'
                      : undefined
                  "
                  @click="saveWarehouseDefault(warehouse)"
                >
                  {{ isDefaultWarehouse(warehouse) ? '取消默认' : '设为默认' }}
                </AppButton>
                <div class="warehouse-switch">
                  <span>{{ warehouse.is_active ? '已启用' : '已禁用' }}</span>
                  <button
                    type="button"
                    role="switch"
                    :aria-label="`启用仓库 ${warehouse.warehouse_code}`"
                    :aria-checked="warehouse.is_active"
                    :aria-busy="savingWarehouseCodes.has(warehouse.warehouse_code) || undefined"
                    :disabled="
                      savingWarehouseCodes.has(warehouse.warehouse_code) ||
                      isSyncingWarehouses ||
                      isWarehousesLoading
                    "
                    :class="{ 'is-on': warehouse.is_active }"
                    @click="saveWarehouseStatus(warehouse)"
                  >
                    <span></span>
                  </button>
                </div>
              </li>
            </ul>
          </Transition>
        </section>
        <section v-else key="web" role="tabpanel" aria-label="网页采集" class="web-account-panel">
          <AppDataState v-if="isDetailLoading" title="正在读取连接详情" variant="loading" compact embedded />
          <AppDataState v-else-if="detailError" title="连接详情读取失败" :description="detailError"
            variant="error" action-text="重试" compact embedded @action="loadDetail" />
          <template v-else-if="detail">
            <div class="web-account-status">
              <span>网页采集</span>
              <AppStatusBadge :variant="detail.web_account_configured ? 'info' : 'warning'">
                {{ detail.web_account_configured ? '已配置' : '未配置' }}
              </AppStatusBadge>
              <span v-if="webTestedAt" role="status">
                测试成功 · <time :datetime="webTestedAt">{{ formatConnectionTime(webTestedAt) }}</time>
              </span>
            </div>
            <form v-if="canManage" class="web-account-form" autocomplete="off" @submit.prevent="saveWebAccount">
              <AppFormField label="网页用户名" control-id="warehouse-web-username" required>
                <input id="warehouse-web-username" v-model="webUsername" class="app-control" type="text"
                  autocomplete="off" maxlength="255" required :disabled="webAction !== null" />
              </AppFormField>
              <AppFormField label="网页密码" control-id="warehouse-web-password" required>
                <input id="warehouse-web-password" v-model="webPassword" class="app-control" type="password"
                  autocomplete="new-password" maxlength="1024" required :disabled="webAction !== null" />
              </AppFormField>
              <div class="web-account-actions">
                <AppButton v-if="detail.web_account_configured" variant="secondary" :loading="webAction === 'test'"
                  loading-text="正在测试" :disabled="webAction !== null" @click="testWebAccount">
                  测试网页登录
                </AppButton>
                <AppButton type="submit" :loading="webAction === 'save'" loading-text="正在保存"
                  :disabled="webAction !== null || !webUsername.trim() || !webPassword">
                  {{ detail.web_account_configured ? '替换网页账号' : '保存网页账号' }}
                </AppButton>
              </div>
            </form>
          </template>
        </section>
      </Transition>
    </div>
  </AppModal>
</template>

<style scoped>
.web-account-panel,
.web-account-form {
  display: grid;
  align-content: start;
  gap: var(--space-3);
}

.web-account-status,
.web-account-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.web-account-actions {
  justify-content: flex-end;
}

.connection-detail {
  display: flex;
  flex: 1 0 auto;
  flex-direction: column;
  gap: var(--space-4);
}

.detail-tab-panel {
  display: flex;
  flex: 1;
  flex-direction: column;
}

.warehouse-toolbar,
.warehouse-sync-info {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.warehouse-toolbar {
  margin-block-end: var(--space-3);
}

.warehouse-sync-info {
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
}

.warehouse-sync-action {
  margin-inline-start: auto;
}

.warehouse-row-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-1) var(--space-2);
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
  overflow-wrap: anywhere;
}

.account-warehouse-list {
  margin: 0;
  padding: 0;
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  list-style: none;
}

.warehouse-identity {
  display: grid;
  min-width: 0;
  flex: 1;
  gap: var(--space-1);
  overflow-wrap: anywhere;
}

.warehouse-row {
  padding: var(--space-3);
  border-radius: 0;
  background: transparent;
}

.account-warehouse-list li + li {
  border-top: 1px solid var(--color-divider);
}

.warehouse-identity strong {
  font-size: var(--font-size-body);
}

.warehouse-switch {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: var(--space-2);
  color: var(--color-text-secondary);
  font-size: var(--font-size-caption);
}

.warehouse-switch button:disabled {
  opacity: 0.65;
  cursor: wait;
}

.warehouse-default-action {
  flex: 0 0 auto;
  white-space: nowrap;
}

@media (max-width: 640px) {
  .warehouse-row:has(.warehouse-default-action) {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    grid-template-areas: 'identity switch' 'default switch';
    gap: var(--space-2) var(--space-3);
  }

  .warehouse-row .warehouse-identity {
    grid-area: identity;
  }
  .warehouse-default-action {
    grid-area: default;
    justify-self: start;
  }
  .warehouse-row .warehouse-switch {
    grid-area: switch;
  }
}
</style>
