<script setup>
import { LIKED_STATUSES as LIKED_STATUS_LIST } from '../statuses.js'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { formatListingAddress } from '../views/listingUtils.js'
import { scoreBand, scoreColor } from '../views/scorePresentation.js'

const mapHeight = ref(parseInt(localStorage.getItem('map-height') || '480'))
const mapWrap = ref(null)

// Marker style: 'pill' (price only) or 'card' (photo, price, facts, score). Cards only draw when few listings are in view.
const CARD_LIMIT = 12
const CARD_CELL_PX = 150 // cards are wider than pills, so group more aggressively to avoid overlap
const markerStyle = ref(localStorage.getItem('map-marker-style') === 'card' ? 'card' : 'pill')
const cardsCapped = ref(false)
let cardsActive = false
function setMarkerStyle(style) {
  markerStyle.value = style
  localStorage.setItem('map-marker-style', style)
  drawMarkers()
}

function startResize(e) {
  e.preventDefault()
  const startY = e.clientY
  const startH = mapHeight.value
  function onMove(ev) {
    const h = Math.max(160, Math.min(700, startH + ev.clientY - startY))
    mapHeight.value = h
    if (map) map.invalidateSize()
  }
  function onUp() {
    localStorage.setItem('map-height', String(mapHeight.value))
    window.removeEventListener('mousemove', onMove)
    window.removeEventListener('mouseup', onUp)
  }
  window.addEventListener('mousemove', onMove)
  window.addEventListener('mouseup', onUp)
}
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

const props = defineProps({
  listings: { type: Array, default: () => [] },
  focusUrl: { type: String, default: null },
  onlyFocused: { type: Boolean, default: false },
  compact: { type: Boolean, default: false },
  quiet: { type: Boolean, default: false },
})
const emit = defineEmits(['select', 'bounds-change'])

const mapElement = ref(null)
let map = null
let markerLayer = null
let viewportInitialized = false
let lastSignature = ''
let visibleListings = []
let focusedMarker = null

function qualityLabel(listing) {
  if (listing._score == null) return listing._exclusions?.length ? 'Excluded' : 'Not scored'
  return scoreBand(listing._score)?.label || 'Not scored'
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#039;' })[char])
}

function mappableListings() {
  return props.listings.filter(listing => listing.latitude !== null && listing.latitude !== undefined && listing.latitude !== '' && listing.longitude !== null && listing.longitude !== undefined && listing.longitude !== '' && Number.isFinite(Number(listing.latitude)) && Number.isFinite(Number(listing.longitude)))
}

function imageUrls(listing) {
  const details = listing.all_property_details || {}
  const seen = new Set()
  const all = [
    listing.image_url_1, listing.image_url_2,
    details['Image 1 URL'], details['Image 2 URL'], details['Image 3 URL'],
    ...(Array.isArray(listing.images) ? listing.images : []),
  ]
  return all.filter(url => typeof url === 'string' && url.startsWith('http') && !seen.has(url) && seen.add(url))
}

function shortDescription(listing) {
  const text = String(listing.description_english || '').replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim()
  return text.length > 180 ? `${text.slice(0, 180).trimEnd()}…` : text
}

function popupHtml(listing) {
  const imgs = imageUrls(listing)
  const imageMarkup = imgs.length
    ? `<div class="map-popup-carousel-wrap"><img src="${escapeHtml(imgs[0])}" alt="Property photo" referrerpolicy="no-referrer" class="map-popup-image" data-imgs="${escapeHtml(JSON.stringify(imgs))}" data-idx="0">${imgs.length > 1 ? `<button class="map-popup-nav map-popup-prev" data-dir="-1">‹</button><button class="map-popup-nav map-popup-next" data-dir="1">›</button><span class="map-popup-img-count">1 / ${imgs.length}</span>` : ''}</div>`
    : '<div class="map-popup-image map-popup-image-empty">No photo available</div>'
  const score = listing._score === null || listing._score === undefined ? (listing._exclusions?.length ? 'Excluded' : 'Score unavailable') : `Score ${Math.round(listing._score)} / 100`
  const facts = [
    listing.surface_area ? `${escapeHtml(listing.surface_area)} m²` : '',
    listing.bedrooms ? `${escapeHtml(listing.bedrooms)} beds` : '',
    listing.epc_score ? `EPC ${escapeHtml(listing.epc_score)}` : '',
  ].filter(Boolean).join(' · ')
  const description = shortDescription(listing)
  return `<div class="map-popup"><div class="map-popup-accent" style="background:${scoreColor(listing._score)}"></div>${imageMarkup}<div class="map-popup-body"><div class="map-popup-title">${escapeHtml(formatListingAddress(listing))}</div><div class="map-popup-subtitle">${escapeHtml(listing.property_type || 'Property')}</div><div class="map-popup-price">€${Math.round(listing.price || 0).toLocaleString('nl-BE')}${listing.transaction_type === 'rent' ? ' / month' : ''}</div><div class="map-popup-score" style="color:${scoreColor(listing._score)}">${escapeHtml(qualityLabel(listing))} · ${escapeHtml(score)}</div>${facts ? `<div class="map-popup-facts">${facts}</div>` : ''}${description ? `<div class="map-popup-description">${escapeHtml(description)}</div>` : ''}<button type="button" data-listing-url="${escapeHtml(listing.url)}">View full details</button></div></div>`
}

