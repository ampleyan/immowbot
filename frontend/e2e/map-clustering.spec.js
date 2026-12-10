import { expect, test } from '@playwright/test'

// 60 rentals packed into a few streets, as in a real city centre.
const listings = Array.from({ length: 60 }, (_, i) => ({
  url: `https://example.test/rent/${i}`, source: 'immoweb', source_listing_id: `r${i}`, transaction_type: 'rent',
  address: `${i + 1} Test Street`, city: 'Antwerp', postcode: '2000',
  latitude: 51.2194 + (i % 10) * 0.0004, longitude: 4.4025 + Math.floor(i / 10) * 0.0004,
  property_type: 'apartment', price: 800 + i * 10, image_url_1: 'https://example.test/photo.jpg',
  _score: 40 + i, _exclusions: [], _workflow: { status: 'New' },
}))

test('map groups crowded listings into clusters instead of stacking photo cards', async ({ page }) => {
  await page.route('https://*.tile.openstreetmap.org/**', route => route.abort())
  await page.route('**/api/**', route => {
    const { pathname } = new URL(route.request().url())
    if (pathname === '/api/runs/stream') return route.abort()
    if (pathname === '/api/auth/me') return route.fulfill({ json: { username: 'alexander' } })
    if (pathname === '/api/listings') return route.fulfill({ json: listings })
    if (pathname === '/api/config') return route.fulfill({ json: { postcodes: ['2000'], portals: ['immoweb'], max_price: 1500 } })
    return route.fulfill({ json: [] })
  })
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.goto('/rent')
  await page.getByRole('button', { name: /Map view/ }).click()

  const markers = page.locator('.leaflet-marker-icon')
  await expect(markers.first()).toBeVisible()
  expect(await markers.count()).toBeLessThan(listings.length / 2)
  await expect(page.locator('.map-cluster').first()).toBeVisible()
  expect(await page.locator('.map-card-pin, .map-card-img').count()).toBe(0)

  for (let step = 0; step < 8 && await page.locator('.map-pill').count() === 0; step++) {
    await page.locator('.map-cluster').first().click()
    await page.waitForTimeout(600)
  }
  await expect(page.locator('.map-pill').first()).toBeVisible()
  await expect(page.locator('.map-pill').first()).toContainText('€')
  await page.screenshot({ path: 'test-results/map-pills.png' })
  await expect(page.getByLabel('Account menu')).toContainText('alexander')
})

async function openMap(page, items) {
  await page.route('https://*.tile.openstreetmap.org/**', route => route.abort())
  await page.route('**/api/**', route => {
    const { pathname } = new URL(route.request().url())
    if (pathname === '/api/runs/stream') return route.abort()
    if (pathname === '/api/auth/me') return route.fulfill({ json: { username: 'alexander' } })
    if (pathname === '/api/listings') return route.fulfill({ json: items })
    return route.fulfill({ json: [] })
  })
  await page.setViewportSize({ width: 1280, height: 1700 })
  await page.goto('/rent')
  await page.getByRole('button', { name: /Map view/ }).click()
  await expect(page.locator('.leaflet-marker-icon').first()).toBeVisible()
}

test('marker style toggle shows photo cards when few listings are in view and remembers the choice', async ({ page }) => {
  const few = listings.slice(0, 4).map((l, i) => ({ ...l, latitude: 51.2194, longitude: 4.4025 + i * 0.04, bedrooms: 2, surface: 80 }))
  await openMap(page, few)
  await expect(page.locator('.map-pill')).toHaveCount(4)
  await page.getByRole('button', { name: 'Cards', exact: true }).click()
  await expect(page.locator('.map-card')).toHaveCount(4)
  await expect(page.locator('.map-card').first()).toContainText('€')
  await expect(page.locator('.map-card').first()).toContainText('2 bd')
  await page.screenshot({ path: 'test-results/map-cards.png' })
  await page.reload()
  await expect(page.locator('.leaflet-marker-icon').first()).toBeVisible()
  await expect(page.locator('.map-card')).toHaveCount(4)
  await page.getByRole('button', { name: 'Pills', exact: true }).click()
  await expect(page.locator('.map-pill')).toHaveCount(4)
})

test('cards fall back to pills with a hint when too many listings are in view', async ({ page }) => {
  const many = listings.map((l, i) => ({ ...l, latitude: 51.2194 + (i % 8) * 0.01, longitude: 4.4025 + Math.floor(i / 8) * 0.01 }))
  await openMap(page, many)
  await page.getByRole('button', { name: 'Cards', exact: true }).click()
  await expect(page.getByText('Zoom in to see cards')).toBeVisible()
  await expect(page.locator('.map-card')).toHaveCount(0)
})
