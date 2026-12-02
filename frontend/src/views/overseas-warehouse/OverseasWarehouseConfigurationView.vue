<script setup lang="ts">
// 这个页面负责：查看、新增、编辑、测试和删除海外仓连接。

import { computed, onMounted, reactive, ref, shallowRef } from 'vue'

import { getApiErrorMessage, getApiErrorStatus, getApiFieldErrors } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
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
const testingConnections = new Set<number>()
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
const isFormOpen = ref(false)
const isSaving = ref(false)
const deleteTarget = shallowRef<OverseasWarehouseConnection | null>(null)
const isDeleteOpen = ref(false)
const isDeleting = ref(false)
const detailConnectionId = ref<number | null>(null)
const isDetailOpen = ref(false)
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

/** 打开连接表单。编辑时只带入名称和状态，凭据框一直从空白开始。 */
function openConnectionForm(connection: OverseasWarehouseConnection | null = null) {
  if (!canManageConnections.value || isFormOpen.value || isSaving.value) return
  if (connection && testingConnections.has(connection.id)) {
    message.info('这条连接正在测试，请结束后再编辑。')
    return
  }
  resetConnectionForm()
  editTarget.value = connection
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
  if (!name) formErrors.value.name = '请填写连接名称。'
  const replacingCredentials = Boolean(form.app_key.trim() || form.app_secret.trim())
  if (!target || replacingCredentials) {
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
    // PATCH 只提交实际修改的字段。凭据两项留空时省略它们，后端就会保留原值。
    if (name !== target.name) changes.name = name
    if (form.is_active !== target.is_active) changes.is_active = form.is_active
    if (replacingCredentials) {
      changes.app_key = form.app_key
      changes.app_secret = form.app_secret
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
/** 整理当前行的菜单选项。停用连接保留测试入口，用消息解释为什么不能执行。 */
function getConnectionActions(connection: OverseasWarehouseConnection) {
  return [
    { label: '编辑连接', value: 'edit' },
    { label: '测试连接', value: 'test', unavailable: !connection.is_active },
    { label: '删除连接', value: 'delete' },
  ]
}

/** 根据三点菜单选项打开对应操作。 */
function handleConnectionAction(action: string | number, connection: OverseasWarehouseConnection) {
  if (action === 'edit') openConnectionForm(connection)
  if (action === 'test') void runConnectionTest(connection)
  if (action === 'delete') openDeleteConfirmation(connection)
}

/** 点击连接行时打开详情，只让有查看权限的账号进入。 */
function openConnectionDetail(connectionId: number) {
  if (!canViewConnections.value) return
  detailConnectionId.value = connectionId
  isDetailOpen.value = true
}

/** 显示刚保存的状态，再从后端刷新，避免旧列表请求覆盖这次结果。 */
function updateWebAccountStatus(connectionId: number, configured: boolean) {
  if (pageData.value) {
    pageData.value = {
      ...pageData.value,
      results: pageData.value.results.map((item) => item.id === connectionId
        ? { ...item, web_account_configured: configured }
        : item),
    }
  }
  void loadConnections(undefined, true)
}

// ============ 测试已保存的海外仓连接 ============
/** 按项目业务时区显示后端返回的测试时间。 */
function formatTestTime(testedAt: string) {
  const time = new Date(testedAt)
  return Number.isNaN(time.getTime()) ? testedAt : testTimeFormatter.format(time)
}

/** 测试已保存的连接，用两次全站消息分别提示开始和结果。 */
async function runConnectionTest(connection: OverseasWarehouseConnection) {
  if (!canManageConnections.value || testingConnections.has(connection.id)) return
  if (!connection.is_active) {
    message.warning('请先启用这条海外仓连接。')
    return
  }

  testingConnections.add(connection.id)
  message.info(`${connection.name} 开始测试`)
  try {
    const response = await testOverseasWarehouseConnection(connection.id)
    message.success(`${connection.name} 测试成功 · ${formatTestTime(response.data.tested_at)}`)
  } catch (error) {
    message.error(`${connection.name} 测试失败：${getApiErrorMessage(error)}`)
  } finally {
    testingConnections.delete(connection.id)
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
          :class="{ 'has-actions': canManageConnections }"
        >
          <!-- 用一个铺满行的原生按钮打开详情，让三点菜单保留自己的焦点和点击行为。 -->
          <button
            v-if="canViewConnections"
            type="button"
            class="connection-detail-trigger"
            aria-haspopup="dialog"
            :aria-label="`查看连接详情：${connection.name}`"
            @click="openConnectionDetail(connection.id)"
          ></button>
          <strong class="connection-name">{{ connection.name }}</strong>
          <div class="connection-provider">
            <span class="field-label">服务商</span>
            <span>{{ connection.provider_code === 'yc' ? '元仓' : connection.provider_code }}</span>
          </div>
          <div class="connection-active">
            <span class="field-label">启用状态</span>
            <AppStatusBadge :variant="connection.is_active ? 'success' : 'neutral'">
              {{ connection.is_active ? '已启用' : '已停用' }}
            </AppStatusBadge>
          </div>
          <div class="connection-credentials">
            <span class="field-label">开放平台 API</span>
            <AppStatusBadge :variant="connection.credentials_configured ? 'info' : 'warning'">
              {{ connection.credentials_configured ? '已配置' : '未配置' }}
            </AppStatusBadge>
          </div>
          <div class="connection-web-account">
            <span class="field-label">网页采集</span>
            <AppStatusBadge :variant="connection.web_account_configured ? 'info' : 'warning'">
              {{ connection.web_account_configured ? '已配置' : '未配置' }}
            </AppStatusBadge>
          </div>
          <AppSelect
            v-if="canManageConnections"
            class="connection-actions"
            model-value=""
            variant="icon"
            :aria-label="`连接快捷操作：${connection.name}`"
            :options="getConnectionActions(connection)"
            @update:model-value="handleConnectionAction($event, connection)"
          >
            <template #trigger>
              <i class="bi bi-three-dots" aria-hidden="true"></i>
            </template>
          </AppSelect>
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
      :title="editTarget ? '编辑海外仓连接' : '新增海外仓连接'"
      size="medium"
      initial-focus="#warehouse-connection-name"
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
            :disabled="isSaving || Boolean(editTarget)"
            :class="{ 'is-error': invalid }"
            :aria-invalid="invalid"
            :aria-describedby="describedBy"
          />
        </AppFormField>

        <AppFormField
          v-for="field in credentialFields"
          :key="field.key"
          v-slot="{ invalid, describedBy }"
          :control-id="`warehouse-connection-${field.key}`"
          :label="field.label"
          :required="!editTarget"
          :helper="
            editTarget && field.key === 'app_key'
              ? '两项留空会保留原凭据。需要更换时请填写两项。'
              : undefined
          "
          :error="formErrors[field.key]"
        >
          <input
            :id="`warehouse-connection-${field.key}`"
            v-model="form[field.key]"
            class="app-field-control"
            type="password"
            autocomplete="new-password"
            maxlength="1024"
            :required="!editTarget"
            :disabled="isSaving"
            :class="{ 'is-error': invalid }"
            :aria-invalid="invalid"
            :aria-describedby="describedBy"
            @input="delete formErrors[field.key]"
          />
        </AppFormField>

        <AppFormField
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
          >保存连接</AppButton
        >
      </template>
    </AppModal>

    <OverseasWarehouseConnectionDetail
      v-if="detailConnectionId !== null"
      :model-value="isDetailOpen && canViewConnections"
      :connection-id="detailConnectionId"
      :can-manage="canManageConnections"
      @update:model-value="isDetailOpen = $event"
      @web-account-saved="updateWebAccountStatus"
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
  position: relative;
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  align-items: center;
  gap: var(--space-4);
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  transition: var(--transition-hover);
}

.connection-row.has-actions {
  grid-template-columns: repeat(5, minmax(0, 1fr)) auto;
}

.connection-actions {
  /* 三点菜单盖在整行按钮上方，点击菜单时只执行快捷操作。 */
  z-index: 1;
  justify-self: end;
}

.connection-name {
  min-width: 0;
  color: var(--color-heading);
  font-weight: 600;
  overflow-wrap: anywhere;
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

.connection-row:has(.connection-detail-trigger:focus-visible) {
  background: var(--color-hover-background);
  box-shadow: inset 3px 0 0 var(--color-primary), inset 0 0 0 1px var(--color-hover-border);
}

.connection-detail-trigger:focus-visible {
  outline: 2px solid var(--color-primary);
  outline-offset: 1px;
}

@media (hover: hover) {
  .connection-row:has(.connection-detail-trigger:hover) {
    background: var(--color-hover-background);
    box-shadow: inset 3px 0 0 var(--color-primary), inset 0 0 0 1px var(--color-hover-border);
  }
}

.field-label {
  display: block;
  margin-bottom: var(--space-1);
  color: var(--list-label-color);
  font-size: var(--font-size-caption);
}

@media (max-width: 640px) {
  .connection-row {
    grid-template-columns: minmax(0, 1fr) auto;
    grid-template-areas:
      'name active'
      'provider provider'
      'credentials web';
    gap: var(--space-2) var(--space-3);
    padding: var(--space-3);
  }

  .connection-row.has-actions {
    grid-template-columns: minmax(0, 1fr) auto auto;
    grid-template-areas:
      'name active actions'
      'provider provider provider'
      'credentials web web';
  }

  .connection-actions {
    grid-area: actions;
  }

  .connection-name {
    grid-area: name;
  }
  .connection-provider {
    grid-area: provider;
  }
  .connection-active {
    grid-area: active;
  }
  .connection-credentials {
    grid-area: credentials;
  }
  .connection-web-account {
    grid-area: web;
    justify-self: end;
  }

  .connection-active {
    justify-self: end;
  }

  .field-label {
    display: inline;
    margin-inline-end: var(--space-2);
  }

  .connection-active .field-label {
    display: none;
  }
}
</style>
