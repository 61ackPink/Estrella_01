<script setup lang="ts">
// 这个页面负责：分页查看海外仓连接，并让有管理权限的用户新增连接。

import { computed, onMounted, reactive, ref, shallowRef } from 'vue'

import { getApiErrorMessage, getApiErrorStatus, getApiFieldErrors } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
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
} from '@/modules/overseas-warehouse/api'
import type { OverseasWarehouseConnectionListData } from '@/modules/overseas-warehouse/types'
import { usePermissionStore } from '@/stores/permission'

const pageSize = 20
const pageData = shallowRef<OverseasWarehouseConnectionListData | null>(null)
const isLoading = ref(true)
const isUpdating = ref(false)
const loadError = ref('')
const message = useMessage()
let latestRequestId = 0

const permissionStore = usePermissionStore()
const canCreate = computed(() =>
  permissionStore.hasPermission('overseas_warehouse.manage_connections'),
)
const providerOptions = [{ label: '元仓', value: 'yc' }]
const credentialFields = [
  { key: 'app_key', label: 'App Key' },
  { key: 'app_secret', label: 'App Secret' },
] as const
const createFields = ['name', 'provider_code', 'app_key', 'app_secret', 'is_active'] as const
const form = reactive({ name: '', app_key: '', app_secret: '', is_active: true })
const formErrors = ref<Partial<Record<(typeof createFields)[number], string>>>({})
const createFormElement = ref<HTMLFormElement | null>(null)
const isCreateOpen = ref(false)
const isCreating = ref(false)
const {
  isDiscardOpen,
  captureInitialState,
  requestClose,
  handleModelUpdate,
  discardChanges,
  closeAfterSave,
  focusFirstInvalidField,
} = useFormModalGuard({
  isOpen: isCreateOpen,
  isSubmitting: isCreating,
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
async function loadConnections(page = pageData.value?.page ?? 1, afterCreate = false) {
  if (isUpdating.value && !afterCreate) return

  // 新增后发出的刷新要盖过旧请求，否则慢一点返回的旧数据可能把新结果覆盖掉。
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

// ============ 新增海外仓连接 ============
/** 清空表单和错误，避免下次打开时带出上一轮填写的凭据。 */
function resetCreateForm() {
  Object.assign(form, { name: '', app_key: '', app_secret: '', is_active: true })
  formErrors.value = {}
}

/** 有管理权限才打开新增弹窗，每次都从空表单开始。 */
function openCreate() {
  if (!canCreate.value) return
  resetCreateForm()
  captureInitialState()
  isCreateOpen.value = true
}

/** 用户确认放弃后立即清掉输入，再关闭弹窗。 */
function discardCreateForm() {
  resetCreateForm()
  discardChanges()
}

/** 切换新连接的启用状态，并清掉这个字段上一次的错误。 */
function toggleCreateActive() {
  form.is_active = !form.is_active
  delete formErrors.value.is_active
}

/** 检查必填项并提交。后端保存成功后才清空表单并刷新列表。 */
async function submitCreate() {
  if (!canCreate.value || !isCreateOpen.value || isCreating.value || isDiscardOpen.value) return

  formErrors.value = {}
  const name = form.name.trim()
  if (!name) formErrors.value.name = '请填写连接名称。'
  for (const field of credentialFields) {
    if (!form[field.key].trim()) formErrors.value[field.key] = `请填写 ${field.label}。`
  }
  if (Object.keys(formErrors.value).length) {
    await focusFirstInvalidField(createFormElement.value)
    return
  }

  isCreating.value = true
  try {
    const response = await createOverseasWarehouseConnection({
      name,
      provider_code: 'yc',
      // 只用去空格后的值判断是否为空，凭据提交时保留供应商签发的原样。
      app_key: form.app_key,
      app_secret: form.app_secret,
      is_active: form.is_active,
    })
    resetCreateForm()
    closeAfterSave()
    message.success(response.message)
    void loadConnections(undefined, true)
  } catch (error) {
    const errors = getApiFieldErrors(error)
    for (const field of createFields) {
      if (errors[field]) formErrors.value[field] = errors[field]
    }
    if (Object.keys(formErrors.value).length) {
      isCreating.value = false
      await focusFirstInvalidField(createFormElement.value)
    } else {
      message.error(getApiErrorMessage(error))
    }
  } finally {
    isCreating.value = false
  }
}

onMounted(loadConnections)
</script>

<template>
  <section class="connection-page">
    <AppResponsiveFilterBar class="connection-toolbar" :mobile-filters="false">
      <template #tools>
        <div class="connection-tools">
          <AppButton v-if="canCreate" @click="openCreate">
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
        <li v-for="connection in pageData?.results" :key="connection.id" class="connection-row">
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
      :model-value="isCreateOpen"
      title="新增海外仓连接"
      size="medium"
      initial-focus="#warehouse-connection-name"
      :close-disabled="isCreating"
      :suspended="isDiscardOpen"
      @update:model-value="handleModelUpdate"
    >
      <form
        id="warehouse-connection-create-form"
        ref="createFormElement"
        class="app-entity-form"
        autocomplete="off"
        novalidate
        @submit.prevent="submitCreate"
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
            :disabled="isCreating"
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
            :disabled="isCreating"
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
            :disabled="isCreating"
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
              :disabled="isCreating"
              @click="toggleCreateActive"
            >
              <span></span>
            </button>
          </div>
        </AppFormField>
      </form>
      <template #footer>
        <AppButton variant="secondary" :disabled="isCreating" @click="requestClose">取消</AppButton>
        <AppButton
          type="submit"
          form="warehouse-connection-create-form"
          :loading="isCreating"
          loading-text="正在保存"
          >保存连接</AppButton
        >
      </template>
    </AppModal>

    <AppConfirmModal
      v-model="isDiscardOpen"
      title="放弃新增连接"
      heading="确定关闭连接表单？"
      description="当前填写的内容还没有保存，关闭后将清空表单。"
      variant="warning"
      confirm-text="放弃新增"
      cancel-text="继续填写"
      handoff
      keep-mounted
      @confirm="discardCreateForm"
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
