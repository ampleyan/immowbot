<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api.js'
import Listings from './Listings.vue'
import Pipeline from './Pipeline.vue'

const props = defineProps({ collectionState: { type: Object, required: true }, showPipeline: Boolean })
const sources = [
  ['immoweb', 'Immoweb'], ['immoscoop', 'Immoscoop'], ['zimmo', 'Zimmo'],
  ['realo', 'Realo'], ['immovlan', 'Immovlan'],
]
const config = ref(null)
const postcodes = ref('')
const error = ref('')
const notice = ref('')
const busy = ref(false)

async function load() {
  error.value = ''
  try {
    config.value = await api.getConfig(true)
    postcodes.value = config.value.postcodes.join(', ')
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
    window.dispatchEvent(new Event('rent-search-config-updated'))
    notice.value = 'Rental filters saved.'
    if (run) {
      await api.startRun(true)
      notice.value = 'Rent search started.'
    }
  } catch (cause) {
    try {
      error.value = JSON.parse(cause.message).detail || 'Could not save your rental search. Try again.'
    } catch {
      error.value = 'Could not save your rental search. Try again.'
    }
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<template>
  <section class="rent-workspace">
    <h1>Rent search</h1>
    <nav class="rent-navigation" aria-label="Rent workspace">
      <RouterLink class="btn btn-secondary" to="/rent" :aria-current="!showPipeline ? 'page' : undefined">Rental listings</RouterLink>
      <RouterLink class="btn btn-secondary" to="/rent-pipeline" :aria-current="showPipeline ? 'page' : undefined">Rental pipeline</RouterLink>
    </nav>

    <Pipeline v-if="showPipeline" rental />
    <template v-else>
      <details class="filter-bar rent-filters" open>
        <summary>Rental search filters</summary>
        <form v-if="config" @submit.prevent="save($event.submitter?.value === 'run')">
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
          <div class="rent-navigation">
            <button type="submit" class="btn btn-secondary" :disabled="busy || !config.portals.length">Save filters</button>
            <button type="submit" class="btn btn-primary" :disabled="busy || props.collectionState.alive || !config.portals.length" value="run">Find rentals</button>
          </div>
          <p v-if="!config.portals.length" role="status">Select at least one source.</p>
          <p v-if="notice" role="status">{{ notice }}</p>
        </form>
        <p v-else-if="!error" role="status">Loading rental filters…</p>
        <div v-if="error" class="data-error" role="alert">
          {{ error }} <button v-if="!config" type="button" class="btn btn-secondary" @click="load">Retry</button>
        </div>
      </details>

      <Listings rental initial-sort="score" :collection-state="collectionState" />
    </template>
  </section>
</template>

<style scoped>
.rent-workspace h1 { font-size: 1.4rem; margin-bottom: .65rem; }
.rent-navigation, .rent-sources { display: flex; flex-wrap: wrap; gap: .5rem; }
.rent-navigation { margin-block: .65rem; }
.rent-navigation :is(a, button) { min-height: 44px; }
.rent-navigation [aria-current="page"] { font-weight: 700; text-decoration: underline; }
.rent-filters { padding: .8rem; margin-bottom: 1rem; }
.rent-filters summary { padding-block: .35rem; font-weight: 700; cursor: pointer; }
.rent-filter-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 12rem), 1fr)); gap: .6rem; }
.rent-filter-fields input { min-width: 0; width: 100%; font-size: 1rem; }
.rent-sources label { display: flex; align-items: center; gap: .35rem; min-height: 36px; }
fieldset { border: 0; padding: 0; margin-top: .65rem; }
</style>
