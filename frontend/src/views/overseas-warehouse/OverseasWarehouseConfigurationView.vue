<script setup lang="ts">
// 这个页面负责：查看、新增、编辑、测试和删除海外仓连接。

import { computed, onMounted, reactive, ref, shallowRef, watch } from 'vue'

import { getApiErrorMessage, getApiErrorStatus, getApiFieldErrors } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppIconButton from '@/components/actions/AppIconButton.vue'
import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppStatGroup, { type AppStatItem } from '@/components/data-display/AppStatGroup.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppFormField from '@/components/forms/AppFormField.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppConfirmModal from '@/components/overlays/AppConfirmModal.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { useFormModalGuard } from '@/composables/useFormModalGuard'
import { useMessage } from '@/composables/useMessage'
import {
  createOverseasWarehouseConnection,
  deleteOverseasWarehouseConnection,
  getOverseasWarehouseConnectionList,
  saveConnectionWebAccount,
  syncConnectionBundles,
  testConnectionWebAccount,
  testOverseasWarehouseConnection,
  updateOverseasWarehouseConnection,
} from '@/modules/overseas-warehouse/api'
import type {
  OverseasWarehouseConnection,
  OverseasWarehouseConnectionListData,
  OverseasWarehouseConnectionUpdatePayload,
} from '@/modules/overseas-warehouse/types'
import { usePermissionStore } from '@/stores/permission'
import OverseasWarehouseConnectionDetail from '@/views/overseas-warehouse/OverseasWarehouseConnectionDetail.vue'

const pageSize = 20
const pageData = shallowRef<OverseasWarehouseConnectionListData | null>(null)
const statItems = computed<AppStatItem[]>(() => [
  // 接口的 count 是全部连接总数，results 只包含当前页。
  { label: '连接总数', value: pageData.value?.count, icon: 'bi bi-link-45deg' },
])
const isLoading = ref(true)
const isUpdating = ref(false)
const contentVersion = ref(0)
const loadError = ref('')
const message = useMessage()
let latestRequestId = 0

// 记录正在测试的连接，避免用户重复点击时发出相同请求。
const testingConnections = reactive(new Set<number>())
const testingWebAccounts = reactive(new Set<number>())
// 同步状态放在列表页，关闭详情再打开也不会重复发请求。
const syncingBundles = reactive(new Set<number>())
const accessMethods = [
  { key: 'api', label: '开放平台 API', configuredField: 'credentials_configured' },
  { key: 'web', label: '网页采集', configuredField: 'web_account_configured' },
] as const
type AccessMethod = (typeof accessMethods)[number]['key']
// 测试时间按接入方式和连接分别记录，避免显示到另一行。
const accessTestTimes = reactive<Record<AccessMethod, Map<number, string>>>({
  api: new Map(),
  web: new Map(),
})
const testTimeFormatter = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai',
  dateStyle: 'short',
  timeStyle: 'medium',
})

const permissionStore = usePermissionStore()
const canViewConnections = computed(() => permissionStore.hasPermission('overseas_warehouse.view'))
const canManageConnections = computed(() =>
  permissionStore.hasPermission('overseas_warehouse.manage_connections'),
)
const providerOptions = [{ label: '元仓', value: 'yc' }]
const credentialFields = [
  { key: 'app_key', label: 'App Key' },
  { key: 'app_secret', label: 'App Secret' },
] as const
const connectionFields = ['name', 'provider_code', 'app_key', 'app_secret', 'is_active'] as const
const form = reactive({ name: '', app_key: '', app_secret: '', is_active: true })
const formErrors = ref<Partial<Record<(typeof connectionFields)[number], string>>>({})
const connectionFormElement = ref<HTMLFormElement | null>(null)
const editTarget = shallowRef<OverseasWarehouseConnection | null>(null)
const editApiCredentials = ref(false)
const showApiFields = computed(() => !editTarget.value || editApiCredentials.value)
const isFormOpen = ref(false)
const isSaving = ref(false)
const deleteTarget = shallowRef<OverseasWarehouseConnection | null>(null)
const isDeleteOpen = ref(false)
const isDeleting = ref(false)
const detailConnectionId = ref<number | null>(null)
const isDetailOpen = ref(false)
const webTarget = shallowRef<OverseasWarehouseConnection | null>(null)
const webUsername = ref('')
const webPassword = ref('')
const isSavingWebAccount = ref(false)
const {
  isDiscardOpen,
  captureInitialState,
  requestClose,
  handleModelUpdate,
  discardChanges,
  closeAfterSave,
  focusFirstInvalidField,
} = useFormModalGuard({
  isOpen: isFormOpen,
  isSubmitting: isSaving,
  // 关闭提醒只需要知道有没有输入过凭据，快照里不保存凭据原文。
  getSnapshot: () => ({
    name: form.name,
    isActive: form.is_active,
    hasCredentials: Boolean(form.app_key || form.app_secret),
  }),
})

