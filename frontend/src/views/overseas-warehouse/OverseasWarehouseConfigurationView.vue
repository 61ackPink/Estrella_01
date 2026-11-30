<script setup lang="ts">
// 这个页面负责：分页查看海外仓连接，显示连接的启用状态和凭据配置状态。

import { onMounted, ref, shallowRef } from 'vue'

import { getApiErrorMessage, getApiErrorStatus } from '@/api/error'
import AppRefreshButton from '@/components/actions/AppRefreshButton.vue'
import AppDataRegion from '@/components/data-display/AppDataRegion.vue'
import AppPagination from '@/components/data-display/AppPagination.vue'
import AppStatusBadge from '@/components/data-display/AppStatusBadge.vue'
import AppResponsiveFilterBar from '@/components/layout/AppResponsiveFilterBar.vue'
import { useMessage } from '@/composables/useMessage'
import { getOverseasWarehouseConnectionList } from '@/modules/overseas-warehouse/api'
import type { OverseasWarehouseConnectionListData } from '@/modules/overseas-warehouse/types'

const pageSize = 20
const pageData = shallowRef<OverseasWarehouseConnectionListData | null>(null)
const isLoading = ref(true)
const isUpdating = ref(false)
const loadError = ref('')
const message = useMessage()

// ============ 获取连接列表 ============
/**
 * 读取指定页，默认刷新当前页。翻页成功后再更新页码，避免失败时页码和列表对不上。
 */
async function loadConnections(page = pageData.value?.page ?? 1) {
  if (isUpdating.value) return

  isUpdating.value = true
  isLoading.value = pageData.value === null
  loadError.value = ''

  try {
    const response = await getOverseasWarehouseConnectionList({ page, page_size: pageSize })
    pageData.value = response.data
  } catch (error) {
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
    isLoading.value = false
    isUpdating.value = false
  }
}

onMounted(loadConnections)
</script>

<template>
  <section class="connection-page">
    <AppResponsiveFilterBar class="connection-toolbar" :mobile-filters="false">
      <template #tools>
        <AppRefreshButton
          label="刷新海外仓连接"
          :disabled="isLoading"
          @refresh="loadConnections()"
        />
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
