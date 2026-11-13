<script setup lang="ts">
import { onMounted } from 'vue'
import { RouterView } from 'vue-router'

import AppMessage from '@/components/feedback/AppMessage.vue'
import { useCurrentUser } from '@/composables/useCurrentUser'

const currentUser = useCurrentUser()

// ============ 恢复当前登录用户 ============
onMounted(() => {
  currentUser.loadCurrentUser()
})
</script>

<template>
  <RouterView />
  <AppMessage />
</template>