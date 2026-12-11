<script setup>
import { ref, watch } from 'vue'
import Duplicates from './Duplicates.vue'
import NotificationSettings from '../components/NotificationSettings.vue'
import Settings from './Settings.vue'
import Users from './Users.vue'

const props = defineProps({
  collectionState: { type: Object, required: true },
  isAdmin: { type: Boolean, default: false },
  initialSection: { type: String, default: 'tools' },
})

function resolve(initialSection, isAdmin) {
  if (initialSection === 'notifications') return 'notifications'
  return initialSection === 'settings' && isAdmin ? 'settings' : 'tools'
}

const section = ref(resolve(props.initialSection, props.isAdmin))

watch(() => [props.initialSection, props.isAdmin], ([initialSection, isAdmin]) => {
  section.value = resolve(initialSection, isAdmin)
})
</script>

<template>
  <div class="manage-view">
    <header class="page-head">
      <h1>Manage</h1>
      <span class="page-head-note">Duplicate resolution, notification channels and account settings.</span>
    </header>
    <div class="manage-layout">
    <div class="manage-tabs status-panel" role="tablist" aria-label="Manage sections">
      <button
        class="status-option"
        :class="{ active: section === 'tools' }"
        type="button"
        role="tab"
        :aria-selected="section === 'tools'"
        @click="section = 'tools'"
      >Duplicates</button>
      <button
        class="status-option"
        :class="{ active: section === 'notifications' }"
        type="button"
        role="tab"
        :aria-selected="section === 'notifications'"
        @click="section = 'notifications'"
      >Notifications</button>
      <button
        v-if="isAdmin"
        class="status-option"
        :class="{ active: section === 'settings' }"
        type="button"
        role="tab"
        :aria-selected="section === 'settings'"
        @click="section = 'settings'"
      >Settings</button>
      <button
        v-if="isAdmin"
        class="status-option"
        :class="{ active: section === 'users' }"
        type="button"
        role="tab"
        :aria-selected="section === 'users'"
        @click="section = 'users'"
      >Users</button>
    </div>
    <div class="manage-content">
    <Duplicates v-if="section === 'tools'" :collection-state="collectionState" />
    <NotificationSettings v-else-if="section === 'notifications'" />
    <Users v-else-if="isAdmin && section === 'users'" />
    <Settings v-else-if="isAdmin" />
    </div>
    </div>
  </div>
</template>
