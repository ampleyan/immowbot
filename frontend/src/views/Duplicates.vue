<script setup>
defineOptions({ name: 'PropertyToolsView' })
import { computed, ref, watch } from 'vue'
import { api } from '../api.js'
import DuplicateGroup from '../components/DuplicateGroup.vue'
import PropertyCard from '../components/PropertyCard.vue'
import LoadingSpinner from '../components/LoadingSpinner.vue'

const props = defineProps({ collectionState: { type: Object, default: () => ({}) } })

// ── history ───────────────────────────────────────────────────────────────────
const runs = ref([])
const histLoading = ref(false)
const histLoaded = ref(false)
const histError = ref('')
const expanded = ref(new Set())
const runListings = ref({})
const runErrors = ref({})

async function loadHistory() {
  histLoading.value = true
  histError.value = ''
  try {
    runs.value = await api.getRuns()
    histLoaded.value = true
  } catch (cause) {
    histError.value = cause.message || 'Could not load collection history.'
  } finally {
    histLoading.value = false
  }
}

async function loadRunListings(runId) {
  runErrors.value = { ...runErrors.value, [runId]: '' }
  try {
    runListings.value[runId] = await api.getRunListings(runId)
  } catch (cause) {
    runErrors.value = { ...runErrors.value, [runId]: cause.message || 'Could not load listings for this run.' }
  }
}

async function toggleRun(runId) {
  const s = new Set(expanded.value)
  if (s.has(runId)) {
    s.delete(runId)
  } else {
    s.add(runId)
    if (!runListings.value[runId]) {
      await loadRunListings(runId)
    }
  }
  expanded.value = s
}

function fmtTime(iso) { return iso ? iso.slice(0, 19).replace('T', ' ') : '?' }
function fmtPrice(p) { return p ? '€' + Math.round(p).toLocaleString('nl-BE') : '—' }

const STATUS = {
  ok: { color: '#039855', dot: '#039855', label: 'OK' },
  partial: { color: '#D97706', dot: '#D97706', label: 'Partial' },
  cancelled: { color: '#667085', dot: '#667085', label: 'Cancelled' },
  running: { color: '#2563EB', dot: '#2563EB', label: 'Running' },
}
function statusInfo(s) { return STATUS[s] || { color: '#344054', dot: '#98A2B3', label: s || '?' } }

// ── duplicates ────────────────────────────────────────────────────────────────
const duplicates = ref([])
const dupLoading = ref(false)
const dupError = ref('')
const dupLoaded = ref(false)
const dupSelections = ref({})
const dupBusy = ref(false)
const dupActionError = ref('')

function offerKey(offer) { return `${offer.source}:${offer.source_listing_id}` }

function offerScore(offer) {
  const filled = Object.values(offer).filter(v => v !== null && v !== '' && v !== undefined && !(Array.isArray(v) && v.length === 0)).length
  const firstSeen = offer._first_seen_at ? -new Date(offer._first_seen_at).getTime() : 0
  return filled * 1e13 + firstSeen
}

function bestKey(group) {
  const best = [...group.offers].sort((a, b) => offerScore(b) - offerScore(a))[0]
  return best ? offerKey(best) : ''
}

async function loadDuplicates() {
  dupLoading.value = true
  dupError.value = ''
  try {
    duplicates.value = await api.getDuplicates()
    const sel = {}
    duplicates.value.forEach((g, i) => { sel[i] = bestKey(g) })
    dupSelections.value = sel
    dupLoaded.value = true
  } catch (cause) {
    dupError.value = cause.message || 'Could not load duplicates.'
  }
  dupLoading.value = false
}

async function keepAllSelected() {
  const count = duplicates.value.length
  const removals = duplicates.value.reduce((sum, group) => sum + Math.max(0, group.offers.length - 1), 0)
  if (!count || !window.confirm(`Keep one selected offer in each of ${count} groups and permanently delete ${removals} other ${removals === 1 ? 'listing' : 'listings'}? Deleted listing data cannot be restored.`)) return
  dupActionError.value = ''
  dupBusy.value = true
  try {
    for (let i = 0; i < duplicates.value.length; i++) {
      const group = duplicates.value[i]
      const keepKeyVal = dupSelections.value[i] || bestKey(group)
      const toDelete = group.offers.filter(o => offerKey(o) !== keepKeyVal)
      for (const o of toDelete) {
        await api.deleteListing(o.source, String(o.source_listing_id))
      }
    }
    await loadDuplicates()
  } catch (cause) {
    dupActionError.value = cause.message || 'Some duplicate listings could not be deleted. Refresh the groups before trying again.'
    await loadDuplicates()
  } finally {
    dupBusy.value = false
  }
}