// ============ 获取连接列表 ============
/**
 * 读取指定页，默认刷新当前页。翻页成功后再更新页码，避免失败时页码和列表对不上。
 */
async function loadConnections(page = pageData.value?.page ?? 1, afterMutation = false) {
  if (isUpdating.value && !afterMutation) return

  // 保存或删除后的刷新要盖过旧请求，否则慢一点返回的旧数据可能覆盖新结果。
  const requestId = ++latestRequestId
  isUpdating.value = true
  isLoading.value = pageData.value === null
  loadError.value = ''

  try {
    const response = await getOverseasWarehouseConnectionList({ page, page_size: pageSize })
    if (requestId !== latestRequestId) return
    pageData.value = response.data
    // 即使页码和列表内容相同，成功读取后也播放一次公共过渡。
    contentVersion.value += 1
  } catch (error) {
    if (requestId !== latestRequestId) return
    const failure = getApiErrorMessage(error)
    const status = getApiErrorStatus(error)
    // 普通请求失败时保留上次结果。登录失效或权限被收回后，需要清掉原列表。
    if (!pageData.value || status === 401 || status === 403) {
      pageData.value = null
      loadError.value = failure
    } else {
      message.error(failure)
    }
  } finally {
    if (requestId === latestRequestId) {
      isLoading.value = false
      isUpdating.value = false
    }
  }
}

// ============ 新增和编辑海外仓连接 ============
/** 清空表单和错误，避免下次打开时带出上一轮填写的凭据。 */
function resetConnectionForm() {
  Object.assign(form, { name: '', app_key: '', app_secret: '', is_active: true })
  formErrors.value = {}
}

/** 新增时填写完整资料；已有连接按入口编辑基本信息或 API 凭据。 */
function openConnectionForm(connection: OverseasWarehouseConnection | null = null, apiOnly = false) {
  if (!canManageConnections.value || isFormOpen.value || isSaving.value) return
  if (connection && testingConnections.has(connection.id)) {
    message.info('这条连接正在测试，请结束后再编辑。')
    return
  }
  resetConnectionForm()
  editTarget.value = connection
  editApiCredentials.value = apiOnly
  if (connection) {
    form.name = connection.name
    form.is_active = connection.is_active
  }
  captureInitialState()
  isFormOpen.value = true
}

/** 用户确认放弃后立即清掉输入，再关闭弹窗。 */
function discardConnectionForm() {
  resetConnectionForm()
  discardChanges()
}

/** 切换连接的启用状态，并清掉这个字段上一次的错误。 */
function toggleConnectionActive() {
  form.is_active = !form.is_active
  delete formErrors.value.is_active
}

