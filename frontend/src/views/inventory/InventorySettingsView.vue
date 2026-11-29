<script setup lang="ts">
// 这个页面负责：管理库存服务商、站点、ERP 连接、仓库来源和仓库刷新计划。

import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'

import { getApiErrorMessage, getApiFieldErrors } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppStatGroup from '@/components/data-display/AppStatGroup.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppFormField from '@/components/forms/AppFormField.vue'
import AppSearchInput from '@/components/forms/AppSearchInput.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppResponsiveFilterBar from '@/components/layout/AppResponsiveFilterBar.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { useMessage } from '@/composables/useMessage'
import {
  createInventoryConnection,
  createInventoryProvider,
  createInventorySite,
  createInventoryStockSource,
  getInventoryRefreshSchedule,
  listInventoryConnections,
  listInventoryProviders,
  listInventorySites,
  listInventoryStockSourceSettings,
  testInventoryConnection,
  updateInventoryConnection,
  updateInventoryProvider,
  updateInventoryRefreshSchedule,
  updateInventorySite,
  updateInventoryStockSource,
} from '@/modules/inventory/api'
import { formatInventoryDateTime as formatDateTime } from '@/modules/inventory/format'
import type {
  InventoryConnection,
  InventoryProvider,
  InventoryRefreshSchedule,
  InventorySite,
  InventoryStockSourceSetting,
  InventoryWarehouseSyncResult,
} from '@/modules/inventory/types'
import { usePermissionStore } from '@/stores/permission'
import InventoryWarehouseSyncDialog from './components/InventoryWarehouseSyncDialog.vue'

type SettingsTab = 'provider' | 'site' | 'connection' | 'source'
type SettingsRecord =
  InventoryProvider | InventorySite | InventoryConnection | InventoryStockSourceSetting

const message = useMessage()
const permissionStore = usePermissionStore()
const route = useRoute()

// ============ 列表、筛选和弹窗状态 ============
const activeTab = ref<SettingsTab>(route.query.tab === 'source' ? 'source' : 'provider')
const keyword = ref('')
const statusFilter = ref('')
const page = ref(1)
const pageSize = ref(20)
const totalCount = ref(0)
const totalPages = ref(1)
const records = ref<SettingsRecord[]>([])
const allProviders = ref<InventoryProvider[]>([])
const allSites = ref<InventorySite[]>([])
const allConnections = ref<InventoryConnection[]>([])
const isLoading = ref(false)
const isUpdating = ref(false)
const errorMessage = ref('')
const contentVersion = ref(0)
const testingConnectionId = ref<number | null>(null)
const warehouseSyncConnection = ref<InventoryConnection | null>(null)

const isFormOpen = ref(false)
const formMode = ref<'create' | 'edit'>('create')
const editingRecord = ref<SettingsRecord | null>(null)
const isSubmitting = ref(false)
const formErrors = reactive<Record<string, string>>({})
const form = reactive({
  provider_id: '',
  connection_id: '',
  code: '',
  name: '',
  country_code: '',
  adapter: 'yuancang',
  credential_profile: 'default',
  warehouse_code: '',
  site_id: '',
  external_site_code: '',
  is_active: 'true',
})

const isScheduleOpen = ref(false)
const scheduleSource = ref<InventoryStockSourceSetting | null>(null)
const schedule = ref<InventoryRefreshSchedule | null>(null)
const scheduleEnabled = ref('false')
const scheduleInterval = ref('60')
const isLoadingSchedule = ref(false)
const isSavingSchedule = ref(false)

// ============ 权限和表单候选项 ============
const canManageProviders = computed(() =>
  permissionStore.hasPermission('inventory.manage_providers'),
)
const canManageConnections = computed(() =>
  permissionStore.hasPermission('inventory.manage_connections'),
)
const canTestConnections = computed(() =>
  permissionStore.hasPermission('inventory.test_connections'),
)
const canCreateCurrent = computed(() =>
  activeTab.value === 'provider' || activeTab.value === 'site'
    ? canManageProviders.value
    : canManageConnections.value,
)