async function mergeAllSelected() {
  const count = duplicates.value.length
  const mergedCount = duplicates.value.reduce((sum, group) => sum + Math.max(0, group.offers.length - 1), 0)
  if (!count || !window.confirm(`Merge ${mergedCount} duplicate ${mergedCount === 1 ? 'listing' : 'listings'} across ${count} groups into the selected offers? Review the selected offer in each group first.`)) return
  dupActionError.value = ''
  dupBusy.value = true
  try {
    for (let i = 0; i < duplicates.value.length; i++) {
      const group = duplicates.value[i]
      const keepKeyVal = dupSelections.value[i] || bestKey(group)
      const keep = group.offers.find(o => offerKey(o) === keepKeyVal) || group.offers[0]
      const remove = group.offers.filter(o => offerKey(o) !== offerKey(keep)).map(o => ({ source: o.source, source_listing_id: String(o.source_listing_id) }))
      if (remove.length) {
        await api.mergeDuplicates({ source: keep.source, source_listing_id: String(keep.source_listing_id) }, remove)
      }
    }
    await loadDuplicates()
  } catch (cause) {
    dupActionError.value = cause.message || 'Some duplicate groups could not be merged. Refresh the groups before trying again.'
    await loadDuplicates()
  } finally {
    dupBusy.value = false
  }
}

// ── stale translations ────────────────────────────────────────────────────────
const staleListings = ref([])
const staleLoading = ref(false)
const staleError = ref('')
const staleLoaded = ref(false)
const retranslating = ref(false)
const staleSelected = ref(new Set())
const stalePostcode = ref('')

const stalePostcodes = computed(() => [...new Set(staleListings.value.map(l => l.postcode).filter(Boolean))].sort())
const filteredStaleListings = computed(() => stalePostcode.value
  ? staleListings.value.filter(l => String(l.postcode) === stalePostcode.value)
  : staleListings.value)

function staleKey(l) { return `${l.source}::${l.source_listing_id}` }

const allSelected = computed(() =>
  filteredStaleListings.value.length > 0 && filteredStaleListings.value.every(l => staleSelected.value.has(staleKey(l)))
)

function toggleSelectAll() {
  if (allSelected.value) {
    const selected = new Set(staleSelected.value)
    filteredStaleListings.value.forEach(l => selected.delete(staleKey(l)))
    staleSelected.value = selected
  } else {
    staleSelected.value = new Set([...staleSelected.value, ...filteredStaleListings.value.map(staleKey)])
  }
}

function toggleOne(l) {
  const s = new Set(staleSelected.value)
  const k = staleKey(l)
  if (s.has(k)) s.delete(k)
  else s.add(k)
  staleSelected.value = s
}

async function loadStale() {
  staleLoading.value = true
  staleError.value = ''
  staleSelected.value = new Set()
  try {
    const r = await api.listStale()
    const ids = r.listings.map(l => ({ source: l.source, source_listing_id: l.source_listing_id }))
    staleListings.value = ids.length ? await api.getListingsBatch(ids) : []
    staleLoaded.value = true
  } catch (cause) {
    staleError.value = cause.message || 'Could not load stale listings.'
  }
  staleLoading.value = false
}

async function retranslateAll() {
  retranslating.value = true
  try { await api.translateStale() } catch {}
  retranslating.value = false
}

async function retranslateSelected() {
  const selected = staleListings.value.filter(l => staleSelected.value.has(staleKey(l)))
  if (!selected.length) return
  retranslating.value = true
  try {
    await api.translateSelected(selected.map(l => ({ source: l.source, source_listing_id: l.source_listing_id })))
  } catch {}
  retranslating.value = false
}

const translatingId = ref(null)

async function refreshStaleCard(source_listing_id) {
  if (!staleLoaded.value) return
  const existing = staleListings.value.find(l => String(l.source_listing_id) === String(source_listing_id))
  if (!existing) return
  try {
    const fresh = await api.getListingsBatch([{ source: existing.source, source_listing_id: existing.source_listing_id }])
    if (fresh && fresh.length) {
      const idx = staleListings.value.findIndex(l => String(l.source_listing_id) === String(source_listing_id))
      if (idx !== -1) staleListings.value[idx] = fresh[0]
    }
  } catch {}
}

// When translation_current changes, the previous listing just finished — refresh it in place
watch(() => props.collectionState?.translation_current, async (cur, prev) => {
  translatingId.value = cur || null
  if (prev) await refreshStaleCard(prev)
})

// When translation fully finishes, refresh the last card and clear spinner
watch(() => props.collectionState?.translating, async (active, wasActive) => {
  if (!wasActive || active) return
  const last = translatingId.value
  translatingId.value = null
  if (last) await refreshStaleCard(last)
})