/** 校验表单，再按新增或编辑调用对应接口。保存成功后清空表单并刷新当前页。 */
async function saveConnection() {
  if (!canManageConnections.value || !isFormOpen.value || isSaving.value || isDiscardOpen.value)
    return

  const target = editTarget.value
  formErrors.value = {}
  const name = form.name.trim()
  if (!editApiCredentials.value && !name) formErrors.value.name = '请填写连接名称。'
  if (showApiFields.value) {
    for (const field of credentialFields) {
      if (!form[field.key].trim()) formErrors.value[field.key] = `请填写 ${field.label}。`
    }
  }
  if (Object.keys(formErrors.value).length) {
    await focusFirstInvalidField(connectionFormElement.value)
    return
  }

  const changes: OverseasWarehouseConnectionUpdatePayload = {}
  if (target) {
    // 两个编辑入口各自只提交对应字段，改名称时不会顺带改掉凭据。
    if (editApiCredentials.value) {
      changes.app_key = form.app_key
      changes.app_secret = form.app_secret
    } else {
      if (name !== target.name) changes.name = name
      if (form.is_active !== target.is_active) changes.is_active = form.is_active
    }
    if (!Object.keys(changes).length) {
      message.warning('连接配置没有变化。')
      return
    }
  }

  isSaving.value = true
  try {
    // 去空格只是用来判断凭据是否为空，实际提交仍使用供应商签发的原文。
    const response = target
      ? await updateOverseasWarehouseConnection(target.id, changes)
      : await createOverseasWarehouseConnection({
          name,
          provider_code: 'yc',
          app_key: form.app_key,
          app_secret: form.app_secret,
          is_active: form.is_active,
        })
    if (target) {
      const { id, name, is_active, credentials_configured, updated_at } = response.data
      if (editApiCredentials.value) accessTestTimes.api.delete(id)
      // API 编辑的返回值只用来更新 API 相关信息，网页账号状态由自己的保存接口更新。
      updateConnectionStatus(id, { name, is_active, credentials_configured, updated_at })
    }
    resetConnectionForm()
    closeAfterSave()
    message.success(response.message)
    void loadConnections(undefined, true)
  } catch (error) {
    const errors = getApiFieldErrors(error)
    for (const field of connectionFields) {
      if (errors[field]) formErrors.value[field] = errors[field]
    }
    if (Object.keys(formErrors.value).length) {
      isSaving.value = false
      await focusFirstInvalidField(connectionFormElement.value)
    } else {
      message.error(getApiErrorMessage(error))
    }
  } finally {
    isSaving.value = false
  }
}

// ============ 连接快捷操作 ============
// 测试从对应卡片发起，三点菜单只放针对整条连接的操作。
const connectionActions = [
  { label: '编辑基本信息', value: 'edit' },
  { label: '删除连接', value: 'delete' },
]

/** 根据三点菜单选项打开对应操作。 */
function handleConnectionAction(action: string | number, connection: OverseasWarehouseConnection) {
  if (action === 'edit') openConnectionForm(connection)
  if (action === 'delete') openDeleteConfirmation(connection)
}

/** 点击连接信息卡打开基本信息和仓库。 */
function openConnectionDetail(connectionId: number) {
  if (!canViewConnections.value) return
  detailConnectionId.value = connectionId
  isDetailOpen.value = true
}

/** 保存成功后立即更新当前连接的卡片，再由保存流程回读列表。 */
function updateConnectionStatus(connectionId: number, changes: Partial<OverseasWarehouseConnection>) {
  if (pageData.value) {
    pageData.value = {
      ...pageData.value,
      results: pageData.value.results.map((item) => item.id === connectionId
        ? { ...item, ...changes }
        : item),
    }
  }
}

/** 按接入方式打开已有的 API 编辑表单或网页账号表单。 */
function openAccessForm(connection: OverseasWarehouseConnection, method: AccessMethod) {
  if (!canManageConnections.value) return
  if (method === 'api') {
    openConnectionForm(connection, true)
    return
  }
  if (webTarget.value || isSavingWebAccount.value || testingWebAccounts.has(connection.id)) return
  webTarget.value = connection
}

/** 关闭网页账号弹窗时清空输入，重新打开也不会带出原凭据。 */
function closeWebAccountForm() {
  webTarget.value = null
  webUsername.value = ''
  webPassword.value = ''
}

