<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api.js'
import Listings from './Listings.vue'
import Pipeline from './Pipeline.vue'
import ScrapeProgress from '../components/ScrapeProgress.vue'
import SearchSettingsDialog from '../components/SearchSettingsDialog.vue'

const props = defineProps({ collectionState: { type: Object, required: true }, showPipeline: Boolean, username: { type: String, default: '' } })
const emit = defineEmits(['progress'])
const route = useRoute()
const router = useRouter()
const dialog = ref(null)
const savedBudget = ref(null)

const sources = [
  ['immoweb', 'Immoweb'], ['immoscoop', 'Immoscoop'], ['zimmo', 'Zimmo'],
  ['realo', 'Realo'], ['immovlan', 'Immovlan'],
]
const propertyTypes = [['apartment', 'Apartments (including studios)'], ['house', 'Houses'], ['studio', 'Studios']]
const epcGrades = ['A++', 'A+', 'A', 'B', 'C', 'D', 'E', 'F', 'G']
const config = ref(null)
const scoreWeightTotal = computed(() => Object.values(config.value?.score_weights || {}).reduce((sum, value) => sum + Number(value || 0), 0))
const postcodes = ref('')
const error = ref('')
const notice = ref('')
const busy = ref(false)
const awaitingProgress = ref(false)
const acceptedRun = ref(null)
const latestRun = ref(null)
const startError = ref('')
const searchBusy = computed(() => busy.value || awaitingProgress.value || props.collectionState.alive || props.collectionState.queued)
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
    const saved = await api.getConfig(true)
    config.value = {
      property_types: ['house', 'apartment'], epc_labels: [], max_pages: 5,
      ...saved,
      score_weights: { price: 33, surface_area: 28, bedrooms: 17, epc: 22, market_value: 0, commute: 0, affordability: 0, monthly_total: 0, ...(saved.score_weights || {}) },
    }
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
      min_price: config.value.min_price,
      max_price: config.value.max_price,
      max_total_monthly_cost: config.value.max_total_monthly_cost,
      min_bedrooms: config.value.min_bedrooms,
      min_surface_area: config.value.min_surface_area,
      max_surface_area: config.value.max_surface_area,
      property_types: config.value.property_types,
      epc_labels: config.value.epc_labels,
      max_pages: config.value.max_pages,
      portals: config.value.portals,
      score_weights: config.value.score_weights,
    }, true)
    savedBudget.value = config.value.max_price
    window.dispatchEvent(new Event('rent-search-config-updated'))
    await dialog.value?.saveSchedule()
    notice.value = 'Rent settings saved.'
    if (run) {
      await submitSearch()
      notice.value = ''
      dialog.value?.close()
    }
  } catch (cause) {
    const fallback = run ? 'Could not start the rent search. Try again.' : 'Could not save your rental filters. Try again.'
    try {
      error.value = JSON.parse(cause.message).detail || fallback
    } catch {
      error.value = cause instanceof SyntaxError || !cause.message ? fallback : cause.message
    }
  } finally {
    busy.value = false
  }
}

async function submitSearch() {
  const response = await api.startRun(true)
  acceptedRun.value = response.started_at ?? null
  awaitingProgress.value = !response.progress && (acceptedRun.value == null || rentProgress.value?.started_at !== acceptedRun.value)
  if (response.progress) emit('progress', response.progress)
}

async function startSavedSearch() {
  busy.value = true
  startError.value = ''
  try {
    await submitSearch()
  } catch (cause) {
    try {
      startError.value = JSON.parse(cause.message).detail
    } catch {}
    startError.value ||= 'Could not start the Rent search. Try again.'
  } finally {
    busy.value = false
  }
}

