<script setup lang="ts">
// 这个页面负责：查看、新增、编辑和测试海外仓连接。

import { computed, onMounted, reactive, ref, shallowRef } from 'vue'

import { getApiErrorMessage, getApiErrorStatus, getApiFieldErrors } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppIconButton from '@/components/actions/AppIconButton.vue'
import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppFormField from '@/components/forms/AppFormField.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import AppResponsiveFilterBar from '@/components/layout/AppResponsiveFilterBar.vue'
import AppConfirmModal from '@/components/overlays/AppConfirmModal.vue'
import AppModal from '@/components/overlays/AppModal.vue'
import { useFormModalGuard } from '@/composables/useFormModalGuard'
import { useMessage } from '@/composables/useMessage'
import {
  createOverseasWarehouseConnection,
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

const pageSize = 20
const pageData = shallowRef<OverseasWarehouseConnectionListData | null>(null)
const isLoading = ref(true)
const isUpdating = ref(false)
const loadError = ref('')
const message = useMessage()
let latestRequestId = 0

type ConnectionTestState =
  | { status: 'testing' }
  | { status: 'success'; testedAt: string }
  | { status: 'failed'; message: string }

// 测试接口没有保存历史状态。结果只跟随当前页面里的连接编号。
const connectionTests = reactive<Partial<Record<number, ConnectionTestState>>>({})
const visibleConnections = computed(() =>
  (pageData.value?.results ?? []).map((connection) => ({
    connection,
    test: connectionTests[connection.id],
  })),
)
const testTimeFormatter = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai',
  dateStyle: 'short',
  timeStyle: 'medium',
})

const permissionStore = usePermissionStore()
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
async function loadConnections(page = pageData.value?.page ?? 1, afterSave = false) {
  if (isUpdating.value && !afterSave) return

  // 保存后发出的刷新要盖过旧请求，否则慢一点返回的旧数据可能把新结果覆盖掉。
  const requestId = ++latestRequestId
  isUpdating.value = true
  isLoading.value = pageData.value === null
  loadError.value = ''

  try {
    const response = await getOverseasWarehouseConnectionList({ page, page_size: pageSize })
    if (requestId !== latestRequestId) return
    pageData.value = response.data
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
  if (connection && connectionTests[connection.id]?.status === 'testing') return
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
    // 编辑后旧结果可能对应旧凭据或状态，提醒用户按新配置重新测试。
    if (target) delete connectionTests[target.id]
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

// ============ 测试已保存的海外仓连接 ============
/** 按项目业务时区显示后端返回的测试时间。 */
function formatTestTime(testedAt: string) {
  const time = new Date(testedAt)
  return Number.isNaN(time.getTime()) ? testedAt : testTimeFormatter.format(time)
}

/** 只提交已保存的连接编号，按本次响应更新对应行。 */
async function runConnectionTest(connection: OverseasWarehouseConnection) {
  if (!canManageConnections.value || connectionTests[connection.id]?.status === 'testing') return
  if (!connection.is_active) {
    message.warning('请先启用这条海外仓连接。')
    return
  }

  // 一开始就替换旧结果，避免重新测试期间仍把上次成功当成本次结果。
  connectionTests[connection.id] = { status: 'testing' }
  try {
    const response = await testOverseasWarehouseConnection(connection.id)
    connectionTests[connection.id] = { status: 'success', testedAt: response.data.tested_at }
  } catch (error) {
    connectionTests[connection.id] = { status: 'failed', message: getApiErrorMessage(error) }
  }
}

onMounted(loadConnections)
</script>

<template>
  <section class="connection-page">
    <AppResponsiveFilterBar class="connection-toolbar" :mobile-filters="false">
      <template #tools>
        <div class="connection-tools">
          <AppButton v-if="canManageConnections" @click="openConnectionForm()">
            <template #icon><i class="bi bi-plus-lg" aria-hidden="true"></i></template>
            新增连接
          </AppButton>
          <AppRefreshButton
            label="刷新海外仓连接"
            :disabled="isLoading"
            @refresh="loadConnections()"
          />
        </div>
      </template>
    </AppResponsiveFilterBar>

    <AppDataRegion
      :loading="isLoading"
      :updating="isUpdating"
      :error="loadError"
      :empty="!pageData?.results.length"
      :content-key="pageData?.page ?? 1"
      aria-label="海外仓连接列表"
      loading-title="正在加载海外仓连接"
      error-title="海外仓连接加载失败"
      empty-title="暂无海外仓连接"
      @retry="loadConnections()"
    >
      <ul class="connection-list">
        <li
          v-for="{ connection, test } in visibleConnections"
          :key="connection.id"
          class="connection-row"
          :class="{ 'has-actions': canManageConnections }"
        >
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
            <span class="field-label">凭据状态</span>
            <AppStatusBadge :variant="connection.credentials_configured ? 'info' : 'warning'">
              {{ connection.credentials_configured ? '已配置' : '未配置' }}
            </AppStatusBadge>
          </div>
          <div v-if="canManageConnections" class="connection-actions">
            <AppIconButton
              :label="`编辑连接：${connection.name}`"
              :disabled="test?.status === 'testing'"
              @click="openConnectionForm(connection)"
            >
              <i class="bi bi-pencil" aria-hidden="true"></i>
            </AppIconButton>
            <AppIconButton
              :label="`测试连接：${connection.name}`"
              :title="connection.is_active ? '测试连接' : '请先启用这条海外仓连接'"
              :aria-disabled="!connection.is_active || undefined"
              :loading="test?.status === 'testing'"
              @click="runConnectionTest(connection)"
            >
              <i class="bi bi-plug" aria-hidden="true"></i>
            </AppIconButton>
          </div>
          <div
            v-if="canManageConnections"
            class="connection-test-feedback"
            role="status"
            :aria-label="`连接测试结果：${connection.name}`"
          >
            <span v-if="test?.status === 'testing'">测试中…</span>
            <template v-else-if="test?.status === 'success'">
              <AppStatusBadge variant="success" compact>测试成功</AppStatusBadge>
              <time :datetime="test.testedAt">
                {{ formatTestTime(test.testedAt) }}
              </time>
            </template>
            <template v-else-if="test?.status === 'failed'">
              <AppStatusBadge variant="danger" compact>测试失败</AppStatusBadge>
              <span>{{ test.message }}</span>
            </template>
          </div>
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
  margin-bottom: var(--space-5);
}

.connection-tools {
  display: flex;
  align-items: center;
  gap: var(--space-2);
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
  grid-template-columns: repeat(4, minmax(0, 1fr));
  align-items: center;
  gap: var(--space-4);
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-control);
  background: var(--color-surface);
}

.connection-row.has-actions {
  grid-template-columns: repeat(4, minmax(0, 1fr)) auto;
}

.connection-actions {
  display: flex;
  justify-self: end;
}

.connection-test-feedback {
  display: flex;
  grid-column: 1 / -1;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2);
  color: var(--color-text-secondary);
  font-size: var(--font-size-secondary);
  overflow-wrap: anywhere;
}

.connection-test-feedback:empty {
  position: absolute;
}

.connection-name {
  min-width: 0;
  color: var(--color-heading);
  font-weight: 600;
  overflow-wrap: anywhere;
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
      'provider credentials';
    gap: var(--space-2) var(--space-3);
    padding: var(--space-3);
  }

  .connection-row.has-actions {
    grid-template-columns: minmax(0, 1fr) auto auto;
    grid-template-areas:
      'name active actions'
      'provider credentials credentials';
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

  .connection-active,
  .connection-credentials {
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