watch(canManageConnections, (allowed) => {
  if (!allowed) closeWebAccountForm()
})

/** 保存成对填写的网页登录凭据，只更新对应连接的保存状态。 */
async function saveWebAccount() {
  const target = webTarget.value
  const username = webUsername.value.trim()
  const password = webPassword.value
  if (!canManageConnections.value || !target || !username || !password || isSavingWebAccount.value) return

  isSavingWebAccount.value = true
  try {
    const { data, message: resultMessage } = await saveConnectionWebAccount(target.id, { username, password })
    // 凭据换过以后，之前的测试时间不能继续显示。
    accessTestTimes.web.delete(target.id)
    updateConnectionStatus(target.id, { web_account_configured: data.web_account_configured })
    closeWebAccountForm()
    message.success(resultMessage)
    void loadConnections(undefined, true)
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    isSavingWebAccount.value = false
  }
}

// ============ 测试已保存的海外仓连接 ============
/** 按项目业务时区显示后端返回的测试时间。 */
function formatTestTime(testedAt: string) {
  const time = new Date(testedAt)
  return Number.isNaN(time.getTime()) ? testedAt : testTimeFormatter.format(time)
}

/** 判断指定卡片是否正在测试，另一种接入方式和其他连接仍可操作。 */
function isTesting(connectionId: number, method: AccessMethod) {
  return (method === 'web' ? testingWebAccounts : testingConnections).has(connectionId)
}

/** 用当前卡片已保存的凭据测试连接，结果按连接编号更新。 */
async function runConnectionTest(connection: OverseasWarehouseConnection, method: AccessMethod) {
  const viaWeb = method === 'web'
  const configured = viaWeb ? connection.web_account_configured : connection.credentials_configured
  if (!canManageConnections.value || !configured || isTesting(connection.id, method)) return
  if (!viaWeb && !connection.is_active) return

  const pending = viaWeb ? testingWebAccounts : testingConnections
  const testTimes = accessTestTimes[method]
  pending.add(connection.id)
  // 重测开始时清掉旧的成功时间，失败时不会留下上一次的结果。
  testTimes.delete(connection.id)
  if (!viaWeb) message.info(`${connection.name} 开始测试`)
  try {
    const { data, message: resultMessage } = await (viaWeb
      ? testConnectionWebAccount(connection.id)
      : testOverseasWarehouseConnection(connection.id))
    testTimes.set(connection.id, data.tested_at)
    message.success(viaWeb ? resultMessage : `${connection.name} 测试成功 · ${formatTestTime(data.tested_at)}`)
  } catch (error) {
    const failure = getApiErrorMessage(error)
    message.error(viaWeb ? failure : `${connection.name} 测试失败：${failure}`)
  } finally {
    pending.delete(connection.id)
  }
}

// ============ 同步组合商品 ============
/** 同步指定连接的组合商品，同一条连接在同步结束前只发一次请求。 */
async function syncBundles(connection: OverseasWarehouseConnection) {
  if (!canManageConnections.value || !connection.is_active || !connection.web_account_configured ||
    syncingBundles.has(connection.id)) return

  syncingBundles.add(connection.id)
  try {
    const { data } = await syncConnectionBundles(connection.id)
    message.success(
      `采集 ${data.count} 条，新增 ${data.created_count} 条，更新 ${data.updated_count} 条，未变化 ${data.unchanged_count} 条`,
    )
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    syncingBundles.delete(connection.id)
  }
}

// ============ 删除海外仓连接 ============
/** 记下用户选中的连接，等确认后再调用删除接口。 */
function openDeleteConfirmation(connection: OverseasWarehouseConnection) {
  if (!canManageConnections.value || isDeleteOpen.value || isDeleting.value) return
  deleteTarget.value = connection
  isDeleteOpen.value = true
}