function openSettings() {
  dialog.value?.open()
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
    <div class="rent-title-row">
      <h1>{{ showPipeline ? 'Rent pipeline' : 'Rent listings' }}</h1>
      <button v-if="!showPipeline" type="button" class="btn btn-primary" :disabled="!config || searchBusy" @click="startSavedSearch">
        {{ busy ? 'Submitting…' : 'Run search' }}
      </button>
    </div>
    <p v-if="startError" class="data-error" role="alert">{{ startError }}</p>
    <p v-if="awaitingProgress" class="rent-run-summary" role="status">Rent search accepted. Waiting for the first progress update…</p>
    <ScrapeProgress v-else-if="rentProgress" :state="rentProgress" @cancel="api.cancelRun(true)" />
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
      <SearchSettingsDialog
        ref="dialog" title="Rent search settings" subtitle="Properties to rent" rental
        :busy="busy" :can-save="Boolean(config) && config.portals.length > 0 && config.property_types.length > 0 && scoreWeightTotal === 100"
        :can-run="!searchBusy && scoreWeightTotal === 100" :message="error || notice" :failed="Boolean(error)"
        @save="save(false)" @run="save(true)"
      >
        <template #filters>
          <p v-if="!config && !error" role="status">Loading rental filters…</p>
          <p v-if="error && !config"><button type="button" class="btn btn-secondary" @click="load">Retry loading filters</button></p>
          <div v-if="config" class="rent-form-fields">
          <h3 class="search-settings-section">Core filters</h3>
          <div class="rent-filter-fields">
            <label class="filter-field">Belgian postcodes
              <input v-model="postcodes" required placeholder="2000, 2018" />
            </label>
            <label class="filter-field">Min monthly rent (€)
              <input v-model.number="config.min_price" type="number" min="0" placeholder="Any" />
            </label>
            <label class="filter-field">Max monthly rent (€)
              <input v-model.number="config.max_price" type="number" min="1" placeholder="Any" />
            </label>
            <label class="filter-field">Max total monthly cost (€)
              <input v-model.number="config.max_total_monthly_cost" type="number" min="1" placeholder="Rent + reported charges" />
            </label>
            <p class="settings-hint">Applies when the listing reports monthly charges. Utilities not included in the listing are not estimated.</p>
            <label class="filter-field">Min bedrooms
              <input v-model.number="config.min_bedrooms" type="number" min="0" />
            </label>
            <label class="filter-field">Min living area (m²)
              <input v-model.number="config.min_surface_area" type="number" min="0" />
            </label>
            <label class="filter-field">Max living area (m²)
              <input v-model.number="config.max_surface_area" type="number" min="1" placeholder="Any" />
            </label>
          </div>
          <fieldset>
            <legend>Property types</legend>
            <div class="rent-sources">
              <label v-for="[key, label] in propertyTypes" :key="key">
                <input v-model="config.property_types" type="checkbox" :value="key" /> {{ label }}
              </label>
            </div>
          </fieldset>
          <fieldset class="rent-more-filters">
              <legend>EPC ratings (optional)</legend>
              <div class="rent-sources">
                <label v-for="grade in epcGrades" :key="grade">
                  <input v-model="config.epc_labels" type="checkbox" :value="grade" /> {{ grade }}
                </label>
              </div>
          </fieldset>
          <fieldset>
            <legend>Ranking weights</legend>
            <div class="rent-weight-grid">
              <label v-for="(label, key) in { price: 'Rent budget fit', surface_area: 'Surface', bedrooms: 'Bedrooms', epc: 'EPC', market_value: 'Value vs similar listings', commute: 'Commute proximity', monthly_total: 'Total cost fit' }" :key="key">
                <span>{{ label }} (%)</span>
                <input v-model.number="config.score_weights[key]" type="number" min="0" max="100" step="5" />
              </label>
            </div>
            <p :class="['settings-hint', { 'settings-error': scoreWeightTotal !== 100 }]">Weight total: {{ scoreWeightTotal }}% (must equal 100%).</p>
            <p class="settings-hint">Value needs at least 3 similar asking listings. Commute is a rough distance estimate. Total cost scoring needs a max total budget and reported monthly charges.</p>
          </fieldset>
          </div>
        </template>
        <template #sources>
          <div v-if="config" class="rent-form-fields">
          <fieldset>
            <legend>Sources</legend>
            <div class="rent-sources">
              <label v-for="[key, label] in sources" :key="key">
                <input v-model="config.portals" type="checkbox" :value="key" /> {{ label }}
              </label>
            </div>
          </fieldset>
          <label class="filter-field rent-page-limit">Pages per source search
              <input v-model.number="config.max_pages" type="number" min="1" max="10" required />
            </label>
          <p v-if="!config.portals.length" role="status">Select at least one source.</p>
          <p v-if="!config.property_types.length" role="status">Select at least one property type on the Filters tab.</p>
          </div>
        </template>
      </SearchSettingsDialog>

      <Listings rental initial-sort="score" :username="username" :collection-state="collectionState" />
    </template>
  </section>
</template>

<style scoped>
.rent-title-row { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:.6rem; margin-bottom:.75rem; }
.rent-title-row button { min-height:44px; }
.rent-more-filters { margin-top:.75rem; }
.rent-more-filters summary { cursor:pointer; padding:.4rem 0; }
.rent-page-limit { margin-top:.5rem; }
.rent-workspace h1 { font-size: 1.4rem; margin-bottom: .65rem; }
.rent-settings-actions, .rent-sources { display: flex; flex-wrap: wrap; gap: .5rem; }
.rent-weight-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(12rem,1fr)); gap:.55rem .8rem; }
.rent-weight-grid label { display:grid; grid-template-columns:1fr 4rem; align-items:center; gap:.45rem; }
.rent-weight-grid input { width:100%; min-height:2.5rem; }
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
