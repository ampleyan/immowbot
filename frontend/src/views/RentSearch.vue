<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api.js'
import Listings from './Listings.vue'
import Pipeline from './Pipeline.vue'
import ScrapeProgress from '../components/ScrapeProgress.vue'

const props = defineProps({ collectionState: { type: Object, required: true }, showPipeline: Boolean, username: { type: String, default: '' } })
const route = useRoute()
const router = useRouter()
const settingsDialog = ref(null)
const savedBudget = ref(null)

const sources = [
  ['immoweb', 'Immoweb'], ['immoscoop', 'Immoscoop'], ['zimmo', 'Zimmo'],
  ['realo', 'Realo'], ['immovlan', 'Immovlan'],
]
const config = ref(null)
const postcodes = ref('')
const error = ref('')
const notice = ref('')
const busy = ref(false)
const awaitingProgress = ref(false)
const acceptedRun = ref(null)
const latestRun = ref(null)
const rentProgress = computed(() => props.collectionState.transaction === 'rent' ? props.collectionState : null)

async function loadLatestRun() {
  try {
    const runs = await api.getRuns(true)
    latestRun.value = Array.isArray(runs) ? runs[0] ?? null : null
  } catch {}
}

function sourceResultLabel(source) {
  if (source.status === 'error') return 'Failed'
  if (source.status === 'cancelled') return 'Stopped'
  return `${source.count} saved`
}

watch([
  () => rentProgress.value?.alive,
  () => rentProgress.value?.status,
  () => rentProgress.value?.started_at,
], ([alive, status, startedAt]) => {
  if (alive === undefined) return
  if (acceptedRun.value == null || acceptedRun.value === startedAt) awaitingProgress.value = false
  if (!alive && status && status !== 'queued') loadLatestRun()
})

async function load() {
  error.value = ''
  try {
    config.value = await api.getConfig(true)
    postcodes.value = config.value.postcodes.join(', ')
    savedBudget.value = config.value.max_price
  } catch {
    error.value = 'Could not load rental filters. Try again.'
  }
}

async function save(run) {
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    config.value = await api.updateConfig({
      postcodes: postcodes.value.split(/[\s,]+/).filter(Boolean),
      max_price: config.value.max_price,
      min_bedrooms: config.value.min_bedrooms,
      min_surface_area: config.value.min_surface_area,
      portals: config.value.portals,
    }, true)
    savedBudget.value = config.value.max_price
    window.dispatchEvent(new Event('rent-search-config-updated'))
    notice.value = 'Rental filters saved.'
    if (run) {
      const response = await api.startRun(true)
      acceptedRun.value = response.started_at ?? null
      awaitingProgress.value = acceptedRun.value == null || rentProgress.value?.started_at !== acceptedRun.value
      settingsDialog.value?.close()
    }
  } catch (cause) {
    const fallback = run ? 'Could not start the rent search. Try again.' : 'Could not save your rental filters. Try again.'
    try {
      error.value = JSON.parse(cause.message).detail || fallback
    } catch {
      error.value = fallback
    }
  } finally {
    busy.value = false
  }
}

function openSettings() {
  if (settingsDialog.value && !settingsDialog.value.open) settingsDialog.value.showModal()
}

function openSettingsFromRoute() {
  if (!props.showPipeline && route.query.settings === 'open') {
    openSettings()
    router.replace({ path: '/rent' })
  }
}

onMounted(() => {
  load()
  loadLatestRun()
  openSettingsFromRoute()
})
watch(() => route.fullPath, openSettingsFromRoute, { flush: 'post' })
</script>

