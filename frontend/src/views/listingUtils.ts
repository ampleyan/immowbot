type Listing = {
  url?: string
  source?: string
  source_listing_id?: string | number
  _score?: number | null
  price?: number
  surface_area?: number
  bedrooms?: number
  latitude?: number | string | null
  longitude?: number | string | null
  _first_seen_at?: string
  _last_updated_at?: string
  source_created_at?: string | null
  _note?: string
  construction_year?: number
  epc_score?: string
  _purchase_estimate?: { is_new_build?: boolean }
  image_url_1?: string | null
  image_url_2?: string | null
  images?: unknown[]
  all_property_details?: Record<string, unknown>
  _workflow?: { status?: string; next_follow_up_date?: string | null }
  _market_age?: { days: number; basis: 'listed' | 'tracked'; long: boolean } | null
}

const GROTE_MARKT = { lat: 51.2213, lon: 4.3997 }

function haversineKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const R = 6371
  const dLat = (lat2 - lat1) * Math.PI / 180
  const dLon = (lon2 - lon1) * Math.PI / 180
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) * Math.sin(dLon / 2) ** 2
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a))
}

const SORT_ACCESSORS: Record<string, (listing: Listing) => number> = {
  score: listing => listing._score ?? -Infinity,
  price: listing => listing.price ?? Infinity,
  priceHigh: listing => listing.price ?? -Infinity,
  surface: listing => listing.surface_area ?? -Infinity,
  bedrooms: listing => listing.bedrooms ?? -Infinity,
  dateAdded: listing => {
    const timestamp = listing._first_seen_at ? Date.parse(listing._first_seen_at) : NaN
    return Number.isFinite(timestamp) ? timestamp : -Infinity
  },
  lastUpdated: listing => {
    const timestamp = listing._last_updated_at ? Date.parse(listing._last_updated_at) : NaN
    return Number.isFinite(timestamp) ? timestamp : -Infinity
  },
  distance: listing => {
    const lat = Number(listing.latitude)
    const lon = Number(listing.longitude)
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) return Infinity
    return haversineKm(lat, lon, GROTE_MARKT.lat, GROTE_MARKT.lon)
  },
}

export function sortListings(listings: Listing[], sortBy: string): Listing[] {
  const accessor = SORT_ACCESSORS[sortBy] ?? SORT_ACCESSORS.score!
  const descending = new Set(['score', 'priceHigh', 'surface', 'bedrooms', 'dateAdded', 'lastUpdated'])
  const direction = descending.has(sortBy) ? -1 : 1
  return [...listings].sort((a, b) => {
    const comparison = (accessor(a) - accessor(b)) * direction
    if (comparison !== 0 || sortBy !== 'lastUpdated') return comparison
    return SORT_ACCESSORS.dateAdded!(b) - SORT_ACCESSORS.dateAdded!(a)
  })
}

export function isNewListing(listing: Listing, now = Date.now()): boolean {
  if (!listing._first_seen_at) return false
  const firstSeen = Date.parse(listing._first_seen_at)
  return Number.isFinite(firstSeen) && now - firstSeen >= 0 && now - firstSeen <= 24 * 60 * 60 * 1000
}

export function getFollowUps(listings: Listing[]): Listing[] {
  return listings
    .filter(listing => listing._workflow?.next_follow_up_date)
    .sort((a, b) => (a._workflow!.next_follow_up_date! > b._workflow!.next_follow_up_date! ? 1 : -1))
}

export function isPendingReview(listing: Listing): boolean {
  if (String(listing._note || '').trim()) return false
  return !listing._workflow?.status || listing._workflow.status === 'New'
}

export function isNewToCheck(listing: Listing, now = Date.now()): boolean {
  return isNewListing(listing, now) && isPendingReview(listing)
}

export function listingKey(listing: Listing): string {
  return `${listing.source || ''}:${listing.source_listing_id || listing.url || ''}`
}

// A scraped photo can be a plain URL or an object such as { url } or { largeUrl, sizes }.
function photoUrl(value: unknown): string | null {
  if (typeof value === 'string') {
    const url = value.trim()
    return url.startsWith('http') ? url : null
  }
  if (!value || typeof value !== 'object') return null
  const photo = value as Record<string, unknown>
  for (const key of ['largeUrl', 'url', 'mediumUrl', 'src']) {
    const url = photoUrl(photo[key])
    if (url) return url
  }
  const sizes = photo.sizes
  if (sizes && typeof sizes === 'object') {
    for (const key of ['1536', '1280', '1024', '768', '640', '320']) {
      const url = photoUrl((sizes as Record<string, unknown>)[key])
      if (url) return url
    }
  }
  return null
}

