<script setup lang="ts">
// 同一菜单下保留旧连接管理，用各自的数据和权限打开对应页面。
import { computed, ref } from 'vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import { usePermissionStore } from '@/stores/permission'
import IntegrationConnectionsView from './IntegrationConnectionsView.vue'
import OverseasWarehouseConfigurationView from './OverseasWarehouseConfigurationView.vue'

const permissions = usePermissionStore()
const current = computed(() => permissions.hasPermission('integrations.connection.view'))
const legacy = computed(() => permissions.hasPermission('overseas_warehouse.view'))
const selected = ref('current')
const tabs = [{ value: 'current', label: '第三方连接' }, { value: 'legacy', label: '旧版连接' }]
</script>

<template>
  <div class="warehouse-workspace">
    <AppTabs v-if="current && legacy" v-model="selected" :options="tabs" variant="underline" aria-label="连接版本" />
    <IntegrationConnectionsView v-if="current && (!legacy || selected === 'current')" />
    <OverseasWarehouseConfigurationView v-else-if="legacy" />
  </div>
</template>

<style scoped>
.warehouse-workspace { display: grid; gap: var(--space-4); }
</style>
