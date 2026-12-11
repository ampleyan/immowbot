<script setup>
// One photo at a time with prev/next, swipe and arrow keys. Used on cards, in the
// detail view and in the full-screen viewer.
import { computed, ref, watch } from 'vue'

const props = defineProps({
  images: { type: Array, default: () => [] },
  modelValue: { type: Number, default: 0 },
  alt: { type: String, default: 'Property' },
  variant: { type: String, default: 'card' }, // card | detail | viewer
  openable: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue', 'open'])

const count = computed(() => props.images.length)
const index = computed(() => (count.value ? Math.min(Math.max(props.modelValue, 0), count.value - 1) : 0))
const current = computed(() => props.images[index.value])

function go(step) {
  if (count.value < 2) return
  emit('update:modelValue', (index.value + step + count.value) % count.value)
}

// Warm the neighbours so stepping feels instant without loading every photo up front.
const warmed = new Set()
function warm(i) {
  const url = props.images[(i + count.value) % count.value]
  if (!url || warmed.has(url)) return
  warmed.add(url)
  const img = new Image()
  img.decoding = 'async'
  img.src = url
}
const interacted = ref(false)
watch(index, i => {
  if (!interacted.value || count.value < 2) return
  warm(i + 1)
  warm(i - 1)
})
function onFirstInteraction() {
  if (interacted.value || count.value < 2) return
  interacted.value = true
  warm(index.value + 1)
  warm(index.value - 1)
}

// Horizontal swipe; vertical drags keep scrolling the page (touch-action: pan-y).
let startX = 0
let startY = 0
let tracking = false
let swiped = false
function onPointerDown(event) {
  if (event.pointerType === 'mouse' && event.button !== 0) return
  tracking = true
  swiped = false
  startX = event.clientX
  startY = event.clientY
  onFirstInteraction()
}
function onPointerUp(event) {
  if (!tracking) return
  tracking = false
  const dx = event.clientX - startX
  const dy = event.clientY - startY
  if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy) * 1.2) {
    swiped = true
    go(dx < 0 ? 1 : -1)
  }
}
function onImageClick(event) {
  if (swiped) {
    swiped = false
    event.stopPropagation()
    return
  }
  if (props.openable) emit('open', index.value)
}
function onKeydown(event) {
  if (event.key === 'ArrowRight') { event.preventDefault(); onFirstInteraction(); go(1) }
  else if (event.key === 'ArrowLeft') { event.preventDefault(); onFirstInteraction(); go(-1) }
  else if (props.openable && (event.key === 'Enter' || event.key === ' ') && event.target === event.currentTarget) {
    event.preventDefault()
    emit('open', index.value)
  }
}
</script>

<template>
  <div
    :class="['photo-carousel', `photo-carousel-${variant}`, { 'is-openable': openable }]"
    role="group"
    aria-roledescription="carousel"
    :aria-label="count > 1 ? `${alt} photos, ${index + 1} of ${count}` : `${alt} photo`"
    tabindex="0"
    @keydown="onKeydown"
    @pointerdown="onPointerDown"
    @pointerup="onPointerUp"
    @pointercancel="tracking = false"
    @mouseenter="onFirstInteraction"
    @focusin="onFirstInteraction"
  >
    <img
      v-if="current"
      :key="current"
      class="photo-carousel-img"
      :src="current"
      :alt="count > 1 ? `${alt}, photo ${index + 1} of ${count}` : alt"
      :loading="variant === 'card' ? 'lazy' : 'eager'"
      decoding="async"
      draggable="false"
      @click="onImageClick"
    />
    <template v-if="count > 1">
      <button class="photo-carousel-btn photo-carousel-prev" type="button" tabindex="-1" aria-label="Previous photo" @click.stop="go(-1)">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7" /></svg>
      </button>
      <button class="photo-carousel-btn photo-carousel-next" type="button" tabindex="-1" aria-label="Next photo" @click.stop="go(1)">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7" /></svg>
      </button>
      <span class="photo-carousel-count" aria-hidden="true">{{ index + 1 }} / {{ count }}</span>
    </template>
  </div>
</template>