const tabOptions = [
  { label: '服务商', value: 'provider' },
  { label: '国家站点', value: 'site' },
  { label: 'ERP 连接', value: 'connection' },
  { label: '仓库来源', value: 'source' },
]
const statusOptions = [
  { label: '全部状态', value: '' },
  { label: '已启用', value: 'true' },
  { label: '已停用', value: 'false' },
]
const pageSizeOptions = [20, 50, 100].map((value) => ({
  label: `每页 ${value} 条`,
  value: String(value),
}))
const booleanOptions = [
  { label: '启用', value: 'true' },
  { label: '停用', value: 'false' },
]
const providerOptions = computed(() =>
  allProviders.value.map((item) => ({
    label: `${item.name}（${item.code}）`,
    value: String(item.id),
    unavailable: !item.is_active,
  })),
)
const connectionOptions = computed(() =>
  allConnections.value.map((item) => ({
    label: `${item.name}（${item.code}）`,
    value: String(item.id),
    unavailable: !item.is_active,
  })),
)
const siteOptions = computed(() => {
  const providerId =
    form.provider_id ||
    allConnections.value.find((item) => item.id === Number(form.connection_id))?.provider_id
  return [
    { label: '暂不绑定平台站点', value: '' },
    ...allSites.value
      .filter((item) => !providerId || item.provider_id === Number(providerId))
      .map((item) => ({
        label: `${item.name}（${item.country_code}）`,
        value: String(item.id),
        unavailable: !item.is_active,
      })),
  ]
})

const currentName = computed(
  () =>
    ({ provider: '服务商', site: '国家站点', connection: 'ERP 连接', source: '仓库来源' })[
      activeTab.value
    ],
)
const statItems = computed(() => {
  const activeCount = records.value.filter((item) => 'is_active' in item && item.is_active).length
  const inactiveCount = records.value.filter(
    (item) => 'is_active' in item && !item.is_active,
  ).length
  if (activeTab.value === 'source')
    return [
      { label: '仓库来源', value: totalCount.value, icon: 'bi bi-building' },
      {
        label: '本页已绑定',
        value: records.value.filter((item) => 'connection_id' in item && item.site_id !== null)
          .length,
        icon: 'bi bi-link-45deg',
        variant: 'success' as const,
      },
      {
        label: '本页未绑定',
        value: records.value.filter((item) => 'connection_id' in item && item.site_id === null)
          .length,
        icon: 'bi bi-link',
        variant: 'warning' as const,
      },
    ]
  return [
    {
      label: `${currentName.value}总数`,
      value: totalCount.value,
      icon: activeTab.value === 'connection' ? 'bi bi-plug' : 'bi bi-building',
    },
    {
      label: '本页启用',
      value: activeCount,
      icon: 'bi bi-check-circle',
      variant: 'success' as const,
    },
    {
      label: '本页停用',
      value: inactiveCount,
      icon: 'bi bi-pause-circle',
      variant: 'neutral' as const,
    },
  ]
})

function getProviderName(id: number) {
  const item = allProviders.value.find((provider) => provider.id === id)
  return item?.name || `服务商 #${id}`
}

function getConnectionName(id: number) {
  const item = allConnections.value.find((connection) => connection.id === id)
  return item?.name || `连接 #${id}`
}

function getSiteName(id: number | null) {
  if (!id) return '未绑定平台站点'
  const item = allSites.value.find((site) => site.id === id)
  return item?.name || `站点 #${id}`
}

// ============ 配置列表和关联选项 ============
async function loadOptions() {
  const [providers, sites, connections] = await Promise.all([
    listInventoryProviders({ page_size: 100 }),
    listInventorySites({ page_size: 100 }),
    listInventoryConnections({ page_size: 100 }),
  ])
  allProviders.value = providers.data.results
  allSites.value = sites.data.results
  allConnections.value = connections.data.results
}

async function loadRecords(background = false) {
  if (background) isUpdating.value = true
  else isLoading.value = true
  errorMessage.value = ''
  const params = {
    keyword: keyword.value.trim() || undefined,
    is_active:
      activeTab.value === 'source' || statusFilter.value === '' ? undefined : statusFilter.value,
    page: page.value,
    page_size: pageSize.value,
  }
  try {
    const response =
      activeTab.value === 'provider'
        ? await listInventoryProviders(params)
        : activeTab.value === 'site'
          ? await listInventorySites(params)
          : activeTab.value === 'connection'
            ? await listInventoryConnections(params)
            : await listInventoryStockSourceSettings(params)
    records.value = response.data.results
    totalCount.value = response.data.count
    totalPages.value = response.data.total_pages
    contentVersion.value += 1
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    isLoading.value = false
    isUpdating.value = false
  }
}

