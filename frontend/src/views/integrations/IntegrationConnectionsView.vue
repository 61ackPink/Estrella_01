<script setup lang="ts">
// 管理新版第三方连接。凭据只放在当前表单内存中。
import { computed, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { getApiErrorMessage } from '@/api/error'
import type { AppStatItem } from '@/components/data-display/AppStatGroup.vue'
import type { SelectOption } from '@/components/forms/AppSelect.vue'
import { useMessage } from '@/composables/useMessage'
import {
  createIntegration, deleteIntegration, listIntegrations, readIntegration, testIntegration,
  updateIntegration, updateIntegrationCredentials, type IntegrationConnection, type IntegrationPage,
} from '@/modules/integrations/api'
import { usePermissionStore } from '@/stores/permission'
import IntegrationWarehousePanel from './IntegrationWarehousePanel.vue'

const permissions = usePermissionStore()
const message = useMessage()
const canView = computed(() => can('view'))
const page = shallowRef<IntegrationPage<IntegrationConnection> | null>(null)
const activeCount = ref<number | null>(null)
const statistics = computed<AppStatItem[]>(() => [
  { label: '连接总数', value: page.value?.count, icon: 'bi bi-link-45deg' },
  { label: '已启用', value: activeCount.value, icon: 'bi bi-check-circle', variant: 'success' },
  { label: '已停用', value: page.value && activeCount.value !== null ? page.value.count - activeCount.value : null,
    icon: 'bi bi-pause-circle', variant: 'neutral' },
])
const loading = ref(false)
const error = ref('')
const version = ref(0)
let revision = 0
const detailId = ref<number | null>(null)
const detail = shallowRef<IntegrationConnection | null>(null)
const detailError = ref('')
const detailLoading = ref(false)
const detailTab = ref('basic')
const warehouseVisited = ref(false)
const warehouseBusy = ref(false)
const warehouseTabs = computed(() => permissions.hasPermission('warehouse.catalog.view') ||
  permissions.hasPermission('warehouse.catalog.sync')
  ? [{ value: 'basic', label: '基本信息' }, { value: 'warehouse', label: '仓库' }]
  : [{ value: 'basic', label: '基本信息' }])
let detailRevision = 0
const editor = shallowRef<{ mode: 'create' | 'basic' | 'api' | 'web'; row?: IntegrationConnection } | null>(null)
const form = reactive({ name: '', is_active: true, app_key: '', app_secret: '', username: '', password: '' })
const submitting = ref(false)
const formError = ref('')
const deleting = shallowRef<IntegrationConnection | null>(null)
const deleteBusy = ref(false)
const testing = reactive(new Set<number>())

/** 每个按钮使用自己对应的新版权限。 */
function can(action: string) {
  return permissions.hasPermission(`integrations.connection.${action}`)
}

/** 按操作权限列出当前连接的菜单项，测试中仍能看到进度。 */
function connectionActions(row: IntegrationConnection): SelectOption[] {
  const actions: SelectOption[] = []
  if (can('update')) actions.push({ label: '编辑基本信息', value: 'basic' })
  if (can('credentials')) {
    actions.push({ label: '更新 API 凭据', value: 'api' }, { label: '更新网页凭据', value: 'web' })
  }
  if (can('test')) actions.push({
    label: testing.has(row.id) ? '正在测试连接' : '测试 API 连接',
    value: 'test', disabled: !row.is_active || testing.has(row.id),
  })
  if (can('delete')) actions.push({ label: '删除连接', value: 'delete' })
  return actions
}

/** 菜单操作沿用各自的表单、测试和删除确认。 */
function chooseAction(action: string, row: IntegrationConnection) {
  if (action === 'basic' || action === 'api' || action === 'web') openEditor(action, row)
  else if (action === 'test') void test(row)
  else if (action === 'delete' && can('delete')) deleting.value = row
}

/** 读齐各页的启停状态，让统计卡片显示所有连接的数量。 */
async function loadStatistics(currentPage: IntegrationPage<IntegrationConnection>, requestId: number) {
  const connections = new Map(currentPage.results.map((row) => [row.id, row.is_active]))
  try {
    for (let number = 1; number <= currentPage.total_pages; number += 1) {
      if (number === currentPage.page) continue
      const { data } = await listIntegrations(number, currentPage.page_size)
      // 如果统计过程中数据变了，就先保留占位，避免把缺失的数据算成停用。
      if (requestId !== revision || data.count !== currentPage.count) return
      for (const row of data.results) connections.set(row.id, row.is_active)
    }
    if (connections.size === currentPage.count) {
      activeCount.value = Array.from(connections.values()).filter(Boolean).length
    }
  } catch {
    // 补读失败只影响统计卡片，已读到的连接清单仍可使用。
  }
}

/** 读取连接清单，刷新或修改连接后更新统计，普通翻页沿用已有统计。 */
async function load(targetPage = page.value?.page ?? 1, refreshStatistics = true) {
  if (!canView.value) return
  const requestId = ++revision
  loading.value = true
  error.value = ''
  try {
    const { data } = await listIntegrations(targetPage)
    if (requestId !== revision) return
    if (targetPage > 1 && data.total_pages < targetPage) {
      return void load(Math.max(1, data.total_pages), refreshStatistics)
    }
    const shouldRefreshStatistics = refreshStatistics || activeCount.value === null || page.value?.count !== data.count
    page.value = data
    version.value += 1
    if (shouldRefreshStatistics) {
      activeCount.value = null
      void loadStatistics(data, requestId)
    }
  } catch (cause) {
    if (requestId === revision) error.value = getApiErrorMessage(cause)
  } finally {
    if (requestId === revision) loading.value = false
  }
}

/** 点击整条连接打开详情，下次打开时不展示上一次的资料。 */
async function openDetail(id: number) {
  if (!canView.value) return
  const requestId = ++detailRevision
  detailId.value = id
  detailTab.value = 'basic'
  warehouseVisited.value = false
  detail.value = null
  detailError.value = ''
  detailLoading.value = true
  try {
    const { data } = await readIntegration(id)
    if (requestId === detailRevision) detail.value = data
  } catch (cause) {
    if (requestId === detailRevision) detailError.value = getApiErrorMessage(cause)
  } finally {
    if (requestId === detailRevision) detailLoading.value = false
  }
}

/** 关闭详情后丢弃迟到的连接响应。 */
function closeDetail() {
  detailRevision += 1
  detailId.value = null
  detail.value = null
  warehouseBusy.value = false
}

/** 打开表单时只带入公开字段，密码和密钥从空白开始。 */
function openEditor(mode: NonNullable<typeof editor.value>['mode'], row?: IntegrationConnection) {
  if (!can(mode === 'create' ? 'create' : mode === 'basic' ? 'update' : 'credentials')) return
  Object.assign(form, { name: row?.name ?? '', is_active: row?.is_active ?? true,
    app_key: '', app_secret: '', username: '', password: '' })
  editor.value = { mode, row }
  formError.value = ''
}

/** 结束编辑时清空所有密钥和密码。 */
function closeEditor() {
  Object.assign(form, { app_key: '', app_secret: '', username: '', password: '' })
  editor.value = null
  formError.value = ''
}

/** 按当前表单只提交该入口允许修改的字段。 */
async function save() {
  const target = editor.value
  if (!target || submitting.value || !can(target.mode === 'create' ? 'create' : target.mode === 'basic' ? 'update' : 'credentials')) return
  const name = form.name.trim()
  if ((target.mode === 'create' || target.mode === 'basic') && !name) {
    formError.value = '请填写连接名称。'
    return
  }
  if ((target.mode === 'create' || target.mode === 'api') && (!form.app_key.trim() || !form.app_secret.trim())) {
    formError.value = '请填写完整的 App Key 和 App Secret。'
    return
  }
  if (target.mode === 'web' && (!form.username.trim() || !form.password)) {
    formError.value = '请填写网页用户名和密码。'
    return
  }
  formError.value = ''
  submitting.value = true
  try {
    const api = { app_key: form.app_key, app_secret: form.app_secret }
    const result = target.mode === 'create'
      ? await createIntegration(name, api)
      : target.mode === 'basic'
        ? await updateIntegration(target.row!.id, { name, is_active: form.is_active })
        : await updateIntegrationCredentials(target.row!.id, target.mode === 'api' ? { api }
          : { web: { username: form.username.trim(), password: form.password } })
    closeEditor()
    message.success(result.message)
    void load()
  } catch (cause) {
    formError.value = getApiErrorMessage(cause)
  } finally {
    submitting.value = false
  }
}

/** 同一连接测试未结束时不重复请求。新版仅测试 API 凭据。 */
async function test(row: IntegrationConnection) {
  if (!can('test') || !row.is_active || testing.has(row.id)) return
  testing.add(row.id)
  try {
    const { data, message: result } = await testIntegration(row.id)
    if (data.connected) message.success(result)
    else message.error('连接未通过测试。')
  } catch (cause) {
    message.error(getApiErrorMessage(cause))
  } finally {
    testing.delete(row.id)
  }
}

/** 用户确认后删除，失败时保留连接并显示后端提示。 */
async function confirmDelete() {
  if (!deleting.value || deleteBusy.value || !can('delete')) return
  deleteBusy.value = true
  try {
    const { message: result } = await deleteIntegration(deleting.value.id)
    deleting.value = null
    message.success(result)
    const current = page.value
    void load(current && current.results.length === 1 ? Math.max(1, current.page - 1) : current?.page)
  } catch (cause) {
    message.error(getApiErrorMessage(cause))
  } finally {
    deleteBusy.value = false
  }
}

watch(canView, (allowed) => {
  if (allowed) void load(1)
  else {
    revision += 1
    page.value = null
    activeCount.value = null
    closeDetail()
    closeEditor()
  }
}, { immediate: true })
watch(detailTab, (tab) => {
  // 首次切到仓库才查询，切回基本信息时保留正在处理的仓库操作。
  if (tab === 'warehouse') warehouseVisited.value = true
})
onBeforeUnmount(() => { revision += 1; detailRevision += 1 })
</script>

<template>
  <section class="integration-page">
    <header class="integration-toolbar">
      <AppStatGroup :items="statistics" aria-label="第三方连接统计" />
      <div class="integration-actions">
        <AppButton v-if="can('create')" @click="openEditor('create')">
          <template #icon><i class="bi bi-plus-lg" aria-hidden="true"></i></template>
          新增连接
        </AppButton>
        <AppRefreshButton label="刷新第三方连接" :loading="loading" @refresh="load()" />
      </div>
    </header>
    <AppDataRegion :loading="loading && !page" :updating="loading && !!page" :error="error"
      :empty="!page?.results.length" :content-key="version" empty-title="暂无第三方连接" @retry="load()">
      <ul class="integration-list">
        <li v-for="row in page?.results" :key="row.id" class="integration-row">
          <button type="button" class="integration-detail-trigger" aria-haspopup="dialog"
            :aria-label="`查看连接详情：${row.name}`" @click="openDetail(row.id)" />
          <div class="integration-identity">
            <strong>{{ row.name }}</strong>
            <div class="integration-meta">
              <span>{{ row.provider_code === 'yc' ? '元仓' : row.provider_code }}</span>
              <AppStatusBadge :variant="row.is_active ? 'success' : 'neutral'">{{ row.is_active ? '已启用' : '已停用' }}</AppStatusBadge>
              <span v-if="testing.has(row.id)" role="status">测试中</span>
            </div>
          </div>
          <AppSelect v-if="connectionActions(row).length" class="integration-row-actions" model-value="" variant="icon"
            :aria-label="`连接快捷操作：${row.name}`" :options="connectionActions(row)" @update:model-value="chooseAction($event, row)">
            <template #trigger><i class="bi bi-three-dots" aria-hidden="true"></i></template>
          </AppSelect>
        </li>
      </ul>
      <template #footer>
        <AppPagination v-if="page && !error" :current-page="page.page" :total-pages="page.total_pages"
          :total-items="page.count" :page-size="page.page_size" :disabled="loading" item-label="条连接"
          @change="load($event, false)" />
      </template>
    </AppDataRegion>

    <AppModal :model-value="detailId !== null" title="连接详情" size="medium" stable-body="compact" :close-disabled="warehouseBusy"
      @update:model-value="!$event && closeDetail()">
      <AppDataState v-if="detailLoading" title="正在读取连接详情" variant="loading" compact embedded />
      <AppDataState v-else-if="detailError" title="连接详情读取失败" :description="detailError"
        variant="error" action-text="重新加载" compact embedded @action="detailId !== null && openDetail(detailId)" />
      <div v-else-if="detail" class="integration-detail">
        <AppTabs v-if="warehouseTabs.length > 1" v-model="detailTab" :options="warehouseTabs"
          variant="underline" aria-label="连接详情切换" />
        <AppDetailFields v-show="detailTab === 'basic'">
          <div><dt>连接名称</dt><dd>{{ detail.name }}</dd></div>
          <div><dt>服务商</dt><dd>{{ detail.provider_code === 'yc' ? '元仓' : detail.provider_code }}</dd></div>
          <div><dt>启用状态</dt><dd>{{ detail.is_active ? '已启用' : '已停用' }}</dd></div>
        </AppDetailFields>
        <IntegrationWarehousePanel v-if="warehouseVisited && warehouseTabs.length > 1" v-show="detailTab === 'warehouse'"
          :key="detail.id" :connection-id="detail.id" @busy-change="warehouseBusy = $event" />
      </div>
    </AppModal>

    <AppModal :model-value="!!editor" :title="editor?.mode === 'create' ? '新增元仓连接' : editor?.mode === 'basic'
      ? '编辑基本信息' : editor?.mode === 'api' ? '更新 API 凭据' : '更新网页凭据'"
      size="medium" :initial-focus="editor?.mode === 'web' ? '#integration-user'
        : editor?.mode === 'api' ? '#integration-key' : '#integration-name'"
      :close-disabled="submitting" @update:model-value="!$event && closeEditor()">
      <form id="integration-editor" class="app-entity-form" autocomplete="off" @submit.prevent="save">
        <AppFormField v-if="editor?.mode === 'create' || editor?.mode === 'basic'" label="连接名称" control-id="integration-name" required>
          <input id="integration-name" v-model="form.name" class="app-field-control" maxlength="100" required />
        </AppFormField>
        <AppFormField v-if="editor?.mode === 'basic'" label="启用状态" control-id="integration-active">
          <div class="app-switch-row">
            <span>{{ form.is_active ? '已启用' : '已停用' }}</span>
            <button id="integration-active" type="button" role="switch" aria-label="启用连接"
              :aria-checked="form.is_active" :class="{ 'is-on': form.is_active }"
              @click="form.is_active = !form.is_active"><span></span></button>
          </div>
        </AppFormField>
        <template v-if="editor?.mode === 'create' || editor?.mode === 'api'">
          <AppFormField label="App Key" control-id="integration-key" required>
            <input id="integration-key" v-model="form.app_key" class="app-field-control" type="password" autocomplete="new-password" required />
          </AppFormField>
          <AppFormField label="App Secret" control-id="integration-secret" required>
            <input id="integration-secret" v-model="form.app_secret" class="app-field-control" type="password" autocomplete="new-password" required />
          </AppFormField>
        </template>
        <p v-if="formError" class="integration-form-error" role="alert">{{ formError }}</p>
        <template v-else-if="editor?.mode === 'web'">
          <AppFormField label="网页用户名" control-id="integration-user" required>
            <input id="integration-user" v-model="form.username" class="app-field-control" autocomplete="off" required />
          </AppFormField>
          <AppFormField label="网页密码" control-id="integration-password" required>
            <input id="integration-password" v-model="form.password" class="app-field-control" type="password" autocomplete="new-password" required />
          </AppFormField>
        </template>
      </form>
      <template #footer>
        <AppButton variant="secondary" :disabled="submitting" @click="closeEditor">取消</AppButton>
        <AppButton type="submit" form="integration-editor" :loading="submitting">保存</AppButton>
      </template>
    </AppModal>
    <AppConfirmModal :model-value="!!deleting" title="删除连接" heading="确定删除这条连接？"
      :description="deleting?.name" variant="danger" confirm-text="删除" :loading="deleteBusy"
      @update:model-value="!$event && !deleteBusy && (deleting = null)" @confirm="confirmDelete" />
  </section>
</template>

<style scoped>
.integration-page { display: flex; min-width: 0; min-height: var(--admin-page-min-height); flex-direction: column; gap: var(--space-4); }
.integration-toolbar, .integration-actions, .integration-meta { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-2); }
.integration-toolbar { justify-content: space-between; }
.integration-list { display: grid; gap: var(--space-3); padding: 0; margin: 0; list-style: none; }
.integration-row { position: relative; display: grid; grid-template-columns: minmax(0, 1fr) auto;
  align-items: center; gap: var(--space-3); padding: var(--space-3) var(--space-4);
  background: var(--color-surface); border: 1px solid var(--color-divider); border-radius: var(--radius-control);
  transition: var(--transition-hover); }
.integration-identity { min-width: 0; overflow-wrap: anywhere; }
.integration-identity strong { display: block; margin-block-end: var(--space-1); }
.integration-meta { color: var(--color-text-secondary); font-size: var(--font-size-secondary); }
.integration-row-actions { position: relative; }
.integration-detail-trigger { position: absolute; inset: 0; border: 0; border-radius: inherit; background: transparent; cursor: pointer; }
.integration-row:has(.integration-detail-trigger:focus-visible) {
  background: var(--color-hover-background);
  box-shadow: inset 3px 0 0 var(--color-primary), inset 0 0 0 1px var(--color-hover-border);
}
.integration-detail { display: grid; align-content: start; gap: var(--space-4); min-width: 0; }
.integration-form-error { margin: 0; color: var(--color-danger); }
@media (hover: hover) {
  .integration-row:has(.integration-detail-trigger:hover) {
    background: var(--color-hover-background);
    box-shadow: inset 3px 0 0 var(--color-primary), inset 0 0 0 1px var(--color-hover-border);
  }
}
@media (max-width: 820px) {
  .integration-toolbar { align-items: stretch; flex-direction: column; gap: var(--space-3); }
  .integration-actions { justify-content: flex-end; }
}
</style>
