<script setup>
import { ref, onMounted, watch } from 'vue'
import { api } from '../api.js'
import SearchSettingsDialog from './SearchSettingsDialog.vue'

const { collectionState } = defineProps({
  collectionState: { type: Object, required: true },
})
const dialog = ref(null)
const failed = ref(false)

const config = ref(null)
const saving = ref(false)
const saveMsg = ref('')
const starting = ref(false)

const form = ref({
  postcodes: '',
  max_price: 385000,
  min_surface_area: 80,
  min_bedrooms: 2,
  outdoor_features: [],
  building_age: 'any',
  min_construction_year: null,
  max_construction_year: null,
  scrape_mode: 'all',
  score_weights: { price: 33, surface_area: 28, bedrooms: 17, epc: 22, market_value: 0, commute: 0, affordability: 0, monthly_total: 0 },
  epc_labels: [],
  portals: [],
  property_types: [],
  max_pages: 5,
  translate_to_english: true,
  include_under_option: true,
  starting_capital: 50000,
  emergency_reserve: 10000,
  monthly_net_income: 4000,
  monthly_debt_payments: 0,
  interest_rate: 3.5,
  loan_term_years: 25,
  debt_service_ratio: 40,
  loan_to_value: 90,
})

const ALL_EPC = ['A++', 'A+', 'A', 'B', 'C', 'D', 'E', 'F', 'G']
const ALL_PORTALS = ['immoweb', 'zimmo', 'immoscoop', 'realo', 'immovlan']
const ALL_PROPERTY_TYPES = ['house', 'apartment', 'duplex', 'penthouse', 'ground floor']

async function loadConfig() {
  try {
    const c = await api.getConfig()
    config.value = c
    form.value = {
      postcodes: (c.postcodes || []).join(', '),
      max_price: c.max_price ?? null,
      min_surface_area: c.min_surface_area ?? null,
      min_bedrooms: c.min_bedrooms ?? null,
      outdoor_features: [...(c.outdoor_features || [])],
      building_age: c.building_age || 'any',
      min_construction_year: c.min_construction_year || null,
      max_construction_year: c.max_construction_year || null,
      scrape_mode: c.scrape_mode || 'all',
      score_weights: { ...form.value.score_weights, ...(c.score_weights || {}) },
      epc_labels: [...(c.epc_labels || [])],
      portals: [...(c.portals || [])],
      property_types: [...(c.property_types || [])],
      max_pages: c.max_pages || 5,
      translate_to_english: c.translate_to_english !== false,
      include_under_option: c.include_under_option !== false,
      starting_capital: c.starting_capital ?? 50000,
      emergency_reserve: c.emergency_reserve ?? 10000,
      monthly_net_income: c.monthly_net_income ?? 4000,
      monthly_debt_payments: c.monthly_debt_payments ?? 0,
      interest_rate: (c.interest_rate ?? 0.035) * 100,
      loan_term_years: c.loan_term_years ?? 25,
      debt_service_ratio: (c.debt_service_ratio ?? 0.4) * 100,
      loan_to_value: (c.loan_to_value ?? 0.9) * 100,
    }
  } catch {
    report('Could not load Buy filters. Try again.', true)
  }
}


async function saveConfig() {
  saving.value = true
  saveMsg.value = ''
  try {
    await api.updateConfig({
      postcodes: form.value.postcodes.split(/[\s,]+/).filter(Boolean),
      max_price: Number(form.value.max_price) || null,
      min_surface_area: Number(form.value.min_surface_area) || null,
      min_bedrooms: form.value.min_bedrooms === '' || form.value.min_bedrooms == null ? null : Number(form.value.min_bedrooms),
      outdoor_features: form.value.outdoor_features,
      building_age: form.value.building_age,
      min_construction_year: Number(form.value.min_construction_year) || null,
      max_construction_year: Number(form.value.max_construction_year) || null,
      scrape_mode: form.value.scrape_mode,
      score_weights: form.value.score_weights,
      epc_labels: form.value.epc_labels,
      portals: form.value.portals,
      property_types: form.value.property_types,
      max_pages: Number(form.value.max_pages) || 5,
      translate_to_english: form.value.translate_to_english,
      include_under_option: form.value.include_under_option,
      starting_capital: Number(form.value.starting_capital) || 0,
      emergency_reserve: Number(form.value.emergency_reserve) || 0,
      monthly_net_income: Number(form.value.monthly_net_income) || 0,
      monthly_debt_payments: Number(form.value.monthly_debt_payments) || 0,
      interest_rate: (Number(form.value.interest_rate) || 0) / 100,
      loan_term_years: Number(form.value.loan_term_years) || 25,
      debt_service_ratio: (Number(form.value.debt_service_ratio) || 0) / 100,
      loan_to_value: (Number(form.value.loan_to_value) || 0) / 100,
    })
    window.dispatchEvent(new CustomEvent('search-config-updated'))
    return true
  } catch (err) {
    report(searchError(err, 'Could not save Buy filters.'), true)
    return false
  } finally {
    saving.value = false
  }
}

function searchError(error, fallback) {
  try {
    const { detail } = JSON.parse(error.message)
    return typeof detail === 'string' ? detail : fallback
  } catch {
    return fallback
  }
}

function report(text, isError = false) {
  saveMsg.value = text
  failed.value = isError
}

async function saveAll(run) {
  if (starting.value || saving.value) return
  report('')
  if (!await saveConfig()) return
  try {
    await dialog.value.saveSchedule()
  } catch (error) {
    report(error.message, true)
    return
  }
  if (!run) return report('Buy settings saved.')
  starting.value = true
  try {
    await api.startRun()
    dialog.value.close()
  } catch (error) {
    report(searchError(error, 'Could not start the Buy search.'), true)
  } finally {
    starting.value = false
  }
}

