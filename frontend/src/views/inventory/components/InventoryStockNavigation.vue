<script setup lang="ts">
// 按服务商和站点加载下一层仓库选项。
import { computed, onMounted, ref } from 'vue'

import { getApiErrorMessage, getApiErrorStatus } from '@/api/error'
import AppButton from '@/components/actions/AppButton.vue'
import AppSelect from '@/components/forms/AppSelect.vue'
import { getInventoryStockNavigation } from '@/modules/inventory/api'
import type { InventoryNavigationOption } from '@/modules/inventory/types'

const props = defineProps<{ sourceId: string }>()
const emit = defineEmits<{
  'update:sourceId': [value: string]
  'update:loading': [value: boolean]
}>()

const providerId = ref('')
const siteId = ref('')
const providers = ref<InventoryNavigationOption[]>([])
const sites = ref<InventoryNavigationOption[]>([])
const warehouses = ref<InventoryNavigationOption[]>([])
const unboundCount = ref(0)
const loading = ref(false)
const error = ref('')
const scopeChanged = ref(false)
let requestVersion = 0

const levels = computed(() => [
  {
    id: 'provider',
    label: '服务商',
    value: providerId.value,
    options: options(providers.value),
    loading: loading.value && !providerId.value && !providers.value.length,
    placeholder: '选择服务商',
    choose: changeProvider,
  },
  {
    id: 'site',
    label: '站点',
    value: siteId.value,
    options: options(sites.value),
    loading: loading.value && Boolean(providerId.value) && !siteId.value,
    placeholder: providerId.value ? '选择站点' : '先选服务商',
    choose: changeSite,
  },
  {
    id: 'warehouse',
    label: '仓库',
    value: props.sourceId,
    options: options(warehouses.value),
    loading: loading.value && Boolean(siteId.value),
    placeholder: siteId.value ? '选择仓库' : '先选站点',
    choose: chooseWarehouse,
  },
])

function options(items: InventoryNavigationOption[]) {
  return items.map(({ id, name }) => ({ value: String(id), label: name }))
}

// ============ 逐级加载选项 ============
async function loadOptions() {
  const version = ++requestVersion
  loading.value = true
  emit('update:loading', true)
  error.value = ''
  scopeChanged.value = false
  try {
    const provider = Number(providerId.value)
    const site = Number(siteId.value)
    const { data } = await getInventoryStockNavigation(
      provider
        ? site
          ? { provider_id: provider, site_id: site }
          : { provider_id: provider }
        : undefined,
    )
    // 上级选择变化后，忽略上一次返回的选项。
    if (version !== requestVersion) return
    if (data.level === 'provider') {
      providers.value = data.options
      const [onlyProvider] = data.options
      if (data.options.length === 1 && onlyProvider) changeProvider(String(onlyProvider.id))
    }
    if (data.level === 'site') {
      sites.value = data.options
      unboundCount.value = data.unbound_warehouse_count
      const [onlySite] = data.options
      if (data.options.length === 1 && onlySite) changeSite(String(onlySite.id))
    }
    if (data.level === 'warehouse') {
      warehouses.value = data.options
      const [onlyWarehouse] = data.options
      if (data.options.length === 1 && onlyWarehouse) chooseWarehouse(String(onlyWarehouse.id))
    }
  } catch (cause) {
    if (version !== requestVersion) return
    scopeChanged.value = getApiErrorStatus(cause) === 404
    error.value = scopeChanged.value
      ? '可用仓库范围已变化，请重新选择。'
      : getApiErrorMessage(cause)
  } finally {
    if (version === requestVersion) {
      loading.value = false
      emit('update:loading', false)
    }
  }
}

// ============ 选择范围与重试 ============
function changeProvider(value: string) {
  if (providerId.value === value) return
  providerId.value = value
  siteId.value = ''
  sites.value = []
  warehouses.value = []
  unboundCount.value = 0
  emit('update:sourceId', '')
  void loadOptions()
}

function changeSite(value: string) {
  if (siteId.value === value) return
  siteId.value = value
  warehouses.value = []
  emit('update:sourceId', '')
  void loadOptions()
}

function chooseWarehouse(value: string) {
  emit('update:sourceId', value)
}

function retryOptions() {
  if (scopeChanged.value && providerId.value) changeProvider('')
  else void loadOptions()
}

onMounted(loadOptions)
</script>

<template>
  <div class="stock-navigation" :aria-busy="loading" aria-label="库存范围">
    <div class="navigation-selects">
      <AppSelect
        v-for="level in levels"
        :key="level.id"
        class="navigation-select"
        :model-value="level.value"
        :options="level.options"
        :disabled="!level.options.length"
        :placeholder="level.loading ? '加载中…' : level.placeholder"
        :aria-label="`选择库存${level.label}`"
        @update:model-value="level.choose"
      />
    </div>
    <div v-if="error" class="navigation-error" role="status">
      <span>{{ error }}</span>
      <AppButton variant="secondary" @click="retryOptions">
        {{ scopeChanged ? '重新选择' : '重试' }}
      </AppButton>
    </div>
    <p v-else-if="!loading && !providers.length" class="navigation-note" role="status">
      暂无可查询的服务商和仓库。
    </p>
    <p
      v-else-if="!loading && providerId && !siteId && !sites.length"
      class="navigation-note"
      role="status"
    >
      此服务商暂无可选站点。
    </p>
    <p v-else-if="!loading && siteId && !warehouses.length" class="navigation-note" role="status">
      此站点暂无可选仓库。
    </p>
    <p v-if="unboundCount" class="navigation-note" role="status">
      此服务商有 {{ unboundCount }} 个仓库尚未绑定站点，请联系管理员在库存配置中补齐。
    </p>
  </div>
</template>

<style scoped>
.stock-navigation {
  display: grid;
  inline-size: 23.5rem;
  max-inline-size: 100%;
  min-inline-size: 0;
  flex: 0 0 auto;
  gap: var(--space-2);
}

.navigation-selects {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-2);
}

.navigation-selects > .navigation-select {
  min-width: 0;
}

.navigation-error {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
  color: var(--color-status-danger);
  font-size: var(--font-size-caption);
}

.navigation-note {
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}
</style>
