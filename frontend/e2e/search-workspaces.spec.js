import { test, expect } from '@playwright/test'
test.use({ viewport: { width: 390, height: 844 } })

test('Buy and Rent use separate settings and only run after save succeeds', async ({ page }) => {
  const calls = []
  let rejectBuy = true
  let savedRent
  const config = { postcodes: ['2000'], max_price: 350000, portals: ['immoweb'], property_types: ['apartment'], epc_labels: ['B'] }
  await page.route('**/api/**', async route => {
    const url = new URL(route.request().url())
    const method = route.request().method()
    const rent = url.searchParams.get('transaction') === 'rent'
    if (url.pathname === '/api/runs/stream') return route.abort()
    if (url.pathname === '/api/auth/me') return route.fulfill({ json: { username: 'test' } })
    if (url.pathname === '/api/notifications') return route.fulfill({ json: { telegram_available: false, telegram_chat_id: '' } })
    if (url.pathname === '/api/automation') {
      if (method === 'PUT') {
        calls.push([rent ? 'rent' : 'buy', 'schedule'])
        return route.fulfill({ json: route.request().postDataJSON() })
      }
      return route.fulfill({ json: { enabled: false, interval_days: 1, run_at: '08:00', last_run_at: null, next_run_at: null } })
    }
    if (url.pathname === '/api/config') {
      if (method === 'PUT') {
        calls.push([rent ? 'rent' : 'buy', 'save', route.request().postDataJSON().max_price])
        if (rent) savedRent = route.request().postDataJSON()
        if (!rent && rejectBuy) return route.fulfill({ status: 400, json: { detail: 'Check the buy budget.' } })
        return route.fulfill({ json: { ...config, ...route.request().postDataJSON() } })
      }
      return route.fulfill({ json: { ...config, max_price: rent ? 1500 : 350000 } })
    }
    if (url.pathname === '/api/runs' && method === 'POST') {
      calls.push([rent ? 'rent' : 'buy', 'run'])
      return route.fulfill({ json: { ok: true } })
    }
    return route.fulfill({ json: [] })
  })
  await page.goto('/active')
  await page.getByRole('navigation', { name: 'Buy workspace' }).getByRole('button', { name: 'Search settings' }).click()
  const buy = page.getByRole('dialog', { name: 'Buy search settings' })
  const runBuy = buy.getByRole('button', { name: 'Save and run search' })
  await runBuy.click()
  await expect(buy.getByRole('alert')).toContainText('Check the buy budget.')
  expect(calls).toEqual([['buy', 'save', 350000]])
  rejectBuy = false
  await runBuy.click()
  await expect(buy).toBeHidden()
  await page.getByRole('navigation', { name: 'Home and workspaces' }).getByRole('link', { name: 'Rent', exact: true }).click()
  await page.getByRole('navigation', { name: 'Rent workspace' }).getByRole('link', { name: 'Search settings' }).click()
  const rent = page.getByRole('dialog', { name: 'Rent search settings' })
  await rent.getByRole('spinbutton', { name: 'Min monthly rent (€)' }).fill('750')
  await rent.getByRole('spinbutton', { name: 'Max monthly rent (€)' }).fill('1300')
  await rent.getByRole('spinbutton', { name: 'Max living area (m²)' }).fill('90')
  await rent.getByRole('checkbox', { name: 'Studios', exact: true }).check()
  await rent.getByRole('checkbox', { name: 'B', exact: true }).check()
  await rent.getByRole('tab', { name: 'Sources' }).click()
  await rent.getByRole('spinbutton', { name: 'Pages per source search' }).fill('3')
  await rent.getByRole('button', { name: 'Save and run search' }).click()
  await expect(rent).toBeHidden()
  await expect(page.getByText('Rent search accepted. Waiting for the first progress update…')).toBeVisible()
  expect(savedRent).toMatchObject({ min_price: 750, max_price: 1300, max_surface_area: 90, property_types: ['apartment', 'studio'], epc_labels: ['B'], max_pages: 3 })
  expect(calls).toEqual([['buy', 'save', 350000], ['buy', 'save', 350000], ['buy', 'schedule'], ['buy', 'run'], ['rent', 'save', 1300], ['rent', 'schedule'], ['rent', 'run']])
})