/** Every distinct photo the scrapers found for a listing, in source order. */
export function listingImages(listing: Partial<Listing> & Record<string, unknown>): string[] {
  const details = (listing.all_property_details || {}) as Record<string, unknown>
  const detailImages = Object.entries(details)
    .filter(([key]) => /^Image \d+ URL$/i.test(key))
    .sort(([a], [b]) => Number(a.match(/\d+/)?.[0]) - Number(b.match(/\d+/)?.[0]))
    .map(([, value]) => value)
  const candidates = [
    listing.image_url_1,
    listing.image_url_2,
    ...(Array.isArray(listing.images) ? listing.images : []),
    ...detailImages,
    listing.image_url,
  ]
  const urls: string[] = []
  for (const candidate of candidates) {
    const url = photoUrl(candidate)
    if (url && !urls.includes(url)) urls.push(url)
  }
  return urls
}

export function hasInsufficientPictures(listing: Listing): boolean {
  return listingImages(listing).length < 3
}

export function potentialBenefits(listing: Listing): string[] {
  const benefits: string[] = []
  const year = Number(listing.construction_year)
  const epc = String(listing.epc_score || '').trim().toUpperCase()
  if (listing._purchase_estimate?.is_new_build || year >= 2024) benefits.push('New build / VAT check')
  if (['A++', 'A+', 'A'].includes(epc)) benefits.push('Strong energy rating')
  else if (epc === 'B') benefits.push('Good energy rating')
  if (year > 0 && year <= 2000 && ['E', 'F', 'G'].includes(epc)) benefits.push('Renovation support check')
  return benefits
}

export function formatListingAddress(listing: Record<string, unknown>): string {
  const text = (value: unknown) => typeof value === 'string' || typeof value === 'number' ? String(value).trim() : ''
  const street = [text(listing.street), text(listing.house_number)].filter(Boolean).join(' ')
  const locality = [text(listing.city), text(listing.postcode)].filter(Boolean).join(', ')
  const address = text(listing.address)
  const location = text(listing.location)
  const name = text(listing.name)
  const namedAddress = /\d/.test(name) ? name : ''
  const structuredAddress = street || address
  return structuredAddress
    ? [structuredAddress, locality].filter(Boolean).join(', ')
    : location || namedAddress || locality || 'Address unavailable'
}

export function formatListingDate(value: unknown): string | null {
  if (!value) return null
  const text = String(value).trim()
  const date = /^\d{4}-\d{2}-\d{2}$/.test(text) ? new Date(`${text}T00:00:00Z`) : new Date(text)
  if (!Number.isFinite(date.getTime())) return null
  return new Intl.DateTimeFormat('en-GB', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(date).replace(/\//g, '.')
}

export function listingAge(listing: Listing, now = Date.now()): { label: string; days: number } | null {
  for (const [value, label] of [[listing.source_created_at, 'On market'], [listing._first_seen_at, 'Tracked']] as const) {
    if (!value) continue
    const timestamp = Date.parse(value)
    if (!Number.isFinite(timestamp) || timestamp > now) continue
    return { label, days: Math.floor((now - timestamp) / 86_400_000) }
  }
  return null
}

// Same threshold as the backend (src/buyer/market_age.py).
export const LONG_ON_MARKET_DAYS = 90

/** Long on the market: worth asking why, and often room to negotiate. A flag, not a score change. */
export function longOnMarket(listing: Listing, now = Date.now()): { days: number; listed: boolean } | null {
  const fromServer = listing._market_age
  if (fromServer) return fromServer.long ? { days: fromServer.days, listed: fromServer.basis === 'listed' } : null
  const age = listingAge(listing, now)
  return age && age.days >= LONG_ON_MARKET_DAYS ? { days: age.days, listed: age.label === 'On market' } : null
}

export function matchesTriage(listing: Listing, filter: string, changedKeys: Set<string>, now = Date.now()): boolean {
  if (filter === 'new') return isNewToCheck(listing, now)
  if (filter === 'changed') return changedKeys.has(listingKey(listing))
  if (filter === 'follow-up') return Boolean(listing._workflow?.next_follow_up_date)
  return true
}
