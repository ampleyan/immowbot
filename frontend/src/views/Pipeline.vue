<script setup>
import { PIPELINE_STATUSES, ACTIVE_STATUSES } from '../statuses.js'
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '../api.js'
import { formatListingAddress } from './listingUtils.js'
import LoadingSpinner from '../components/LoadingSpinner.vue'

const props = defineProps({ rental: Boolean })

const statuses = PIPELINE_STATUSES
const listings = ref([])
const loading = ref(false)
const error = ref('')
const saving = ref('')

const columns = computed(() => statuses.map(status => ({
  status,
  listings: listings.value.filter(listing => (listing._workflow?.status || 'New') === status),
})))

const showRejected = ref(false)
const rejectedCount = computed(() => columns.value.find(column => column.status === 'Rejected')?.listings.length || 0)
const visibleColumns = computed(() => columns.value.filter(column => showRejected.value || column.status !== 'Rejected'))
const boardEmpty = computed(() => columns.value.every(column => !column.listings.length))
const phoneStatus = ref('')
const shownStatus = computed(() => visibleColumns.value.some(column => column.status === phoneStatus.value) ? phoneStatus.value : visibleColumns.value[0]?.status || '')
const activeCount = computed(() => listings.value.filter(listing => ACTIVE_STATUSES.includes(listing._workflow?.status)).length)

async function load() {
  loading.value = true
  error.value = ''
  try {
    listings.value = await api.listings(props.rental)
  } catch (cause) {
    error.value = cause.message || 'Could not load the pipeline.'
  }
  loading.value = false
}

async function saveStatus(listing) {
  const key = `${listing.source}:${listing.source_listing_id}`
  saving.value = key
  error.value = ''
  try {
    const workflow = await api.saveWorkflow(listing.source, String(listing.source_listing_id), { ...(listing._workflow || {}), status: listing._workflow?.status || 'New' })
    listing._workflow = { ...listing._workflow, ...workflow }
  } catch (cause) {
    error.value = cause.message || 'Could not save the pipeline status.'
  }
  saving.value = ''
}

function price(listing) {
  return listing.price ? `€${Math.round(listing.price).toLocaleString('nl-BE')}` : 'Price unavailable'
}

function agentMailto(listing) {
  const email = listing.agent_email
  if (!email) return null
  const address = formatListingAddress(listing)
  const price = listing.price ? `€${Math.round(listing.price).toLocaleString('nl-BE')}` : ''
  const offer = props.rental ? 'te huur' : 'te koop'
  const subject = `${offer} - ${address}`
  const body = [
    `Goedag,`,
    ``,
    `Ik ben geïnteresseerd in uw eigendom ${offer} aan ${address}${price ? ` (${price})` : ''}.`,
    listing.url ? `${listing.url}` : '',
    ``,
    `Zou het mogelijk zijn een afspraak te maken voor een bezichtiging?`,
    ``,
    `Met vriendelijke groeten,`,
  ].filter(line => line !== null).join('\n')
  return `mailto:${email}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`
}

const ratingHover = reactive({})
const noteOpen = reactive({})
const noteDraft = reactive({})
const noteSaving = ref('')

async function setRating(listing, n) {
  const current = listing._workflow?.rating || 0
  const next = current === n ? null : n
  listing._workflow = { ...(listing._workflow || {}), rating: next }
  try {
    await api.saveWorkflow(listing.source, String(listing.source_listing_id), listing._workflow)
  } catch {}
}

function toggleNote(listing) {
  const key = listing.url
  noteOpen[key] = !noteOpen[key]
  if (noteOpen[key]) noteDraft[key] = listing._note || ''
}

async function saveNote(listing) {
  const key = listing.url
  noteSaving.value = key
  error.value = ''
  try {
    const note = (noteDraft[key] || '').trim()
    await api.saveNote(listing.source, String(listing.source_listing_id), note)
    listing._note = note
    noteOpen[key] = false
  } catch (cause) {
    error.value = cause.message || 'Could not save the note.'
  }
  noteSaving.value = ''
}

