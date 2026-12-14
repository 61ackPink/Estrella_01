<script setup lang="ts">
// 角色详情独立管理资料和操作记录的切换。
import { computed, ref } from 'vue'

import type { RoleItem } from '@/modules/rbac/types'
import { usePermissionStore } from '@/stores/permission'
import ObjectAuditLogList from '@/views/audit-log/components/ObjectAuditLogList.vue'

type DetailTab = 'profile' | 'audit'

const permissionStore = usePermissionStore()
const detailTarget = ref<RoleItem | null>(null)
const isDetailOpen = ref(false)
const detailTab = ref<DetailTab>('profile')
const detailTabOptions = computed(() => [
  { label: '角色资料', value: 'profile' },
  ...(permissionStore.hasPermission('audit_logs.view') ? [{ label: '操作记录', value: 'audit' }] : []),
])

/** 每次查看角色都从资料页开始，避免沿用上次打开的操作记录。 */
function openDetailModal(role: RoleItem) {
  detailTarget.value = role
  detailTab.value = 'profile'
  isDetailOpen.value = true
}

/** 把角色的创建和更新时间显示到分钟。 */
function formatDateTime(value: string) {
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(new Date(value))
}

defineExpose({ open: openDetailModal })
</script>

<template>
  <AppModal v-model="isDetailOpen" title="角色详情" size="medium" stable-body>
    <div v-if="detailTarget" class="role-detail app-tabbed-detail">
      <header>
        <span>{{ detailTarget.name.trim().slice(0, 1).toUpperCase() }}</span>
        <div>
          <h3>{{ detailTarget.name }}</h3>
          <code>{{ detailTarget.code }}</code>
        </div>
      </header>
      <AppTabs v-model="detailTab" :options="detailTabOptions" variant="underline" aria-label="角色详情切换" />
      <Transition name="app-fade-slide" mode="out-in">
        <div v-if="detailTab === 'profile'" key="profile">
          <section class="role-detail-description">
            <small>角色说明</small>
            <p>{{ detailTarget.description || '暂未填写角色说明' }}</p>
          </section>
          <AppDetailFields>
            <div><dt>角色类型</dt><dd>{{ detailTarget.is_system ? '系统角色' : '普通角色' }}</dd></div>
            <div><dt>关联用户</dt><dd>{{ detailTarget.user_count }} 名用户</dd></div>
            <div><dt>创建时间</dt><dd>{{ formatDateTime(detailTarget.created_at) }}</dd></div>
            <div><dt>最近更新</dt><dd>{{ formatDateTime(detailTarget.updated_at) }}</dd></div>
          </AppDetailFields>
        </div>
        <ObjectAuditLogList v-else key="audit" target-type="role" :target-id="detailTarget.id"
          :target-name="detailTarget.name" />
      </Transition>
    </div>
  </AppModal>
</template>

<style scoped>
/* ============ 角色详情 ============ */

.role-detail {
  display: grid;
  gap: 16px;
  font-family: var(--font-family-base)
}

.role-detail>header {
  display: grid;
  grid-template-columns: 52px minmax(0, 1fr) auto;
  align-items: center;
  gap: 13px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--color-border)
}

.role-detail>header>span {
  display: grid;
  width: 52px;
  height: 52px;
  border-radius: 15px;
  color: var(--color-primary);
  background: #eeeeff;
  font-size: 17px;
  font-weight: 800;
  place-items: center
}

.role-detail h3,
.role-detail code,
.role-detail p {
  margin: 0
}

.role-detail h3 {
  color: var(--color-heading);
  font-size: 18px;
  line-height: 1.4
}

.role-detail code {
  display: block;
  margin-top: 2px;
  color: #7b8798;
  font-family: inherit;
  font-size: 12px
}

.role-detail-description {
  padding: 13px 14px;
  border-radius: 12px;
  background: #f7f8fa
}

.role-detail small {
  display: block;
  color: #8490a3;
  font-size: 12px
}

.role-detail-description p {
  margin-top: 5px;
  color: #526178;
  font-size: 13px;
  line-height: 1.7
}

@media(max-width:520px) {
  .role-detail>header {
    grid-template-columns: 46px minmax(0, 1fr) auto
  }

  .role-detail>header>span {
    width: 46px;
    height: 46px;
    border-radius: 14px
  }
}

/* ============ 角色详情头部网格 ============ */
.role-detail>header {
  grid-template-columns: 52px minmax(0, 1fr)
}

@media(max-width:520px) {
  .role-detail>header {
    grid-template-columns: 46px minmax(0, 1fr)
  }
}

/* ============ 角色详情和编辑表单统一规范 ============ */
.role-detail {
  gap: var(--space-5);
  font-size: var(--font-size-body);
}

.role-detail>header {
  gap: var(--space-3);
  padding-bottom: var(--space-4);
  border-bottom-color: var(--color-divider);
}

.role-detail>header>span {
  border-radius: var(--radius-round);
  font-size: var(--font-size-card-title);
}

.role-detail h3 {
  font-size: var(--font-size-card-title);
  font-weight: 600;
}

.role-detail code,
.role-detail small {
  color: var(--color-text-muted);
  font-size: var(--font-size-caption);
}

.role-detail-description {
  padding: var(--space-4);
  border-radius: var(--radius-control);
  background: var(--color-surface-muted);
}

.role-detail-description p {
  color: var(--color-text);
  font-size: var(--font-size-body);
  font-weight: 500;
}

@media (max-width: 700px) {

  .role-detail {
    gap: var(--space-4);
  }

}
</style>
