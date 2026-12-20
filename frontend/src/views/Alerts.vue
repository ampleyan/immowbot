<script setup>
import { ref, onMounted } from 'vue'
import { api } from '../api.js'
import PropertyCard from '../components/PropertyCard.vue'
import DetailPanel from '../components/DetailPanel.vue'

const emit = defineEmits(['alerts-cleared'])

const listings = ref([])
const eventsByListing = ref(new Map())
const listingKey = item => `${item.source}:${item.source_listing_id}`
const alertTime = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'medium', timeStyle: 'short', timeZone: 'Europe/Brussels',
})
function formatAlertTime(value) {
  const date = new Date(value)
  return value && Number.isFinite(date.getTime()) ? alertTime.format(date) : 'Time unavailable'
}
const loading = ref(true)
const error = ref('')
const actionError = ref('')
const selectedUrl = ref(null)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const alerts = await api.getAlerts()
    const unread = alerts.filter(a => !a.read_at)
    if (!unread.length) { listings.value = []; return }
    const grouped = new Map()
    for (const alert of unread) {
      const key = listingKey(alert)
      if (!grouped.has(key)) grouped.set(key, [])
      grouped.get(key).push(alert)
    }
    eventsByListing.value = grouped
    const ids = Array.from(grouped.values(), ([alert]) => ({
      source: alert.source, source_listing_id: alert.source_listing_id,
    }))
    listings.value = await api.getListingsBatch(ids)
  } catch (e) {
    error.value = e.message
    listings.value = []
  } finally {
    loading.value = false
  }
}

function toggleDetail(url) {
  selectedUrl.value = selectedUrl.value === url ? null : url
}

async function clearAll() {
  actionError.value = ''
  try {
    await api.clearAlerts()
    listings.value = []
    selectedUrl.value = null
    emit('alerts-cleared')
  } catch (cause) {
    actionError.value = cause.message || 'Could not clear alerts. Try again.'
  }
}

onMounted(load)
</script>

<template>
  <div class="alerts-view">
    <div class="alerts-view-header">
      <h1 class="alerts-view-title">New matches <span v-if="listings.length" class="alerts-view-count">{{ listings.length }}</span></h1>
      <button class="btn btn-secondary btn-sm" :disabled="loading || !listings.length" @click="clearAll">Clear all</button>
    </div>
    <div v-if="actionError" class="data-error" role="alert">{{ actionError }}</div>
    <div v-if="loading" class="alerts-view-empty">Loading…</div>
    <div v-else-if="error" class="alerts-view-empty" role="alert">
      <p>{{ error }}</p>
      <button type="button" class="btn btn-secondary btn-sm" @click="load">Try again</button>
    </div>
    <div v-else-if="!listings.length" class="alerts-view-empty">No new alerts. New matches will appear here after a collection.</div>
    <div v-else class="cards-grid">
      <template v-for="listing in listings" :key="listing.source + ':' + listing.source_listing_id">
        <div v-for="alert in eventsByListing.get(listingKey(listing))" :key="alert.id">
          {{ alert.message }} · <time :datetime="alert.created_at">{{ formatAlertTime(alert.created_at) }}</time>
        </div>
        <PropertyCard
          :listing="listing"
          :showSelect="false"
          @toggle-detail="toggleDetail(listing.url)"
        />
        <DetailPanel
          v-if="selectedUrl === listing.url"
          :listing="listing"
          @updated="load"
        />
      </template>
    </div>
  </div>
</template>
