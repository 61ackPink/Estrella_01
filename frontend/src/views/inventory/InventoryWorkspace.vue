<script setup lang="ts">
// 新版库存和旧版商品详情继续走各自连接，避免误用另一套 ID。
import { computed, ref } from 'vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import AppTabs from '@/components/navigation/AppTabs.vue'
import { usePermissionStore } from '@/stores/permission'
import IntegrationStockView from './IntegrationStockView.vue'
import InventoryQueryView from './InventoryQueryView.vue'

const tab = ref('current')
const permissions = usePermissionStore()
const currentAllowed = computed(() => ['inventory.view', 'integrations.connection.view', 'warehouse.catalog.view']
  .every((code) => permissions.hasPermission(code)))
const tabs = [{ value: 'current', label: '实时库存' }, { value: 'legacy', label: '旧版库存' }]
</script>

<template>
  <section class="inventory-workspace">
    <AppTabs v-model="tab" :options="tabs" variant="underline" aria-label="库存版本" />
    <InventoryQueryView v-if="tab === 'legacy'" />
    <IntegrationStockView v-else-if="currentAllowed" />
    <AppDataState v-else title="无法读取新版库存" variant="error" embedded
      description="请联系管理员授予库存查看、第三方连接查看和仓库清单查看权限。" />
  </section>
</template>

<style scoped>
.inventory-workspace { display: grid; gap: var(--space-4); }
</style>