async function cancelRun() {
  try { await api.cancelRun() } catch {}
}


onMounted(loadConfig)

function loadSectionState(key, def) {
  const val = localStorage.getItem(key)
  return val === null ? def : val === 'true'
}

const propertyOpen = ref(loadSectionState('sidebar-section-property', true))
const budgetOpen = ref(loadSectionState('sidebar-section-budget', false))

watch(propertyOpen, v => localStorage.setItem('sidebar-section-property', v))
watch(budgetOpen, v => localStorage.setItem('sidebar-section-budget', v))

defineExpose({ open: () => dialog.value.open(), close: () => dialog.value.close() })
</script>

<template>
  <SearchSettingsDialog
    ref="dialog" title="Buy search settings" subtitle="Properties for sale"
    :busy="saving || starting" :can-save="Boolean(config)" :can-run="!collectionState.alive && !collectionState.queued"
    :message="saveMsg" :failed="failed" :progress="collectionState.alive || collectionState.queued ? collectionState : null"
    @save="saveAll(false)" @run="saveAll(true)" @cancel="cancelRun"
  >
    <template #filters>
      <div v-if="!config && saveMsg" class="sidebar-section">
        <button type="button" class="btn btn-secondary" @click="loadConfig">Retry loading filters</button>
      </div>
      <div class="sidebar-section">
      <h3 class="search-settings-section">Core filters</h3>
      <div>
        <div class="buy-core-filters">
          <label>Belgian postcodes
            <input v-model="form.postcodes" type="text" placeholder="2000, 2018" />
          </label>
          <label>Max purchase price (€)
            <input v-model.number="form.max_price" type="number" min="0" step="1" />
          </label>
        </div>

        <button type="button" class="sidebar-subgroup-toggle" @click="propertyOpen = !propertyOpen">
          Property <span>{{ propertyOpen ? '▲' : '▼' }}</span>
        </button>
        <div v-if="propertyOpen" class="sidebar-subgroup-body">
          <label>Type</label>
          <div class="checkbox-group">
            <label v-for="t in ALL_PROPERTY_TYPES" :key="t">
              <input type="checkbox" :value="t" v-model="form.property_types" />
              {{ t }}
            </label>
          </div>

          <label>Min bedrooms</label>
          <input v-model="form.min_bedrooms" type="number" min="0" step="1" />

          <label>Min surface (m²)</label>
          <input v-model="form.min_surface_area" type="number" min="0" step="5" />

          <label>Outdoor</label>
          <div class="checkbox-group">
            <label><input v-model="form.outdoor_features" type="checkbox" value="terrace" /> Terrace</label>
            <label><input v-model="form.outdoor_features" type="checkbox" value="garden" /> Garden</label>
          </div>

          <label>Building age</label>
          <select v-model="form.building_age">
            <option value="any">Any</option>
            <option value="project">New project</option>
            <option value="old">Existing / old</option>
          </select>

          <label>Year range</label>
          <div class="range-inputs">
            <input v-model="form.min_construction_year" type="number" min="1800" max="2100" placeholder="From" />
            <input v-model="form.max_construction_year" type="number" min="1800" max="2100" placeholder="To" />
          </div>
        </div>

        <button type="button" class="sidebar-subgroup-toggle" @click="budgetOpen = !budgetOpen">
          Energy and ranking <span>{{ budgetOpen ? '▲' : '▼' }}</span>
        </button>
        <div v-if="budgetOpen" class="sidebar-subgroup-body">

          <label>EPC labels</label>
          <div class="checkbox-group">
            <label v-for="epc in ALL_EPC" :key="epc">
              <input type="checkbox" :value="epc" v-model="form.epc_labels" />
              {{ epc }}
            </label>
          </div>

          <label>Score importance (%)</label>
          <div class="score-weight-grid">
              <label v-for="(label, key) in { price: 'Budget fit', surface_area: 'Surface', bedrooms: 'Bedrooms', epc: 'EPC', market_value: 'Value vs similar listings', commute: 'Commute proximity', affordability: 'Cash affordability' }" :key="key">
              <span>{{ label }}</span>
              <input v-model.number="form.score_weights[key]" type="number" min="0" max="100" step="5" />
            </label>
          </div>
          <div class="score-weight-total">Total: {{ Object.values(form.score_weights).reduce((sum, value) => sum + Number(value || 0), 0) }}% (must equal 100%)</div>
            <p class="settings-hint">Similar-listing value needs at least 3 comparable asking listings. Commute uses a rough distance estimate.</p>
        </div>
      </div>
      </div>
    </template>
    <template #sources>
      <div class="sidebar-section">
        <h3 class="search-settings-section">Portals and collection</h3>
        <div class="sidebar-subgroup-body">
          <label>Portals</label>
          <div class="checkbox-group">
            <label v-for="p in ALL_PORTALS" :key="p">
              <input type="checkbox" :value="p" v-model="form.portals" />
              {{ p }}
            </label>
          </div>

          <label>Pages per portal</label>
          <input v-model="form.max_pages" type="number" min="1" step="1" />

          <label>Scraping mode</label>
          <select v-model="form.scrape_mode">
            <option value="all">All listings</option>
            <option value="delta">Delta — new listings only</option>
          </select>

          <label class="checkbox-inline">
            <input type="checkbox" v-model="form.translate_to_english" />
            Translate to English
          </label>

          <label class="checkbox-inline">
            <input type="checkbox" v-model="form.include_under_option" />
            Include under option
          </label>
        </div>
      </div>
    </template>
  </SearchSettingsDialog>
</template>