/** 删除成功后刷新列表。遇到占用时显示后端原因，保留原有列表。 */
async function confirmDeleteConnection() {
  const target = deleteTarget.value
  if (!canManageConnections.value || !target || !isDeleteOpen.value || isDeleting.value) return

  isDeleting.value = true
  try {
    const response = await deleteOverseasWarehouseConnection(target.id)
    accessTestTimes.api.delete(target.id)
    accessTestTimes.web.delete(target.id)
    const current = pageData.value
    let page = current?.page ?? 1
    // 删除当前页最后一条时，原页可能已不存在，直接回到上一页。
    if (page > 1 && current?.results.length === 1 && current.results[0]?.id === target.id) {
      page -= 1
    }
    isDeleteOpen.value = false
    message.success(response.message)
    void loadConnections(page, true)
  } catch (error) {
    const reason = getApiErrorMessage(error)
    if (getApiErrorStatus(error) === 409) {
      isDeleteOpen.value = false
      message.warning(reason)
    } else {
      message.error(reason)
    }
  } finally {
    isDeleting.value = false
  }
}

onMounted(loadConnections)
</script>

<template>
  <section class="connection-page">
    <header class="connection-toolbar">
      <AppStatGroup :items="statItems" aria-label="海外仓连接统计" />
      <div class="connection-tools">
        <AppButton v-if="canManageConnections" @click="openConnectionForm()">
          <template #icon><i class="bi bi-plus-lg" aria-hidden="true"></i></template>
          新增连接
        </AppButton>
        <AppRefreshButton
          label="刷新海外仓连接"
          :disabled="isLoading || isUpdating"
          @refresh="loadConnections()"
        />
      </div>
    </header>

    <AppDataRegion
      :loading="isLoading"
      :updating="isUpdating"
      :error="loadError"
      :empty="!pageData?.results.length"
      :content-key="contentVersion"
      aria-label="海外仓连接列表"
      loading-title="正在加载海外仓连接"
      error-title="海外仓连接加载失败"
      empty-title="暂无海外仓连接"
      @retry="loadConnections()"
    >
      <ul class="connection-list">
        <li
          v-for="connection in pageData?.results"
          :key="connection.id"
          class="connection-row"
        >
          <div class="connection-summary">
            <!-- 点击基本信息可打开详情，接入操作和三点菜单各自处理点击。 -->
            <button
              v-if="canViewConnections"
              type="button"
              class="connection-detail-trigger"
              aria-haspopup="dialog"
              :aria-label="`查看连接详情：${connection.name}`"
              @click="openConnectionDetail(connection.id)"
            ></button>
            <strong class="connection-name">{{ connection.name }}</strong>
            <div class="connection-summary-meta">
              <span>{{ connection.provider_code === 'yc' ? '元仓' : connection.provider_code }}</span>
              <AppStatusBadge :variant="connection.is_active ? 'success' : 'neutral'">
                {{ connection.is_active ? '已启用' : '已停用' }}
              </AppStatusBadge>
            </div>
            <AppSelect
              v-if="canManageConnections"
              class="connection-actions"
              model-value=""
              variant="icon"
              :aria-label="`连接快捷操作：${connection.name}`"
              :options="connectionActions"
              @update:model-value="handleConnectionAction($event, connection)"
            >
              <template #trigger>
                <i class="bi bi-three-dots" aria-hidden="true"></i>
              </template>
            </AppSelect>
          </div>
          <section
            v-for="method in accessMethods"
            :key="method.key"
            class="connection-access-row"
            :aria-label="`${connection.name}的${method.label}`"
          >
            <div class="connection-access-heading">
              <h3>{{ method.label }}</h3>
              <AppStatusBadge :variant="connection[method.configuredField] ? 'info' : 'warning'">
                {{ connection[method.configuredField] ? '已保存' : '未配置' }}
              </AppStatusBadge>
            </div>
            <span v-if="connection[method.configuredField] && accessTestTimes[method.key].has(connection.id)" role="status" class="connection-test-result">
              <AppStatusBadge variant="success" compact>测试成功</AppStatusBadge>
              <time :datetime="accessTestTimes[method.key].get(connection.id)">
                {{ formatTestTime(accessTestTimes[method.key].get(connection.id)!) }}
              </time>
            </span>
            <div v-if="canManageConnections" class="connection-access-actions">
              <AppIconButton
                aria-haspopup="dialog"
                :disabled="isTesting(connection.id, method.key)"
                :label="`${connection[method.configuredField] ? '修改' : '配置'} ${connection.name} 的 ${method.label}`"
                :title="connection[method.configuredField] ? '修改' : '配置'"
                @click="openAccessForm(connection, method.key)"
              >
                <i :class="connection[method.configuredField] ? 'bi bi-pencil' : 'bi bi-plus-lg'" aria-hidden="true"></i>
              </AppIconButton>
              <AppIconButton
                v-if="connection[method.configuredField]"
                :loading="isTesting(connection.id, method.key)"
                :disabled="method.key === 'api' && !connection.is_active"
                :label="`测试连接（${method.label}）`"
                :title="isTesting(connection.id, method.key) ? '正在测试' : '测试连接'"
                @click="runConnectionTest(connection, method.key)"
              >
                <i class="bi bi-plug" aria-hidden="true"></i>
              </AppIconButton>
            </div>
          </section>
        </li>
      </ul>

      <template #footer>
        <AppPagination
          v-if="isLoading || pageData"
          :current-page="pageData?.page ?? 1"
          :total-pages="pageData?.total_pages ?? 1"
          :total-items="pageData?.count ?? 0"
          :page-size="pageData?.page_size ?? pageSize"
          :loading="isLoading"
          :disabled="isUpdating"
          item-label="条连接"
          @change="loadConnections"
        />
      </template>
    </AppDataRegion>

    <AppModal
      :model-value="isFormOpen"
      :title="editApiCredentials ? '配置 API 凭据' : editTarget ? '编辑基本信息' : '新增海外仓连接'"
      size="medium"
      :initial-focus="editApiCredentials ? '#warehouse-connection-app_key' : '#warehouse-connection-name'"
      :close-disabled="isSaving"
      :suspended="isDiscardOpen"
      @update:model-value="handleModelUpdate"
    >
      <form
        id="warehouse-connection-form"
        ref="connectionFormElement"
        class="app-entity-form"
        autocomplete="off"
        novalidate
        @submit.prevent="saveConnection"
      >
        <AppFormField
          v-if="!editApiCredentials"
          v-slot="{ invalid, describedBy }"
          control-id="warehouse-connection-name"
          label="连接名称"
          required
          :error="formErrors.name"
        >
          <input
            id="warehouse-connection-name"
            v-model="form.name"
            class="app-field-control"
            maxlength="100"
            required
            :class="{ 'is-error': invalid }"
            :disabled="isSaving"
            :aria-invalid="invalid"
            :aria-describedby="describedBy"
            @input="delete formErrors.name"
          />
        </AppFormField>

        <AppFormField
          v-if="!editTarget"
          v-slot="{ invalid, describedBy }"
          control-id="warehouse-connection-provider"
          label="服务商"
          required
          :error="formErrors.provider_code"
        >
          <AppSelect
            control-id="warehouse-connection-provider"
            class="app-field-control"
            model-value="yc"
            :options="providerOptions"
            :disabled="isSaving"
            :class="{ 'is-error': invalid }"
            :aria-invalid="invalid"
            :aria-describedby="describedBy"
          />
        </AppFormField>

        <AppFormField
          v-for="field in showApiFields ? credentialFields : []"
          :key="field.key"
          v-slot="{ invalid, describedBy }"
          :control-id="`warehouse-connection-${field.key}`"
          :label="field.label"
          required
          :error="formErrors[field.key]"
        >
          <input
            :id="`warehouse-connection-${field.key}`"
            v-model="form[field.key]"
            class="app-field-control"
            type="password"
            autocomplete="new-password"
            maxlength="1024"
            required
            :disabled="isSaving"
            :class="{ 'is-error': invalid }"
            :aria-invalid="invalid"
            :aria-describedby="describedBy"
            @input="delete formErrors[field.key]"
          />
        </AppFormField>

        <AppFormField
          v-if="!editApiCredentials"
          v-slot="{ invalid, describedBy }"
          control-id="warehouse-connection-active"
          label="启用连接"
          :error="formErrors.is_active"
        >
          <div class="app-switch-row">
            <span class="app-form-caption">{{ form.is_active ? '已启用' : '已停用' }}</span>
            <button
              id="warehouse-connection-active"
              type="button"
              role="switch"
              :aria-checked="form.is_active"
              :aria-invalid="invalid"
              :aria-describedby="describedBy"
              :class="{ 'is-on': form.is_active }"
              :disabled="isSaving"
              @click="toggleConnectionActive"
            >
              <span></span>
            </button>
          </div>
        </AppFormField>
      </form>
      <template #footer>
        <AppButton variant="secondary" :disabled="isSaving" @click="requestClose">取消</AppButton>
        <AppButton
          type="submit"
          form="warehouse-connection-form"
          :loading="isSaving"
          loading-text="正在保存"
          >{{ editApiCredentials ? '保存凭据' : '保存连接' }}</AppButton
        >
      </template>
    </AppModal>

    <AppModal
      :model-value="webTarget !== null && canManageConnections"
      title="配置网页账号"
      size="medium"
      initial-focus="#warehouse-web-username"
      :close-disabled="isSavingWebAccount"
      @update:model-value="!$event && closeWebAccountForm()"
    >
      <form id="warehouse-web-account-form" class="app-entity-form" autocomplete="off" @submit.prevent="saveWebAccount">
        <AppFormField label="网页用户名" control-id="warehouse-web-username" required>
          <input id="warehouse-web-username" v-model="webUsername" class="app-control" type="text"
            autocomplete="off" maxlength="255" required :disabled="isSavingWebAccount" />
        </AppFormField>
        <AppFormField label="网页密码" control-id="warehouse-web-password" required>
          <input id="warehouse-web-password" v-model="webPassword" class="app-control" type="password"
            autocomplete="new-password" maxlength="1024" required :disabled="isSavingWebAccount" />
        </AppFormField>
      </form>
      <template #footer>
        <AppButton variant="secondary" :disabled="isSavingWebAccount" @click="closeWebAccountForm">取消</AppButton>
        <AppButton type="submit" form="warehouse-web-account-form" :loading="isSavingWebAccount"
          loading-text="正在保存" :disabled="!webUsername.trim() || !webPassword">
          {{ webTarget?.web_account_configured ? '替换网页账号' : '保存网页账号' }}
        </AppButton>
      </template>
    </AppModal>

    <OverseasWarehouseConnectionDetail
      v-if="detailConnectionId !== null"
      :model-value="isDetailOpen && canViewConnections"
      :connection-id="detailConnectionId"
      :can-manage="canManageConnections"
      :bundle-syncing="syncingBundles.has(detailConnectionId)"
      @sync-bundles="syncBundles"
      @update:model-value="isDetailOpen = $event"
    />
    <AppConfirmModal
      v-model="isDiscardOpen"
      :title="editTarget ? '放弃编辑连接' : '放弃新增连接'"
      heading="确定关闭连接表单？"
      description="当前填写的内容还没有保存，关闭后将清空表单。"
      variant="warning"
      :confirm-text="editTarget ? '放弃修改' : '放弃新增'"
      cancel-text="继续填写"
      handoff
      keep-mounted
      @confirm="discardConnectionForm"
    />
    <AppConfirmModal
      v-model="isDeleteOpen"
      title="删除海外仓连接"
      heading="确认删除这条连接？"
      :subject="deleteTarget?.name"
      description="删除后，本地连接配置不可恢复。"
      variant="danger"
      confirm-text="确认删除"
      loading-text="正在删除"
      :loading="isDeleting"
      @confirm="confirmDeleteConnection"
    />
  </section>