const imgIdx = reactive({})

function pipelineImages(listing) {
  const d = listing.all_property_details || {}
  const seen = new Set()
  return [
    listing.image_url_1, listing.image_url_2,
    d['Image 1 URL'], d['Image 2 URL'], d['Image 3 URL'],
    ...(Array.isArray(listing.images) ? listing.images : []),
  ].filter(u => typeof u === 'string' && u.startsWith('http') && !seen.has(u) && seen.add(u))
}

function stepPipelineImg(url, dir, e) {
  e.stopPropagation()
  e.preventDefault()
  const imgs = pipelineImages(listings.value.find(l => l.url === url) || {})
  imgIdx[url] = ((imgIdx[url] || 0) + dir + imgs.length) % imgs.length
}

onMounted(load)
</script>

<template>
  <section class="pipeline-view">
    <div class="pipeline-heading">
      <div>
        <p class="pipeline-kicker">Decision workspace</p>
        <h1>{{ rental ? 'Rental pipeline' : 'Property pipeline' }}</h1>
        <p class="pipeline-summary">{{ activeCount }} active {{ activeCount === 1 ? 'property' : 'properties' }} in progress</p>
      </div>
      <div class="pipeline-heading-actions">
        <button class="btn btn-secondary" type="button" :aria-pressed="showRejected" @click="showRejected = !showRejected">{{ showRejected ? 'Hide rejected' : `Rejected (${rejectedCount})` }}</button>
        <button class="btn btn-secondary" type="button" :disabled="loading" @click="load">{{ loading ? 'Refreshing…' : 'Refresh pipeline' }}</button>
      </div>
    </div>

    <div v-if="error" class="data-error" role="alert">{{ error }}<button class="btn btn-ghost btn-sm" type="button" @click="load">Retry</button></div>
    <LoadingSpinner v-if="loading && !listings.length" label="Loading pipeline" />
    <div v-else-if="boardEmpty && !error" class="pipeline-empty">
      <p><strong>Nothing in your pipeline yet.</strong></p>
      <p>Mark a listing as Interested and it will show up here.</p>
      <RouterLink class="btn btn-primary" :to="rental ? '/rent' : '/active'">Go to listings</RouterLink>
    </div>
    <template v-else>
    <div class="pipeline-phone-tabs" role="tablist" aria-label="Pipeline status">
      <button v-for="column in visibleColumns" :key="column.status" type="button" role="tab" :aria-selected="shownStatus === column.status" :class="{ active: shownStatus === column.status }" @click="phoneStatus = column.status">{{ column.status }} <span>{{ column.listings.length }}</span></button>
    </div>
    <div class="pipeline-board" aria-label="Property pipeline board">
      <article v-for="column in visibleColumns" :key="column.status" :class="['pipeline-column', { 'pipeline-column-offscreen': shownStatus !== column.status }]">
        <header class="pipeline-column-header">
          <div><h2>{{ column.status }}</h2><span>{{ column.listings.length }}</span></div>
          <div class="pipeline-column-rule" :class="`pipeline-rule-${column.status.toLowerCase().replaceAll(' ', '-')}`"></div>
        </header>
        <div v-if="!column.listings.length" class="pipeline-column-empty">No properties here</div>
        <div v-for="listing in column.listings" :key="listing.url" class="pipeline-card">
          <div v-if="pipelineImages(listing).length" class="pipeline-card-image">
            <a :href="listing.url" target="_blank" rel="noopener noreferrer">
              <img :src="pipelineImages(listing)[imgIdx[listing.url] || 0]" :alt="formatListingAddress(listing)" loading="lazy" />
            </a>
            <template v-if="pipelineImages(listing).length > 1">
              <button class="card-carousel-btn card-carousel-prev" aria-label="Previous property photo" @click="stepPipelineImg(listing.url, -1, $event)">‹</button>
              <button class="card-carousel-btn card-carousel-next" aria-label="Next property photo" @click="stepPipelineImg(listing.url, 1, $event)">›</button>
              <div class="card-carousel-dots">
                <i v-for="(_, i) in pipelineImages(listing)" :key="i" :class="['card-carousel-dot', { active: i === (imgIdx[listing.url] || 0) }]"></i>
              </div>
            </template>
          </div>
          <div class="pipeline-card-content">
            <a class="pipeline-card-address" :href="listing.url" target="_blank" rel="noopener noreferrer">{{ formatListingAddress(listing) }}</a>
            <div class="pipeline-card-price">{{ price(listing) }}{{ rental && listing.price ? ' / month' : '' }}</div>
            <div class="pipeline-card-meta"><span>{{ listing.source || 'Unknown portal' }}</span><span v-if="listing.bedrooms">{{ listing.bedrooms }} bd</span><span v-if="listing.surface_area">{{ Math.round(listing.surface_area) }} m²</span></div>
            <span v-if="listing.under_option" class="pill pill-yellow">under option</span>
            <div class="pipeline-rating" @mouseleave="ratingHover[listing.url] = 0" @click.stop>
              <button v-for="n in 5" :key="n" :class="['rating-star', { filled: n <= (ratingHover[listing.url] || listing._workflow?.rating || 0) }]" @mouseenter="ratingHover[listing.url] = n" @click="setRating(listing, n)" :aria-pressed="n === listing._workflow?.rating" :aria-label="`Rate ${n} out of 5 stars`" :title="`${n} star${n > 1 ? 's' : ''}`">★</button>
            </div>
            <div v-if="listing._note" class="pipeline-note">{{ listing._note.length > 90 ? listing._note.slice(0, 90).trimEnd() + '…' : listing._note }}</div>
            <div v-if="noteOpen[listing.url]" class="pipeline-note-editor">
              <textarea v-model="noteDraft[listing.url]" class="pipeline-note-input" rows="3" placeholder="Add a note…" @click.stop></textarea>
              <div class="pipeline-note-actions">
                <button class="btn btn-ghost btn-sm" type="button" @click="noteOpen[listing.url] = false">Cancel</button>
                <button class="btn btn-primary btn-sm pipeline-note-save" type="button" :disabled="noteSaving === listing.url" @click="saveNote(listing)">{{ noteSaving === listing.url ? 'Saving…' : 'Save note' }}</button>
              </div>
            </div>
            <div v-if="listing._workflow?.next_follow_up_date" class="pipeline-follow-up">Follow-up {{ listing._workflow.next_follow_up_date }}</div>
            <div v-if="listing.agent_name || listing.agent_phone || listing.agent_email" class="pipeline-agent">
              <span v-if="listing.agent_name" class="pipeline-agent-name">{{ listing.agent_name }}</span>
              <a v-if="listing.agent_phone" class="pipeline-agent-contact" :href="`tel:${listing.agent_phone}`">{{ listing.agent_phone }}</a>
              <a v-if="listing.agent_email" class="pipeline-agent-contact" :href="agentMailto(listing)">{{ listing.agent_email }}</a>
            </div>
            <div class="pipeline-card-controls">
              <button class="btn btn-ghost btn-sm pipeline-note-toggle" type="button" aria-label="Add note" @click="toggleNote(listing)">{{ noteOpen[listing.url] ? '×' : 'Note' }}</button>
              <select v-model="listing._workflow.status" aria-label="Pipeline status" @change="saveStatus(listing)">
                <option v-for="status in statuses" :key="status">{{ status }}</option>
              </select>
              <span v-if="saving === `${listing.source}:${listing.source_listing_id}`" class="pipeline-saving">Saving…</span>
            </div>
          </div>
        </div>
      </article>
    </div>
    </template>
  </section>
</template>