const LIKED_STATUSES = new Set(LIKED_STATUS_LIST)

function listingStatus(listing) {
  return listing._workflow?.status || 'New'
}

function listingSignature(listings) {
  return `${props.focusUrl || ''}|${props.onlyFocused}|${listings.map(listing => [listing.url, listing.latitude, listing.longitude, listing._score, listing.image_url_1, listingStatus(listing), listing._workflow?.rating].join('|')).join(';;')}`
}

const CLUSTER_CELL_PX = 64

function priceLabel(listing) {
  if (!listing.price) return '—'
  return listing.transaction_type === 'rent'
    ? `€${Math.round(listing.price).toLocaleString('nl-BE')}`
    : `€${Math.round(listing.price / 1000)}k`
}

function pillHtml(listing, focused) {
  const color = scoreColor(listing._score)
  const liked = LIKED_STATUSES.has(listingStatus(listing)) ? '<b aria-hidden="true">♥</b>' : ''
  return `<div class="map-pill${focused ? ' map-pill-focused' : ''}" style="--accent:${color}">${liked}${escapeHtml(priceLabel(listing))}</div>`
}

function cardHtml(listing, focused) {
  const color = scoreColor(listing._score)
  const photo = imageUrls(listing)[0]
  const score = listing._score == null ? '—' : Math.round(listing._score)
  const facts = [listing.bedrooms ? `${listing.bedrooms} bd` : '', listing.surface ? `${Math.round(listing.surface)} m²` : ''].filter(Boolean).join(' · ')
  const price = listing.price ? `€${Math.round(listing.price).toLocaleString('nl-BE')}${listing.transaction_type === 'rent' ? '/mo' : ''}` : '—'
  const image = photo
    ? `<img src="${escapeHtml(photo)}" alt="" referrerpolicy="no-referrer" loading="lazy">`
    : '<span class="map-card-nophoto" aria-hidden="true">🏠</span>'
  return `<div class="map-card${focused ? ' map-card-focused' : ''}" style="--accent:${color}"><div class="map-card-photo">${image}<span class="map-card-score">${score}</span></div><div class="map-card-body"><strong>${escapeHtml(price)}</strong>${facts ? `<span>${escapeHtml(facts)}</span>` : ''}</div></div>`
}

function houseHtml(listing) {
  const accessibleLabel = listing._score == null ? 'Not scored' : `Score ${Math.round(listing._score)} out of 100, ${qualityLabel(listing)}`
  return `<div class="map-house-marker" style="--accent:${scoreColor(listing._score)}" aria-label="${escapeHtml(`${formatListingAddress(listing)}. ${accessibleLabel}`)}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z"/></svg></div>`
}