function changeTab(value: string) {
  activeTab.value = value as SettingsTab
  keyword.value = ''
  statusFilter.value = ''
  page.value = 1
  records.value = []
  void loadRecords()
}

function submitSearch() {
  page.value = 1
  void loadRecords(true)
}

function changePage(nextPage: number) {
  page.value = nextPage
  void loadRecords(true)
}

function changePageSize(value: string) {
  pageSize.value = Number(value)
  page.value = 1
  void loadRecords(true)
}

function resetFilters() {
  statusFilter.value = ''
  page.value = 1
  void loadRecords(true)
}

// ============ 新建和编辑配置 ============
function clearFormErrors() {
  Object.keys(formErrors).forEach((key) => delete formErrors[key])
}

function openForm(record: SettingsRecord | null = null) {
  formMode.value = record ? 'edit' : 'create'
  editingRecord.value = record
  clearFormErrors()
  Object.assign(form, {
    provider_id:
      'provider_id' in (record || {})
        ? String((record as InventorySite | InventoryConnection).provider_id)
        : '',
    connection_id:
      'connection_id' in (record || {})
        ? String((record as InventoryStockSourceSetting).connection_id)
        : '',
    code: record && 'code' in record ? record.code : '',
    name: record && 'name' in record ? record.name : '',
    country_code: record && 'country_code' in record ? record.country_code : '',
    adapter: record && 'adapter' in record ? record.adapter : 'yuancang',
    credential_profile:
      record && 'credential_profile' in record ? record.credential_profile : 'default',
    warehouse_code: record && 'warehouse_code' in record ? record.warehouse_code : '',
    site_id: record && 'site_id' in record && record.site_id ? String(record.site_id) : '',
    external_site_code: record && 'external_site_code' in record ? record.external_site_code : '',
    is_active: record && 'is_active' in record ? String(record.is_active) : 'true',
  })
  isFormOpen.value = true
}

function validateForm() {
  clearFormErrors()
  if (activeTab.value !== 'source' && !form.name.trim()) formErrors.name = '请输入名称'
  if (formMode.value === 'create' && activeTab.value !== 'source' && !form.code.trim())
    formErrors.code = '请输入编码'
  if ((activeTab.value === 'site' || activeTab.value === 'connection') && !form.provider_id)
    formErrors.provider_id = '请选择服务商'
  if (activeTab.value === 'site' && !/^[A-Za-z]{2}$/.test(form.country_code.trim()))
    formErrors.country_code = '请输入两个英文字母'
  if (activeTab.value === 'connection' && !form.credential_profile.trim())
    formErrors.credential_profile = '请输入部署配置名称'
  if (activeTab.value === 'source' && formMode.value === 'create' && !form.connection_id)
    formErrors.connection_id = '请选择 ERP 连接'
  if (activeTab.value === 'source' && formMode.value === 'create' && !form.warehouse_code.trim())
    formErrors.warehouse_code = '请输入 ERP 仓库编码'
  return Object.keys(formErrors).length === 0
}