function onUpdated() {}

const staleOpen = ref(true)
const dupOpen = ref(true)
const histOpen = ref(true)
</script>

<template>
  <section class="tools-view">
    <h1 class="tools-title">Tools</h1>

    <!-- Stale translations -->
    <div class="tools-section">
      <div class="tools-section-header tools-section-toggle" @click="staleOpen = !staleOpen">
        <div>
          <h2>Stale translations <span class="section-count" v-if="staleLoaded">({{ filteredStaleListings.length }}<template v-if="stalePostcode"> / {{ staleListings.length }}</template>)</span></h2>
          <p>Listings where the English description is missing, identical to Dutch, or still contains Dutch text.</p>
        </div>
        <div class="tools-actions" @click.stop>
          <button class="btn btn-secondary" :disabled="staleLoading" @click="loadStale">
            {{ staleLoading ? 'Checking…' : staleLoaded ? 'Refresh' : 'Show stale' }}
          </button>
          <template v-if="staleLoaded && staleListings.length">
            <button v-if="staleSelected.size > 0" class="btn btn-primary" :disabled="retranslating" @click="retranslateSelected">
              {{ retranslating ? 'Queued…' : `Translate selected (${staleSelected.size})` }}
            </button>
            <button v-else class="btn btn-secondary" :disabled="retranslating" @click="retranslateAll">
              {{ retranslating ? 'Queued…' : `Re-translate all (${staleListings.length})` }}
            </button>
          </template>
          <span :class="['section-chevron', { open: staleOpen }]">▼</span>
        </div>
      </div>
      <template v-if="staleOpen">
      <LoadingSpinner v-if="staleLoading" label="Checking stale translations" />
      <div v-else-if="staleError" class="data-error">{{ staleError }}</div>
      <div v-else-if="staleLoaded && !staleListings.length" class="empty">All translations look good.</div>
      <template v-else-if="staleLoaded">
        <label class="filter-field stale-postcode-filter">
          <span>Filter by postcode</span>
          <select v-model="stalePostcode">
            <option value="">All postcodes</option>
            <option v-for="postcode in stalePostcodes" :key="postcode" :value="String(postcode)">{{ postcode }}</option>
          </select>
        </label>
        <div class="stale-select-bar">
          <label class="stale-select-all">
            <input type="checkbox" :checked="allSelected" @change="toggleSelectAll" />
            {{ allSelected ? 'Deselect all' : 'Select all' }}
          </label>
          <span v-if="staleSelected.size" class="stale-select-count">{{ staleSelected.size }} selected</span>
        </div>
        <div v-if="!filteredStaleListings.length" class="empty">No stale translations for this postcode.</div>
        <div v-else class="cards-grid">
          <div v-for="l in filteredStaleListings" :key="l.url" class="stale-card-wrap">
            <div v-if="translatingId === l.source_listing_id" class="stale-translating-overlay">
              <span class="translation-spinner" style="font-size:1.6rem;color:#A78BFA">⟳</span>
              <span style="font-size:0.75rem;color:#C4B5FD;margin-top:0.3rem">Translating…</span>
            </div>
            <PropertyCard
              :listing="l"
              :is-checked="staleSelected.has(staleKey(l))"
              :style="translatingId === l.source_listing_id ? 'opacity:0.4;pointer-events:none' : ''"
              @toggle-select="toggleOne(l)"
              @updated="onUpdated"
            />
          </div>
        </div>
      </template>
      </template>
    </div>

    <!-- Duplicates -->
    <div class="tools-section">
      <div class="tools-section-header tools-section-toggle" @click="dupOpen = !dupOpen">
        <div>
          <h2>Possible duplicates <span class="section-count" v-if="dupLoaded">({{ duplicates.length }})</span></h2>
          <p>Listings grouped when address, postcode, price, and surface match.</p>
        </div>
        <div class="tools-actions" @click.stop>
          <button class="btn btn-secondary" :disabled="dupLoading || dupBusy" @click="loadDuplicates">
            {{ dupLoading ? 'Checking…' : dupLoaded ? 'Refresh' : 'Show duplicates' }}
          </button>
          <template v-if="dupLoaded && duplicates.length">
            <button class="btn btn-primary" :disabled="dupBusy" @click="keepAllSelected">{{ dupBusy ? 'Working…' : `Keep selected (${duplicates.length})` }}</button>
            <button class="btn btn-secondary" :disabled="dupBusy" @click="mergeAllSelected">{{ dupBusy ? 'Working…' : `Merge all (${duplicates.length})` }}</button>
          </template>
          <span :class="['section-chevron', { open: dupOpen }]">▼</span>
        </div>
      </div>
      <template v-if="dupOpen">
        <div v-if="dupActionError" class="data-error" role="alert">{{ dupActionError }}</div>
        <LoadingSpinner v-if="dupLoading" label="Checking duplicates" />
        <div v-else-if="dupError" class="data-error">{{ dupError }}</div>
        <div v-else-if="dupLoaded && !duplicates.length" class="empty">No possible duplicates found.</div>
        <DuplicateGroup
          v-for="(group, i) in duplicates"
          v-else-if="dupLoaded"
          :key="group.canonical.url"
          :group="group"
          :model-value="dupSelections[i] || ''"
          @update:model-value="dupSelections[i] = $event"
          @changed="loadDuplicates"
        />
      </template>
    </div>

    <!-- History -->
    <div class="tools-section">
      <div class="tools-section-header tools-section-toggle" @click="histOpen = !histOpen">
        <div>
          <h2>Collection history <span class="section-count" v-if="histLoaded">({{ runs.length }})</span></h2>
          <p>Past scraping runs and the listings they saved.</p>
        </div>
        <div class="tools-actions" @click.stop>
          <button class="btn btn-secondary" :disabled="histLoading" @click="loadHistory">
            {{ histLoading ? 'Loading…' : histLoaded ? 'Refresh' : 'Show history' }}
          </button>
          <span :class="['section-chevron', { open: histOpen }]">▼</span>
        </div>
      </div>
      <template v-if="histOpen">
      <LoadingSpinner v-if="histLoading" label="Loading history" />
      <div v-else-if="histError" class="data-error" role="alert"><span>{{ histError }}</span><button type="button" class="btn btn-secondary btn-sm" @click="loadHistory">Try again</button></div>
      <div v-else-if="histLoaded && !runs.length" class="empty">No runs yet.</div>
      <div v-else-if="histLoaded">
        <div v-for="run in runs" :key="run.id" class="run-item">
          <button class="run-header" type="button" :aria-expanded="expanded.has(run.id)" :aria-controls="`manage-run-body-${run.id}`" @click="toggleRun(run.id)">
            <div class="run-status-dot" :style="{ background: statusInfo(run.status).dot }"></div>
            <span class="run-id">Run #{{ run.id }}</span>
            <span class="run-time">{{ fmtTime(run.started_at) }}</span>
            <span class="run-status-text" :style="{ color: statusInfo(run.status).color }">{{ statusInfo(run.status).label }}</span>
            <span :class="['run-chevron', { open: expanded.has(run.id) }]">▼</span>
          </button>
          <div v-if="expanded.has(run.id)" :id="`manage-run-body-${run.id}`" class="run-body">
            <div class="run-sources">
              <div v-for="s in run.sources" :key="s.source" class="run-source-item">
                <div class="source-dot" :style="{ background: s.status === 'ok' ? '#039855' : s.status === 'empty' ? '#D97706' : '#DC2626' }"></div>
                <strong>{{ s.source }}</strong>&nbsp;— {{ s.status === 'empty' ? 'found nothing, check this portal' : `${s.count} saved` }}
              </div>
            </div>
            <div v-if="runErrors[run.id]" class="data-error" role="alert"><span>{{ runErrors[run.id] }}</span><button type="button" class="btn btn-secondary btn-sm" @click="loadRunListings(run.id)">Try again</button></div>
            <div v-else-if="!runListings[run.id]" style="font-size:0.8rem;color:#667085">Loading…</div>
            <div v-else-if="!runListings[run.id].length" class="empty" style="padding:0.5rem 0">Nothing saved in this run.</div>
            <table v-else class="run-table">
              <thead>
                <tr><th>Name / URL</th><th>Price</th><th>Type</th><th>Post</th><th>m²</th><th>Beds</th><th>EPC</th><th>Portal</th></tr>
              </thead>
              <tbody>
                <tr v-for="l in runListings[run.id]" :key="l.url">
                  <td><a :href="l.url" target="_blank">{{ ((l.name || l.address || l.street || l.url || '').slice(0, 40) + (((l.name || l.url || '').length > 40) ? '…' : '')) }}</a></td>
                  <td>{{ fmtPrice(l.price) }}</td>
                  <td>{{ (l.property_type || '').replace(/^\w/, c => c.toUpperCase()) }}</td>
                  <td>{{ l.postcode || '—' }}</td>
                  <td>{{ l.surface_area || '?' }}</td>
                  <td>{{ l.bedrooms || '?' }}</td>
                  <td>{{ l.epc_score || '—' }}</td>
                  <td>{{ l.source || '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
      </template>
    </div>
  </section>
</template>