function bindPopup(marker, listing) {
  marker.bindPopup(popupHtml(listing), { closeButton: true, maxWidth: 380, minWidth: 320 })
  marker.on('popupopen', event => {
    const popupEl = event.popup.getElement()
    popupEl?.querySelector('[data-listing-url]')?.addEventListener('click', () => emit('select', listing.url))
    const carouselImg = popupEl?.querySelector('.map-popup-image[data-imgs]')
    if (!carouselImg) return
    const allImgs = JSON.parse(carouselImg.dataset.imgs || '[]')
    const counter = popupEl.querySelector('.map-popup-img-count')
    popupEl.querySelectorAll('.map-popup-nav').forEach(btn => {
      L.DomEvent.disableClickPropagation(btn)
      btn.addEventListener('click', () => {
        const idx = (parseInt(carouselImg.dataset.idx) + parseInt(btn.dataset.dir) + allImgs.length) % allImgs.length
        carouselImg.src = allImgs[idx]
        carouselImg.dataset.idx = idx
        if (counter) counter.textContent = `${idx + 1} / ${allImgs.length}`
      })
    })
  })
}

function singleMarker(listing) {
  const dimmed = !!props.focusUrl && listing.url !== props.focusUrl
  const focused = !!props.focusUrl && !dimmed
  const asCard = cardsActive && !dimmed
  const size = dimmed ? [30, 30] : asCard ? [148, 112] : [64, 26]
  const marker = L.marker([Number(listing.latitude), Number(listing.longitude)], {
    icon: L.divIcon({
      className: `map-card-marker${dimmed ? ' map-card-marker-mini' : ''}`,
      html: dimmed ? houseHtml(listing) : asCard ? cardHtml(listing, focused) : pillHtml(listing, focused),
      iconSize: size,
      iconAnchor: [size[0] / 2, size[1] / 2],
    }),
    title: `${formatListingAddress(listing)}${listing._score == null ? '' : ` — ${Math.round(listing._score)} / 100, ${qualityLabel(listing)}`}`,
    zIndexOffset: focused ? 1000 : Math.round(listing._score || 0),
  })
  bindPopup(marker, listing)
  return marker
}

function clusterMarker(group) {
  const best = group.reduce((top, item) => ((item._score ?? -1) > (top._score ?? -1) ? item : top), group[0])
  const lat = group.reduce((sum, item) => sum + Number(item.latitude), 0) / group.length
  const lng = group.reduce((sum, item) => sum + Number(item.longitude), 0) / group.length
  const marker = L.marker([lat, lng], {
    icon: L.divIcon({
      className: 'map-card-marker',
      html: `<div class="map-cluster" style="--accent:${scoreColor(best._score)}">${group.length}</div>`,
      iconSize: [40, 40],
      iconAnchor: [20, 20],
    }),
    title: `${group.length} listings here${best._score == null ? '' : `, best score ${Math.round(best._score)} / 100`}. Select to zoom in.`,
    zIndexOffset: 500,
  })
  marker.on('click', () => {
    const lats = group.map(item => Number(item.latitude))
    const lngs = group.map(item => Number(item.longitude))
    const spread = Math.max(...lats) - Math.min(...lats) + Math.max(...lngs) - Math.min(...lngs)
    if (spread < 0.00005 || map.getZoom() >= map.getMaxZoom() - 1) {
      const rows = group.map((item, index) => `<li><button type="button" data-index="${index}"><strong>${escapeHtml(priceLabel(item))}${item.transaction_type === 'rent' ? '/mo' : ''}</strong> ${escapeHtml(formatListingAddress(item))}</button></li>`).join('')
      const popup = L.popup({ maxWidth: 320 }).setLatLng(marker.getLatLng()).setContent(`<ul class="map-cluster-list">${rows}</ul>`).openOn(map)
      popup.getElement()?.querySelectorAll('[data-index]').forEach(button => {
        button.addEventListener('click', () => { map.closePopup(); emit('select', group[Number(button.dataset.index)].url) })
      })
      return
    }
    map.fitBounds(L.latLngBounds(group.map(item => [Number(item.latitude), Number(item.longitude)])), { padding: [48, 48], maxZoom: map.getMaxZoom() - 1 })
  })
  return marker
}