async function submitForm() {
  if (!validateForm()) return
  isSubmitting.value = true
  try {
    const active = form.is_active === 'true'
    if (activeTab.value === 'provider') {
      if (formMode.value === 'create')
        await createInventoryProvider({
          code: form.code.trim(),
          name: form.name.trim(),
          is_active: active,
        })
      else
        await updateInventoryProvider(editingRecord.value!.id, {
          name: form.name.trim(),
          is_active: active,
        })
    } else if (activeTab.value === 'site') {
      if (formMode.value === 'create')
        await createInventorySite({
          provider_id: Number(form.provider_id),
          code: form.code.trim(),
          name: form.name.trim(),
          country_code: form.country_code.trim().toUpperCase(),
          is_active: active,
        })
      else
        await updateInventorySite(editingRecord.value!.id, {
          name: form.name.trim(),
          country_code: form.country_code.trim().toUpperCase(),
          is_active: active,
        })
    } else if (activeTab.value === 'connection') {
      if (formMode.value === 'create')
        await createInventoryConnection({
          provider_id: Number(form.provider_id),
          code: form.code.trim(),
          name: form.name.trim(),
          adapter: 'yuancang',
          credential_profile: form.credential_profile.trim(),
          is_active: active,
        })
      else
        await updateInventoryConnection(editingRecord.value!.id, {
          name: form.name.trim(),
          credential_profile: form.credential_profile.trim(),
          is_active: active,
        })
    } else if (formMode.value === 'create') {
      await createInventoryStockSource({
        connection_id: Number(form.connection_id),
        warehouse_code: form.warehouse_code.trim(),
        site_id: form.site_id ? Number(form.site_id) : null,
        external_site_code: form.external_site_code.trim(),
      })
    } else {
      await updateInventoryStockSource(editingRecord.value!.id, {
        site_id: form.site_id ? Number(form.site_id) : null,
        external_site_code: form.external_site_code.trim(),
      })
    }
    isFormOpen.value = false
    message.success(`${currentName.value}${formMode.value === 'create' ? '创建' : '修改'}成功`)
    await Promise.all([loadRecords(true), loadOptions()])
  } catch (error) {
    Object.assign(formErrors, getApiFieldErrors(error))
    message.error(getApiErrorMessage(error))
  } finally {
    isSubmitting.value = false
  }
}

// ============ 连接测试、仓库同步和刷新计划 ============
async function testConnection(connection: InventoryConnection) {
  testingConnectionId.value = connection.id
  try {
    const response = await testInventoryConnection(connection.id)
    message.success(`连接成功，账号可访问 ${response.data.warehouse_count} 个仓库`)
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    testingConnectionId.value = null
  }
}

function actionOptions() {
  const options = []
  if (canCreateCurrent.value)
    options.push({
      label: activeTab.value === 'source' ? '编辑站点绑定' : `编辑${currentName.value}`,
      value: 'edit',
    })
  if (activeTab.value === 'connection' && canTestConnections.value)
    options.push({ label: '测试连接', value: 'test' })
  if (activeTab.value === 'connection' && canManageConnections.value)
    options.push({ label: '同步可用仓库', value: 'warehouse-sync' })
  if (activeTab.value === 'source') options.push({ label: '刷新计划', value: 'schedule' })
  return options
}

function handleAction(value: string, record: SettingsRecord) {
  if (value === 'edit') openForm(record)
  if (value === 'test') void testConnection(record as InventoryConnection)
  if (value === 'warehouse-sync' && activeTab.value === 'connection' && canManageConnections.value)
    warehouseSyncConnection.value = record as InventoryConnection
  if (value === 'schedule') void openSchedule(record as InventoryStockSourceSetting)
}

function handleWarehouseSyncApplied(result: InventoryWarehouseSyncResult) {
  warehouseSyncConnection.value = null
  changeTab('source')
  const changedSite = result.applied.some(({ action }) => action === 'bind_site')
  if (changedSite) {
    message.warning(
      `已同步 ${result.applied.length} 个仓库。请按新站点重新刷新库存并核对商品映射。`,
    )
  } else {
    message.success(`已同步 ${result.applied.length} 个仓库`)
  }
}

async function openSchedule(source: InventoryStockSourceSetting) {
  scheduleSource.value = source
  schedule.value = null
  isScheduleOpen.value = true
  isLoadingSchedule.value = true
  try {
    const response = await getInventoryRefreshSchedule(source.id)
    schedule.value = response.data
    scheduleEnabled.value = String(response.data.is_enabled)
    scheduleInterval.value = String(response.data.interval_minutes)
  } catch (error) {
    message.error(getApiErrorMessage(error))
    isScheduleOpen.value = false
  } finally {
    isLoadingSchedule.value = false
  }
}

async function saveSchedule() {
  if (!scheduleSource.value) return
  const interval = Number(scheduleInterval.value)
  if (!Number.isInteger(interval) || interval < 1 || interval > 32767) {
    message.warning('刷新间隔必须是 1 至 32767 分钟的整数')
    return
  }
  isSavingSchedule.value = true
  try {
    const response = await updateInventoryRefreshSchedule(scheduleSource.value.id, {
      is_enabled: scheduleEnabled.value === 'true',
      interval_minutes: interval,
    })
    schedule.value = response.data
    isScheduleOpen.value = false
    message.success('库存刷新计划已保存')
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    isSavingSchedule.value = false
  }
}

