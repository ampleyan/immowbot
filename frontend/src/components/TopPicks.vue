<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api.js'
import DetailPanel from './DetailPanel.vue'
import { formatListingAddress } from '../views/listingUtils.js'

const picks = ref([])
const loading = ref(false)
const error = ref('')
const selected = ref(null)
const ranks = { 'Ready to shortlist': 0, 'Check first': 1, 'Lower priority': 2 }

async function refresh() {
  loading.value = true
  error.value = ''
  try {
    const listings = await api.listings(false)
    const ranked = listings.filter(listing =>
      !listing._exclusions?.length && !listing.under_option &&
      listing._availability_status !== 'gone' && listing._workflow?.status !== 'Rejected' &&
      listing._score != null
    ).sort((a, b) => {
      const priority = listing => ranks[listing._explanation?.decision?.label] ?? 2
      return priority(a) - priority(b) || b._score - a._score
    })
    const seen = new Set()
    picks.value = ranked.filter(listing => {
      const group = listing._duplicate_group
      if (group == null) return true
      if (seen.has(group)) return false
      seen.add(group)
      return true
    }).slice(0, 5)
    selected.value = picks.value.find(listing => listing.url === selected.value?.url) ?? null
  } catch {
    error.value = 'Could not refresh Top picks. Try again.'
  } finally {
    loading.value = false
  }
}

onMounted(refresh)
</script>

<template>
  <section class="today-panel top-picks">
    <header>
      <h2>Buy Top picks</h2>
      <button type="button" class="btn btn-secondary" :disabled="loading" @click="refresh">
        {{ loading ? 'Refreshing…' : 'Refresh picks' }}
      </button>
    </header>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="!loading && !picks.length">No eligible Buy listings yet.</p>
    <ol v-if="picks.length">
      <li v-for="listing in picks" :key="listing.url">
        <button type="button" class="btn btn-secondary btn-sm" :aria-expanded="selected?.url === listing.url"
          @click="selected = selected?.url === listing.url ? null : listing">{{ formatListingAddress(listing) }}</button>
        <div>€{{ Number(listing.price).toLocaleString('nl-BE') }} · {{ Math.round(listing._score) }}/100</div>
        <p v-if="listing._explanation?.decision">
          <strong>{{ listing._explanation.decision.label }}</strong>
          · {{ listing._explanation.decision.reason }}
        </p>
      </li>
    </ol>
    <DetailPanel v-if="selected" :key="selected.url" :listing="selected" @updated="refresh" />
  </section>
</template>

<style scoped>
.top-picks { margin-block: 1rem; }
.top-picks header { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: .75rem; }
.top-picks ol { display: grid; gap: .8rem; padding-inline-start: 1.5rem; }
.top-picks li > button { white-space: normal; text-align: start; max-width: 100%; }
</style>