function drawMarkers() {
  if (!map || !markerLayer) return
  markerLayer.clearLayers()
  const zoom = map.getZoom()
  const inView = map.getBounds()
  const inViewCount = visibleListings.filter(l => inView.contains([Number(l.latitude), Number(l.longitude)])).length
  cardsActive = markerStyle.value === 'card' && inViewCount > 0 && inViewCount <= CARD_LIMIT
  cardsCapped.value = markerStyle.value === 'card' && !cardsActive && inViewCount > CARD_LIMIT
  const cells = new Map()
  let focused = null
  for (const listing of visibleListings) {
    if (props.focusUrl && listing.url === props.focusUrl) { focused = listing; continue }
    const point = map.project([Number(listing.latitude), Number(listing.longitude)], zoom)
    const cell = cardsActive ? CARD_CELL_PX : CLUSTER_CELL_PX
    const key = `${Math.floor(point.x / cell)}:${Math.floor(point.y / cell)}`
    if (!cells.has(key)) cells.set(key, [])
    cells.get(key).push(listing)
  }
  for (const group of cells.values()) {
    (group.length === 1 || props.focusUrl ? group.map(singleMarker) : [clusterMarker(group)]).forEach(marker => marker.addTo(markerLayer))
  }
  if (focused) {
    const marker = singleMarker(focused)
    marker.addTo(markerLayer)
    focusedMarker = marker
  }
}

function renderMarkers() {
  if (!map || !markerLayer) return
  const availableMarkers = mappableListings()
  const focusedListing = availableMarkers.find(listing => listing.url === props.focusUrl)
  const markers = props.onlyFocused && focusedListing ? [focusedListing] : availableMarkers
  const signature = listingSignature(markers)
  if (signature === lastSignature) return
  lastSignature = signature
  visibleListings = markers
  const bounds = markers.map(listing => [Number(listing.latitude), Number(listing.longitude)])
  if (!viewportInitialized && bounds.length === 1) map.setView(bounds[0], 13)
  if (!viewportInitialized && bounds.length > 1) map.fitBounds(bounds, { padding: [90, 90], maxZoom: 14 })
  if (bounds.length) viewportInitialized = true
  focusedMarker = null
  drawMarkers()
  if (focusedMarker) {
    map.setView(focusedMarker.getLatLng(), Math.max(map.getZoom(), 14), { animate: true })
    if (!props.quiet) focusedMarker.openPopup()
  }
}

function emitBounds() {
  if (!map) return
  const b = map.getBounds()
  emit('bounds-change', { north: b.getNorth(), south: b.getSouth(), east: b.getEast(), west: b.getWest() })
}

onMounted(() => {
  map = L.map(mapElement.value, { zoomControl: true })
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution: '&copy; OpenStreetMap contributors',
    maxZoom: 19,
  }).addTo(map)
  markerLayer = L.layerGroup().addTo(map)
  map.setView([50.85, 4.35], 8)
  map.on('moveend zoomend', emitBounds)
  map.on('zoomend', drawMarkers)
  map.on('moveend', () => {
    if (markerStyle.value !== 'card' || !visibleListings.length) return
    const inView = map.getBounds()
    const count = visibleListings.filter(l => inView.contains([Number(l.latitude), Number(l.longitude)])).length
    if ((count > 0 && count <= CARD_LIMIT) !== cardsActive) drawMarkers()
  })
  renderMarkers()
})

watch(() => [props.listings, props.focusUrl, props.onlyFocused], renderMarkers, { deep: true })

onBeforeUnmount(() => {
  map?.remove()
  map = null
  markerLayer = null
  viewportInitialized = false
  lastSignature = ''
})
</script>

<template>
  <div ref="mapWrap" class="map-wrap">
    <div ref="mapElement" class="listing-map" :style="{ height: compact ? 'clamp(240px, 32vh, 320px)' : mapHeight + 'px' }" aria-label="Property map"></div>
    <div class="map-legend" role="group" aria-label="Map score legend">
      <span><i class="legend-dot strong"></i> Strong match (75+)</span>
      <span><i class="legend-dot look"></i> Worth a look (55–74)</span>
      <span><i class="legend-dot review"></i> Review carefully (below 55)</span>
      <span><i class="legend-dot excluded"></i> Excluded</span>
    </div>
    <div class="map-style-toggle" role="group" aria-label="Marker style">
      <span v-if="cardsCapped" class="map-style-hint">Zoom in to see cards</span>
      <button type="button" :class="{ active: markerStyle === 'pill' }" :aria-pressed="markerStyle === 'pill'" @click="setMarkerStyle('pill')">Pills</button>
      <button type="button" :class="{ active: markerStyle === 'card' }" :aria-pressed="markerStyle === 'card'" @click="setMarkerStyle('card')">Cards</button>
    </div>
    <div v-if="!compact" class="map-resize-handle" @mousedown="startResize" title="Drag to resize map"></div>
  </div>
</template>