onMounted(async () => {
  isLoading.value = true
  try {
    await Promise.all([loadOptions(), loadRecords()])
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    isLoading.value = false
  }
})
</script>

<template>
  <section class="settings-page">
    <header class="page-header">
      <AppStatGroup :items="statItems" aria-label="库存配置统计" />
      <div class="header-actions">
        <AppSearchInput
          v-model="keyword"
          :placeholder="`搜索${currentName}`"
          :aria-label="`搜索${currentName}`"
          @search="submitSearch"
          @clear="submitSearch"
        />
        <AppButton v-if="canCreateCurrent" @click="openForm()"
          ><template #icon><i class="bi bi-plus-lg" aria-hidden="true"></i></template>新增{{
            currentName
          }}</AppButton
        >
      </div>
    </header>

    <AppResponsiveFilterBar
      :active-filter-count="statusFilter ? 1 : 0"
      :mobile-filters="activeTab !== 'source'"
      mobile-filter-label="设置筛选"
      :can-reset="Boolean(statusFilter)"
      @reset="resetFilters"
    >
      <template #primary>
        <AppTabs
          :model-value="activeTab"
          :options="tabOptions"
          aria-label="库存配置类型"
          @update:model-value="changeTab"
        />
      </template>
      <template #filters>
        <AppFilterField v-if="activeTab !== 'source'" label="启停状态">
          <AppSelect
            v-model="statusFilter"
            class="status-filter"
            :options="statusOptions"
            aria-label="筛选启停状态"
            @change="submitSearch"
          />
        </AppFilterField>
        <AppSelect
          data-desktop-filter-only
          :model-value="String(pageSize)"
          class="page-size-filter"
          :options="pageSizeOptions"
          aria-label="选择每页设置数量"
          @update:model-value="changePageSize"
        />
      </template>
      <template #tools>
        <AppRefreshButton
          :label="`刷新${currentName}列表`"
          :disabled="isLoading"
          :loading="isUpdating"
          @refresh="loadRecords(true)"
        />
      </template>
    </AppResponsiveFilterBar>

    <AppDataRegion
      class="settings-content"
      :loading="isLoading"
      :updating="isUpdating"
      :error="errorMessage && !records.length ? errorMessage : ''"
      :empty="!records.length"
      :content-key="`${activeTab}-${contentVersion}`"
      :loading-title="`正在加载${currentName}`"
      loading-description="正在读取库存配置和权限范围。"
      :error-title="`${currentName}加载失败`"
      :empty-title="`还没有${currentName}`"
      :empty-description="
        canCreateCurrent ? `点击“新增${currentName}”开始配置。` : '当前没有可查看的配置。'
      "
      empty-icon="bi bi-sliders"
      :aria-label="`${currentName}列表`"
      @retry="loadRecords()"
    >
      <div class="settings-list">
        <article v-for="record in records" :key="record.id" class="settings-row">
          <template v-if="activeTab !== 'source'">
            <div class="record-identity">
              <strong>{{ 'name' in record ? record.name : '' }}</strong
              ><span>{{ 'code' in record ? record.code : '' }}</span>
            </div>
            <div v-if="activeTab === 'site'" class="record-field">
              <span>服务商 / 国家</span
              ><strong
                >{{ getProviderName((record as InventorySite).provider_id) }} ·
                {{ (record as InventorySite).country_code }}</strong
              >
            </div>
            <div v-if="activeTab === 'connection'" class="record-field">
              <span>服务商 / 适配器</span
              ><strong
                >{{ getProviderName((record as InventoryConnection).provider_id) }} ·
                {{ (record as InventoryConnection).adapter }}</strong
              >
            </div>
            <div v-if="activeTab === 'connection'" class="record-field secondary-field">
              <span>部署配置</span
              ><strong>{{ (record as InventoryConnection).credential_profile }}</strong>
            </div>
            <div class="record-field secondary-field">
              <span>更新时间</span
              ><strong>{{
                formatDateTime('updated_at' in record ? record.updated_at : null)
              }}</strong>
            </div>
            <AppStatusBadge
              :variant="'is_active' in record && record.is_active ? 'success' : 'neutral'"
              >{{ 'is_active' in record && record.is_active ? '已启用' : '已停用' }}</AppStatusBadge
            >
          </template>
          <template v-else>
            <div class="record-identity">
              <strong>仓库 {{ (record as InventoryStockSourceSetting).warehouse_code }}</strong
              ><span>{{
                getConnectionName((record as InventoryStockSourceSetting).connection_id)
              }}</span>
            </div>
            <div class="record-field">
              <span>平台站点</span
              ><strong>{{ getSiteName((record as InventoryStockSourceSetting).site_id) }}</strong>
            </div>
            <div class="record-field">
              <span>ERP 站点编码</span
              ><strong>{{
                (record as InventoryStockSourceSetting).external_site_code || '—'
              }}</strong>
            </div>
            <div class="record-field secondary-field">
              <span>服务商</span
              ><strong>{{
                getProviderName((record as InventoryStockSourceSetting).provider_id)
              }}</strong>
            </div>
            <AppStatusBadge :variant="record.is_active ? 'success' : 'neutral'">
              {{ record.is_active ? '已启用' : '已停用' }}
            </AppStatusBadge>
          </template>
          <AppSelect
            v-if="actionOptions().length"
            class="row-actions"
            model-value=""
            variant="icon"
            :options="actionOptions()"
            :aria-label="`操作${currentName}`"
            :disabled="testingConnectionId === record.id"
            @update:model-value="handleAction($event, record)"
            ><template #trigger><i class="bi bi-three-dots" aria-hidden="true"></i></template
          ></AppSelect>
        </article>
      </div>
      <template #footer>
        <AppPagination
          :current-page="page"
          :total-pages="totalPages"
          :total-items="totalCount"
          :page-size="pageSize"
          :item-label="`条${currentName}`"
          :disabled="isLoading || isUpdating"
          :loading="isLoading"
          :aria-label="`${currentName}分页`"
          @change="changePage"
        />
      </template>
    </AppDataRegion>

    <InventoryWarehouseSyncDialog
      v-if="warehouseSyncConnection"
      :connection="warehouseSyncConnection"
      @close="warehouseSyncConnection = null"
      @applied="handleWarehouseSyncApplied"
    />

    <AppModal
      v-model="isFormOpen"
      :title="`${formMode === 'create' ? '新增' : '编辑'}${currentName}`"
      size="medium"
      :close-disabled="isSubmitting"
    >
      <form id="inventory-settings-form" class="settings-form" @submit.prevent="submitForm">
        <AppFormField
          v-if="(activeTab === 'site' || activeTab === 'connection') && formMode === 'create'"
          control-id="settings-provider"
          label="所属服务商"
          required
          :error="formErrors.provider_id"
        >
          <AppSelect
            v-model="form.provider_id"
            control-id="settings-provider"
            :options="providerOptions"
            placeholder="选择服务商"
            aria-label="选择所属服务商"
          />
        </AppFormField>
        <AppFormField
          v-if="activeTab === 'source' && formMode === 'create'"
          control-id="settings-connection"
          label="ERP 连接"
          required
          :error="formErrors.connection_id"
        >
          <AppSelect
            v-model="form.connection_id"
            control-id="settings-connection"
            :options="connectionOptions"
            placeholder="选择 ERP 连接"
            aria-label="选择 ERP 连接"
          />
        </AppFormField>
        <AppFormField
          v-if="activeTab !== 'source'"
          v-slot="{ invalid, describedBy }"
          control-id="settings-name"
          label="名称"
          required
          :error="formErrors.name"
        >
          <input
            id="settings-name"
            v-model="form.name"
            :aria-invalid="invalid"
            :aria-describedby="describedBy"
            autocomplete="off"
          />
        </AppFormField>
        <AppFormField
          v-if="formMode === 'create' && activeTab !== 'source'"
          v-slot="{ invalid, describedBy }"
          control-id="settings-code"
          label="编码"
          required
          :error="formErrors.code"
          helper="以小写字母开头，只使用小写字母、数字和下划线。"
        >
          <input
            id="settings-code"
            v-model="form.code"
            :aria-invalid="invalid"
            :aria-describedby="describedBy"
            autocomplete="off"
          />
        </AppFormField>
        <AppFormField
          v-if="activeTab === 'site'"
          v-slot="{ invalid, describedBy }"
          control-id="settings-country"
          label="国家代码"
          required
          :error="formErrors.country_code"
          helper="两个英文字母，例如 TH。"
        >
          <input
            id="settings-country"
            v-model="form.country_code"
            maxlength="2"
            :aria-invalid="invalid"
            :aria-describedby="describedBy"
            autocomplete="off"
          />
        </AppFormField>
        <AppFormField
          v-if="activeTab === 'connection'"
          control-id="settings-adapter"
          label="ERP 适配器"
          required
        >
          <AppSelect
            v-model="form.adapter"
            control-id="settings-adapter"
            :options="[{ label: '元仓', value: 'yuancang' }]"
            disabled
            aria-label="ERP 适配器"
          />
        </AppFormField>
        <AppFormField
          v-if="activeTab === 'connection'"
          v-slot="{ invalid, describedBy }"
          control-id="settings-profile"
          label="部署配置名称"
          required
          :error="formErrors.credential_profile"
          helper="只保存环境配置名称，不会显示或提交密钥。"
        >
          <input
            id="settings-profile"
            v-model="form.credential_profile"
            :aria-invalid="invalid"
            :aria-describedby="describedBy"
            autocomplete="off"
          />
        </AppFormField>
        <AppFormField
          v-if="activeTab === 'source' && formMode === 'create'"
          v-slot="{ invalid, describedBy }"
          control-id="settings-warehouse"
          label="ERP 仓库编码"
          required
          :error="formErrors.warehouse_code"
        >
          <input
            id="settings-warehouse"
            v-model="form.warehouse_code"
            :aria-invalid="invalid"
            :aria-describedby="describedBy"
            autocomplete="off"
          />
        </AppFormField>
        <AppFormField
          v-if="activeTab === 'source'"
          control-id="settings-site"
          label="平台站点"
          optional
          helper="商品映射要求先绑定站点。修改站点后需要从 ERP 刷新库存。"
        >
          <AppSelect
            v-model="form.site_id"
            control-id="settings-site"
            :options="siteOptions"
            aria-label="选择平台站点"
          />
        </AppFormField>
        <AppFormField
          v-if="activeTab === 'source'"
          v-slot="{ invalid, describedBy }"
          control-id="settings-external-site"
          label="ERP 站点编码"
          optional
          :error="formErrors.external_site_code"
        >
          <input
            id="settings-external-site"
            v-model="form.external_site_code"
            :aria-invalid="invalid"
            :aria-describedby="describedBy"
            autocomplete="off"
          />
        </AppFormField>
        <AppFormField
          v-if="activeTab !== 'source'"
          control-id="settings-active"
          label="启停状态"
          required
        >
          <AppSelect
            v-model="form.is_active"
            control-id="settings-active"
            :options="booleanOptions"
            aria-label="选择启停状态"
          />
        </AppFormField>
      </form>
      <template #footer>
        <AppButton variant="secondary" :disabled="isSubmitting" @click="isFormOpen = false"
          >取消</AppButton
        >
        <AppButton type="submit" form="inventory-settings-form" :loading="isSubmitting"
          >保存</AppButton
        >
      </template>
    </AppModal>

    <AppModal
      v-model="isScheduleOpen"
      title="库存刷新计划"
      size="medium"
      :close-disabled="isSavingSchedule"
    >
      <div v-if="isLoadingSchedule" class="schedule-loading">
        <i class="bi bi-arrow-repeat" aria-hidden="true"></i>正在读取刷新计划
      </div>
      <form
        v-else
        id="inventory-schedule-form"
        class="settings-form"
        @submit.prevent="saveSchedule"
      >
        <div class="schedule-summary">
          <strong>仓库 {{ scheduleSource?.warehouse_code }}</strong
          ><span>当前状态：{{ schedule?.last_status || 'pending' }}</span
          ><span>下次到期：{{ formatDateTime(schedule?.next_run_at || null) }}</span
          ><span v-if="schedule?.last_failure_code"
            >最近原因：{{ schedule.last_failure_code }}</span
          >
        </div>
        <AppFormField control-id="schedule-enabled" label="自动刷新" required>
          <AppSelect
            v-model="scheduleEnabled"
            control-id="schedule-enabled"
            :options="[
              { label: '启用', value: 'true' },
              { label: '关闭', value: 'false' },
            ]"
            aria-label="选择自动刷新状态"
          />
        </AppFormField>
        <AppFormField
          v-slot="{ invalid, describedBy }"
          control-id="schedule-interval"
          label="刷新间隔（分钟）"
          required
          helper="允许 1 至 32767 分钟。部署任务需由后端每分钟运行调度命令。"
        >
          <input
            id="schedule-interval"
            v-model="scheduleInterval"
            type="number"
            min="1"
            max="32767"
            :aria-invalid="invalid"
            :aria-describedby="describedBy"
          />
        </AppFormField>
      </form>
      <template #footer>
        <AppButton variant="secondary" :disabled="isSavingSchedule" @click="isScheduleOpen = false"
          >取消</AppButton
        >
        <AppButton
          v-if="canManageConnections"
          type="submit"
          form="inventory-schedule-form"
          :loading="isSavingSchedule"
          :disabled="isLoadingSchedule"
          >保存计划</AppButton
        >
      </template>
    </AppModal>
  </section>