</template>

<style scoped>
.connection-page {
  display: flex;
  min-height: var(--admin-page-min-height);
  flex-direction: column;
  font-size: var(--font-size-body);
}

.connection-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  margin-bottom: var(--space-5);
}

.connection-tools {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

@media (max-width: 820px) {
  .connection-toolbar {
    flex-direction: column;
    align-items: stretch;
  }

  .connection-tools {
    justify-content: flex-end;
  }
}

.connection-list {
  display: grid;
  gap: var(--space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.connection-row {
  display: grid;
  grid-template-columns: minmax(0, clamp(14rem, 28%, 20rem)) minmax(0, 1fr);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-card);
  background: var(--color-surface);
}

.connection-summary,
.connection-access-row {
  min-width: 0;
  padding: var(--space-2) var(--space-4);
}

.connection-summary {
  position: relative;
  display: grid;
  grid-row: span 2;
  grid-template-columns: minmax(0, 1fr) auto;
  align-content: center;
  align-items: center;
  gap: var(--space-2) var(--space-3);
  border-inline-end: 1px solid var(--color-divider);
  border-start-start-radius: var(--radius-card);
  border-end-start-radius: var(--radius-card);
  transition: var(--transition-hover);
}

.connection-name {
  grid-column: 1;
  color: var(--color-heading);
  font-weight: 600;
  overflow-wrap: anywhere;
}

.connection-summary-meta {
  grid-column: 1;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
}

.connection-actions {
  grid-column: 2;
  grid-row: 1 / span 2;
  z-index: 1;
}

.connection-detail-trigger {
  position: absolute;
  inset: 0;
  padding: 0;
  border: 0;
  border-radius: inherit;
  background: transparent;
  cursor: pointer;
}

.connection-summary:has(.connection-detail-trigger:focus-visible) {
  background: var(--color-hover-background);
  box-shadow: inset 3px 0 0 var(--color-primary), inset 0 0 0 1px var(--color-hover-border);
}

.connection-detail-trigger:focus-visible {
  outline: 2px solid var(--color-primary);
  outline-offset: 1px;
}

@media (hover: hover) {
  .connection-summary:has(.connection-detail-trigger:hover) {
    background: var(--color-hover-background);
    box-shadow: inset 3px 0 0 var(--color-primary), inset 0 0 0 1px var(--color-hover-border);
  }
}

.connection-access-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, auto) auto;
  grid-template-areas: 'heading result actions';
  align-items: center;
  gap: var(--space-1) var(--space-3);
}