<template>
  <section class="rent-workspace">
    <h1>Homes for rent</h1>
    <p v-if="awaitingProgress" class="rent-run-summary" role="status">Rent search accepted. Waiting for the first progress update…</p>
    <ScrapeProgress v-else-if="rentProgress" :state="rentProgress" @cancel="api.cancelRun" />
    <p v-if="(collectionState.alive || collectionState.queued) && collectionState.transaction === 'sale'" class="rent-run-summary" role="status">
      {{ collectionState.queued ? 'Your Buy search is queued.' : 'Your Buy search is running.' }}
    </p>
    <details v-if="latestRun && !rentProgress?.alive && !rentProgress?.queued && !awaitingProgress" class="rent-run-summary">
      <summary>Latest rent search · {{ { ok: 'Completed', partial: 'Finished with source errors', error: 'Failed', cancelled: 'Stopped', running: 'Started' }[latestRun.status] || latestRun.status }} · {{ latestRun.sources?.reduce((total, source) => total + source.count, 0) ?? 0 }} saved</summary>
      <p v-if="latestRun.started_at">Started {{ new Date(latestRun.started_at).toLocaleString() }}</p>
      <ul v-if="latestRun.sources?.length">
        <li v-for="source in latestRun.sources" :key="source.source">
          {{ sources.find(([key]) => key === source.source)?.[1] ?? source.source }} · {{ sourceResultLabel(source) }}
        </li>
      </ul>
      <p v-else>No source results recorded yet.</p>
    </details>

    <Pipeline v-if="showPipeline" rental />
    <template v-else>
      <p v-if="savedBudget" class="rent-budget-summary">Budget up to €{{ savedBudget }} / month</p>
      <dialog ref="settingsDialog" class="rent-filters" aria-labelledby="rent-settings-title">
        <div class="rent-settings-row">
          <div><h2 id="rent-settings-title">Rent search settings</h2><p>Properties to rent</p></div>
          <button type="button" class="btn btn-secondary" @click="settingsDialog.close()">Close</button>
        </div>
        <form v-if="config" @submit.prevent="save($event.submitter?.value === 'run')">
          <div class="rent-form-fields">
          <h3 class="search-settings-section">Core filters</h3>
          <div class="rent-filter-fields">
            <label class="filter-field">Belgian postcodes
              <input v-model="postcodes" required placeholder="2000, 2018" />
            </label>
            <label class="filter-field">Max monthly rent (€)
              <input v-model.number="config.max_price" type="number" min="1" required />
            </label>
            <label class="filter-field">Min bedrooms
              <input v-model.number="config.min_bedrooms" type="number" min="0" />
            </label>
            <label class="filter-field">Min living area (m²)
              <input v-model.number="config.min_surface_area" type="number" min="0" />
            </label>
          </div>
          <fieldset>
            <legend>Sources</legend>
            <div class="rent-sources">
              <label v-for="[key, label] in sources" :key="key">
                <input v-model="config.portals" type="checkbox" :value="key" /> {{ label }}
              </label>
            </div>
          </fieldset>
          </div>
          <div class="rent-settings-actions">
            <button type="submit" class="btn btn-secondary" :disabled="busy || !config.portals.length">Save rent filters</button>
            <button type="submit" class="btn btn-primary" :disabled="busy || props.collectionState.alive || props.collectionState.queued || awaitingProgress || !config.portals.length" value="run">Save and run Rent search</button>
          </div>
          <p v-if="!config.portals.length" role="status">Select at least one source.</p>
          <p v-if="notice" role="status">{{ notice }}</p>
        </form>
        <p v-else-if="!error" role="status">Loading rental filters…</p>
        <div v-if="error" class="data-error" role="alert">
          {{ error }} <button v-if="!config" type="button" class="btn btn-secondary" @click="load">Retry</button>
        </div>
      </dialog>

      <Listings rental initial-sort="score" :username="username" :collection-state="collectionState" />
    </template>
  </section>
</template>

<style scoped>
.rent-workspace h1 { font-size: 1.4rem; margin-bottom: .65rem; }
.rent-settings-actions, .rent-sources { display: flex; flex-wrap: wrap; gap: .5rem; }
.rent-settings-actions :is(a, button) { min-height: 44px; }
.rent-run-summary { margin-bottom:.75rem; padding:.7rem; border:1px solid #E5CFDA; border-radius:8px; }
.rent-run-summary summary { cursor:pointer; font-weight:700; }
.rent-run-summary ul { padding-inline-start:1.4rem; }
.rent-budget-summary { margin-bottom:.75rem; }
.rent-settings-row { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:.75rem; padding:1rem; border-bottom:1px solid #E5CFDA; }
.rent-settings-row p { color:#66535D; margin-top:.25rem; }
.rent-filters { position:fixed; inset:0; margin:auto; width:min(600px,calc(100% - 24px)); max-height:85dvh; padding:0; border:1px solid #E5CFDA; border-radius:12px; }
.rent-filters[open] { display:flex; flex-direction:column; }
.rent-filters form { display:flex; flex-direction:column; min-height:0; }
.rent-form-fields { overflow:auto; padding:1rem; }
.rent-settings-actions { margin:0; padding:.75rem 1rem; border-top:1px solid #E5CFDA; background:#fff; justify-content:flex-end; }
.rent-filters :is([role="status"],[role="alert"]) { margin:.4rem 1rem .75rem; }
.rent-filters::backdrop { background:#260f2290; }
.rent-filter-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 12rem), 1fr)); gap: .6rem; }
.rent-filter-fields input { min-width: 0; width: 100%; font-size: 1rem; }
.rent-sources label { display: flex; align-items: center; gap: .35rem; min-height: 36px; }
fieldset { border: 0; padding: 0; margin-top: .65rem; }
</style>