</template>

<style scoped>
.settings-page {
  display: flex;
  min-height: 100%;
  flex-direction: column;
  gap: var(--space-4);
}

.page-header,
.header-actions,
.settings-row {
  display: flex;
  align-items: center;
}

.page-header {
  justify-content: space-between;
  gap: var(--space-4);
}

.header-actions {
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.status-filter {
  width: 160px;
}

.page-size-filter {
  width: 128px;
}

.settings-content {
  min-height: 360px;
}

.settings-list {
  display: grid;
  gap: var(--space-2);
}

.settings-row {
  min-width: 0;
  min-height: 72px;
  gap: var(--space-4);
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-card);
  background: var(--color-surface);
  box-shadow: var(--shadow-card);
}

.settings-row:hover {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-card-hover);
}

.record-identity,
.record-field {
  display: grid;
  min-width: 0;
  gap: var(--space-1);
}

.record-identity {
  flex: 1 1 240px;
}

.record-field {
  flex: 1 1 170px;
}

.record-identity strong,
.record-field strong {
  overflow: hidden;
  color: var(--color-heading);
  font-size: var(--font-size-body);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.record-identity span,
.record-field span {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.row-actions {
  flex: 0 0 auto;
}

.settings-form {
  display: grid;
  min-height: 390px;
  align-content: start;
  gap: var(--space-4);
}

.settings-form :deep(input) {
  width: 100%;
  min-height: var(--control-height-default);
  box-sizing: border-box;
  padding: 0 var(--control-padding-inline);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  color: var(--color-text);
  background: var(--color-input-background);
  font: inherit;
}

.settings-form :deep(input:focus) {
  border-color: var(--color-primary);
  box-shadow: var(--shadow-focus);
  outline: none;
}

.settings-form :deep(input[aria-invalid='true']) {
  border-color: var(--color-danger);
}

.schedule-summary {
  display: grid;
  gap: var(--space-1);
  padding: var(--space-3);
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  background: var(--color-surface-muted);
  font-size: var(--font-size-secondary);
}

.schedule-summary strong {
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.schedule-loading {
  display: flex;
  min-height: 300px;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  color: var(--color-text-muted);
}

.schedule-loading i {
  animation: inventory-spin 900ms linear infinite;
}

@keyframes inventory-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 980px) {
  .page-header {
    align-items: stretch;
    flex-direction: column;
  }

  .header-actions {
    justify-content: flex-start;
  }

  .secondary-field {
    display: none;
  }
}

@media (max-width: 640px) {
  .settings-page {
    gap: var(--space-3);
  }

  .header-actions {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
  }

  .header-actions :deep(.app-search-input) {
    grid-column: 1 / -1;
  }

  .status-filter {
    width: 100%;
  }

  .settings-row {
    display: grid;
    min-height: 96px;
    gap: var(--space-2);
    padding: var(--space-3);
    grid-template-columns: minmax(0, 1fr) auto;
  }

  .record-identity {
    grid-column: 1;
  }

  .record-field {
    grid-column: 1 / -1;
  }

  .settings-row > :deep(.app-status-badge),
  .row-actions {
    grid-column: 2;
    grid-row: 1;
  }

  .settings-form {
    min-height: 330px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .schedule-loading i {
    animation: none;
  }
}
</style>