.connection-access-row + .connection-access-row {
  border-block-start: 1px solid var(--color-divider);
}

.connection-access-heading,
.connection-access-actions,
.connection-test-result {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.connection-access-heading {
  grid-area: heading;
}

.connection-access-heading h3 {
  margin: 0;
  color: var(--color-heading);
  font-size: var(--font-size-body);
}

.connection-access-actions {
  grid-area: actions;
  justify-self: end;
  flex-wrap: nowrap;
}

.connection-test-result {
  grid-area: result;
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
  overflow-wrap: anywhere;
}

@media (max-width: 820px) {
  .connection-row {
    grid-template-columns: minmax(0, 1fr);
  }

  .connection-summary {
    grid-row: auto;
    padding-block: var(--space-3);
    border-inline-end: 0;
    border-block-end: 1px solid var(--color-divider);
    border-start-end-radius: var(--radius-card);
    border-end-start-radius: 0;
  }
}

@media (max-width: 560px) {
  .connection-access-row {
    grid-template-columns: minmax(0, 1fr) auto;
    grid-template-areas: 'heading actions';
  }

  .connection-access-row:has(.connection-test-result) {
    /* 有结果才留下一行，手机上让操作始终跟接入名称对齐。 */
    grid-template-areas: 'heading actions' 'result result';
    padding-block-end: var(--space-3);
  }
}
</style>