test('mobile account menu logs out and returns to sign in', async ({ page }) => {
  let signedIn = true
  let logoutAttempts = 0

  await page.route('**/api/**', route => {
    const { pathname } = new URL(route.request().url())
    if (pathname === '/api/runs/stream') return route.abort()
    if (pathname === '/api/auth/me') {
      return signedIn
        ? route.fulfill({ json: { username: 'test' } })
        : route.fulfill({ status: 401, json: { detail: 'Authentication required' } })
    }
    if (pathname === '/api/config') return route.fulfill({ json: { postcodes: ['2000'], portals: ['immoweb'], max_price: 1500 } })
    if (pathname === '/api/auth/logout') {
      expect(route.request().method()).toBe('POST')
      if (++logoutAttempts === 1) return route.fulfill({ status: 503, json: {} })
      signedIn = false
      return route.fulfill({ json: { ok: true } })
    }
    return route.fulfill({ json: [] })
  })

  await page.goto('/rent')
  await page.getByLabel('Account menu').click()
  const logout = page.getByRole('button', { name: 'Log out', exact: true })
  await logout.click()
  await expect(page.getByText('Could not log out. Try again.')).toBeVisible()
  await logout.click()
  await expect(page).toHaveURL(/\/home$/)
  await expect(page.getByRole('textbox', { name: 'Username' })).toBeVisible()
})

test('mobile admin can create a regular user from Manage', async ({ page }) => {
  let isAdmin = true
  const users = [{ id: 1, username: 'admin', is_admin: true }]
  await page.route('**/api/**', route => {
    const { pathname } = new URL(route.request().url())
    if (pathname === '/api/runs/stream') return route.abort()
    if (pathname === '/api/auth/me') {
      return route.fulfill({ json: { username: isAdmin ? 'admin' : 'regular', is_admin: isAdmin } })
    }
    if (pathname === '/api/users') {
      if (route.request().method() === 'GET') return route.fulfill({ json: users })
      expect(route.request().postDataJSON()).toEqual({ username: 'regular', password: 'initial-password' })
      const user = { id: 2, username: 'regular', is_admin: false }
      users.push(user)
      return route.fulfill({ json: user })
    }
    return route.fulfill({ json: [] })
  })

  await page.goto('/manage')
  await page.getByRole('tab', { name: 'Users', exact: true }).click()
  await page.getByLabel('Username', { exact: true }).fill('regular')
  await page.getByLabel('Initial password').fill('initial-password')
  await page.getByRole('button', { name: 'Create user' }).click()
  await expect(page.getByText('Account created for regular. They can now sign in.')).toBeVisible()
  await expect(page.getByRole('region', { name: 'Existing accounts' }).getByText('regular')).toBeVisible()
  await expect(page.getByLabel('Initial password')).toHaveValue('')

  isAdmin = false
  await page.reload()
  await expect(page.getByRole('tab', { name: 'Duplicates' })).toBeVisible()
  await expect(page.getByRole('tab', { name: 'Users', exact: true })).toHaveCount(0)
})

test('Rent shows queued and running progress even when event streaming is unavailable', async ({ page }) => {
  let phase = 'idle'
  const snapshot = () => ({
    transaction: 'rent',
    alive: phase === 'scraping',
    queued: phase === 'queued',
    phase,
    ...(phase === 'idle' ? {} : { started_at: 1700000000 }),
    ...(phase === 'queued' ? { queue_position: 2 } : {}),
    ...(phase === 'scraping' ? { portal: 'zimmo', portal_index: 2, portal_total: 5, checked: 12, saved: 4 } : {}),
  })
  await page.route('**/api/**', route => {
    const { pathname } = new URL(route.request().url())
    if (pathname === '/api/runs/stream') return route.abort()
    if (pathname === '/api/auth/me') return route.fulfill({ json: { username: 'test' } })
    if (pathname === '/api/config') {
      return route.fulfill({ json: { postcodes: ['2000'], portals: ['zimmo'], max_price: 1500 } })
    }
    if (pathname === '/api/listings') {
      return route.fulfill({ json: phase === 'scraping' ? [{
        url: 'https://example.test/first-rental', source: 'zimmo', source_listing_id: 'first',
        address: '7 Early Results Street', postcode: '2000', property_type: 'apartment',
        price: 1200, _score: 82, _exclusions: [], _workflow: { status: 'New' },
      }] : [] })
    }
    if (pathname === '/api/runs/progress') return route.fulfill({ json: snapshot() })
    if (pathname === '/api/runs' && route.request().method() === 'POST') {
      phase = 'queued'
      return route.fulfill({ json: { started_at: 1700000000, progress: snapshot() } })
    }
    return route.fulfill({ json: [] })
  })

  await page.goto('/rent')
  await page.getByRole('button', { name: 'Run search' }).click()
  await expect(page.getByText('Position 2 in queue')).toBeVisible()
  phase = 'scraping'
  await expect(page.getByText('12 checked')).toBeVisible()
  await expect(page.getByText('4 saved')).toBeVisible()
  await expect(page.locator('.card').getByText(/7 Early Results Street/).first()).toBeVisible()
  await expect(page.getByText('Portal 2 of 5')).toBeVisible()
  await page.reload()
  await expect(page.getByText('Portal 2 of 5')).toBeVisible()
})
