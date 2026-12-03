<script setup lang="ts">
// 库存查询和组合查询使用同一套账号与仓库下拉。

import AppFilterField from '@/components/forms/AppFilterField.vue'
import AppSelect from '@/components/forms/AppSelect.vue'

type InventoryFilterOption = { value: string; label: string }

defineProps<{
  connectionId: number | null
  warehouseCode: string
  connectionOptions: InventoryFilterOption[]
  warehouseOptions: InventoryFilterOption[]
}>()

const emit = defineEmits<{
  'change-connection': [value: string]
  'change-warehouse': [value: string]
}>()
</script>

<template>
  <AppFilterField label="库存账号">
    <AppSelect class="inventory-account-filter" :model-value="connectionId === null ? '' : String(connectionId)"
      :options="connectionOptions" :disabled="!connectionOptions.length" placeholder="选择库存账号" aria-label="库存账号"
      @update:model-value="emit('change-connection', $event)" />
  </AppFilterField>
  <AppFilterField label="仓库">
    <AppSelect class="inventory-warehouse-filter" :model-value="warehouseCode" :options="warehouseOptions"
      :disabled="!warehouseOptions.length" placeholder="选择仓库" aria-label="选择库存仓库"
      @update:model-value="emit('change-warehouse', $event)" />
  </AppFilterField>
</template>

<style scoped>
.inventory-account-filter {
  width: 180px;
}

.inventory-warehouse-filter {
  width: 220px;
}

@media (min-width: 821px) and (max-width: 1150px) {
  .inventory-account-filter,
  .inventory-warehouse-filter {
    width: 124px;
    min-width: 0;
  }
}

@media (min-width: 821px) and (max-width: 960px) {
  .inventory-account-filter {
    width: 104px;
  }

  .inventory-warehouse-filter {
    width: 116px;
  }
}

@media (max-width: 820px) {
  .inventory-account-filter,
  .inventory-warehouse-filter {
    width: 100%;
    min-width: 0;
  }
}
</style>
