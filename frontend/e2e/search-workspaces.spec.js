import { test, expect } from '@playwright/test'
test.use({ viewport: { width: 390, height: 844 } })

test('Buy and Rent use separate settings and only run after save succeeds', async ({ page }) => {
  const calls = []
  let rejectBuy = true
  const config = { postcodes: ['2000'], max_price: 350000, portals: ['immoweb'], property_types: ['apartment'], epc_labels: ['B'] }
  await page.route('**/api/**', async route => {
    const url = new URL(route.request().url())
    const method = route.request().method()
    const rent = url.searchParams.get('transaction') === 'rent'
    if (url.pathname === '/api/runs/stream') return route.abort()
    if (url.pathname === '/api/auth/me') return route.fulfill({ json: { username: 'test' } })
    if (url.pathname === '/api/config') {
      if (method === 'PUT') {
        calls.push([rent ? 'rent' : 'buy', 'save', route.request().postDataJSON().max_price])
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
  await page.getByRole('button', { name: 'Buy search settings', exact: true }).click()
  const buy = page.getByRole('dialog', { name: 'Buy search settings' })
  const runBuy = buy.getByRole('button', { name: 'Save and run Buy search' })
  await runBuy.click()
  await expect(buy.getByRole('alert')).toContainText('Check the buy budget.')
  expect(calls).toEqual([['buy', 'save', 350000]])
  rejectBuy = false
  await runBuy.click()
  await expect(buy.getByRole('status')).toContainText('Buy search started.')
  await buy.getByRole('button', { name: 'Close menu' }).click()
  await page.getByRole('navigation', { name: 'Home and workspaces' }).getByRole('link', { name: 'Rent', exact: true }).click()
  await page.getByRole('link', { name: 'Rent search settings' }).click()
  const rent = page.getByRole('dialog', { name: 'Rent search settings' })
  await rent.getByRole('spinbutton', { name: 'Max monthly rent (€)' }).fill('1300')
  await rent.getByRole('button', { name: 'Save and run Rent search' }).click()
  await expect(rent).toBeHidden()
  await expect(page.getByText('Rent search accepted. Waiting for the first progress update…')).toBeVisible()
  expect(calls).toEqual([['buy', 'save', 350000], ['buy', 'save', 350000], ['buy', 'run'], ['rent', 'save', 1300], ['rent', 'run']])
})

test('mobile Rent header logs out and returns to sign in', async ({ page }) => {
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
