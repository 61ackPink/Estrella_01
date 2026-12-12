<script setup lang="ts">
import { computed } from 'vue'
import AppDataState from '@/components/data-display/AppDataState.vue'
import { usePermissionStore } from '@/stores/permission'
import IntegrationStockView from './IntegrationStockView.vue'

const permissions = usePermissionStore()
const currentAllowed = computed(() => ['inventory.view', 'integrations.connection.view', 'warehouse.catalog.view']
  .every((code) => permissions.hasPermission(code)))
</script>

<template>
  <section class="inventory-workspace">
    <IntegrationStockView v-if="currentAllowed" />
    <AppDataState v-else title="无法读取新版库存" variant="error" embedded
      description="请联系管理员授予库存查看、第三方连接查看和仓库清单查看权限。" />
  </section>
</template>

<style scoped>
.inventory-workspace { display: grid; gap: var(--space-4); }
</style>
