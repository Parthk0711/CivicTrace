import { expect, test, type Page } from '@playwright/test'

function demoPassword(role: string) {
  const group = role === 'sanitation' ? 'officer' : role
  return process.env[`DEMO_${group.toUpperCase()}_PASSWORD`] ||
    process.env.CIVICTRACE_DEMO_PASSWORD || 'CivicTrace2027!'
}

async function login(page: Page, role: string) {
  await page.goto('/login')
  await page.getByLabel('Email', { exact: true }).fill(`${role}@civictrace.test`)
  await page.getByLabel('Password', { exact: true }).fill(demoPassword(role))
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible()
}
async function role(page: Page, name: string, path: string) {
  await page.getByRole('button', { name: 'Sign out' }).click()
  await login(page, name)
  await page.goto(path)
}
async function image(page: Page, repaired: boolean) {
  const data = await page.evaluate(value => {
    const canvas = document.createElement('canvas')
    canvas.width = 160; canvas.height = 100
    const ctx = canvas.getContext('2d')!
    ctx.fillStyle = value ? '#338869' : '#284463'
    ctx.fillRect(0, 0, 160, 100)
    ctx.fillStyle = '#f4b451'
    if (value) {
      ctx.fillRect(40, 12, 19, 60)
      ctx.fillRect(22, 20, 99, 7)
    } else {
      ctx.fillRect(75, 58, 60, 19)
      ctx.fillRect(11, 17, 21, 22)
    }
    return canvas.toDataURL().split(',')[1]
  }, repaired)
  return { name: repaired ? 'repaired.png' : 'before.png', mimeType: 'image/png', buffer: Buffer.from(data, 'base64') }
}
async function action(page: Page, name: string, reason: string) {
  await page.getByRole('combobox', { name: 'Action', exact: true }).selectOption({ label: name })
  await page.getByLabel('Reason or details').fill(reason)
}

test('citizen disputes and then verifies a real persisted resolution', async ({ page, request }) => {
  const publicBefore = await request.get('/api/public')
  expect(publicBefore.ok()).toBeTruthy()
  const baseline = (await publicBefore.json()).verified
  await login(page, 'citizen')
  await page.getByRole('link', { name: 'Report an Issue' }).last().click()
  await page.getByLabel('Title', { exact: true }).fill('Deep pothole on Market Road')
  await page.getByLabel('Description', { exact: true }).fill('The broken road has a pothole and asphalt damage near the market.')
  await page.getByRole('button', { name: 'Suggest a category' }).click()
  await expect(page.getByText('Suggested: Potholes and roads', { exact: false })).toBeVisible({timeout:30000})
  await page.getByRole('button', { name: 'Next', exact: true }).click()
  await page.getByLabel('Address', { exact: true }).fill('Fictional Market Road')
  await page.getByLabel('Ward or locality').fill('Lake Ward')
  await page.getByRole('button', { name: 'Next', exact: true }).click()
  const before = {name:'demo.png',mimeType:'image/png',buffer:await (await request.get('/api/demo/illustrations/before')).body()}
  await page.locator('input[type=file]').first().setInputFiles(await image(page, false))
  await expect(page.getByRole('alert')).toBeVisible()
  await expect(page.getByRole('button', {name:'Next',exact:true})).toBeDisabled()
  await page.getByLabel('Replace').setInputFiles(before)
  await expect(page.getByText('Accepted',{exact:true})).toBeVisible()
  await page.getByRole('button', { name: 'Next', exact: true }).click()
  await expect(page.getByText('Road Maintenance', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Submit complaint' }).click()
  await expect(page.getByRole('heading', { name: 'Deep pothole on Market Road' })).toBeVisible()
  const path = new URL(page.url()).pathname
  await role(page, 'officer', path)
  await action(page, 'Transfer department', 'Inspect debris around the report')
  await page.getByLabel('Receiving department').selectOption({ label: 'Sanitation' })
  await page.getByRole('button', { name: 'Save action' }).click()
  await expect(page.getByRole('heading', { name: 'Complaint queue' })).toBeVisible()
  await role(page, 'sanitation', path)
  await action(page, 'Transfer department', 'Confirmed the pavement needs repair')
  await page.getByLabel('Receiving department').selectOption({ label: 'Road Maintenance' })
  await page.getByRole('button', { name: 'Save action' }).click()
  await expect(page.getByRole('heading', { name: 'Complaint queue' })).toBeVisible()
  await role(page, 'admin', path)
  await page.getByRole('button', { name: 'Simulate SLA breach' }).click()
  await expect(page.getByText('SLA breach escalated', { exact: true })).toBeVisible()
  await role(page, 'officer', path)
  await page.getByRole('combobox', { name: 'Action', exact: true }).selectOption('resolution')
  await page.getByLabel('Action taken').fill('Initial patch')
  await page.getByLabel('Resolution remarks').fill('Submitted the same synthetic evidence.')
  await page.locator('input[type=file]').first().setInputFiles(before)
  await page.getByRole('button', { name: 'Save action' }).click()
  await expect(page.getByText('ProofGate found image patterns for human review.')).toBeVisible()
  await role(page, 'citizen', path)
  await page.getByRole('button', { name: 'Reject Resolution' }).click()
  await page.getByLabel('Reason or details').fill('The original pothole is still there.')
  await page.getByRole('button', { name: 'Confirm rejection' }).click()
  await expect(page.getByText('Citizen rejected resolution', { exact: true })).toBeVisible()
  await role(page, 'supervisor', path)
  await action(page, 'Reopen complaint', 'The original photograph was reused.')
  await page.getByRole('button', { name: 'Save action' }).click()
  await expect(page.getByText('Supervisor reopened complaint', { exact: true })).toBeVisible()
  await role(page, 'officer', path)
  await page.getByRole('combobox', { name: 'Action', exact: true }).selectOption('resolution')
  await page.getByLabel('Action taken').fill('Road surface repaved')
  await page.getByLabel('Resolution remarks').fill('Submitted a new synthetic image.')
  await page.locator('input[type=file]').first().setInputFiles(await image(page, true))
  await page.getByRole('button', { name: 'Save action' }).click()
  await expect(page.getByRole('heading', { name: 'Road surface repaved' })).toBeVisible()
  await role(page, 'citizen', path)
  await page.getByRole('button', { name: 'Accept Resolution' }).click()
  await page.getByRole('button', { name: 'Confirm acceptance' }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.getByRole('radio',{name:'2 · Dissatisfied'}).check()
  await page.getByRole('button',{name:'Delayed response'}).click()
  await page.getByLabel('Written review').fill('Repair completed but the wait was long.')
  await page.getByRole('button',{name:'Submit feedback'}).click()
  await expect(page.getByText('Repair completed but the wait was long.')).toBeVisible()
  await expect(page.getByText('Citizen verified resolution', { exact: true })).toBeVisible()
  expect((await (await request.get('/api/public')).json()).verified).toBe(baseline + 1)
  await page.getByRole('navigation', { name: 'Workspace navigation' }).getByRole('link', { name: 'Notifications' }).click()
  await page.getByRole('button', { name: 'Mark all as read' }).click()
  await expect(page.getByRole('link', { name: 'Notifications, 0 unread' })).toBeVisible()
  await role(page, 'supervisor', '/workspace/lens')
  await expect(page.getByRole('heading', { name: /Recurring SLA breaches.*Road Maintenance/ })).toBeVisible()
})

test('public routes render on mobile and expose keyboard and menu navigation', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Every complaint deserves a verified resolution.', exact: true })).toBeVisible()
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Skip to content' })).toBeFocused()
  await page.getByRole('button', { name: 'Open menu' }).click()
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'Public Dashboard' }).click()
  await expect(page.getByRole('heading', { name: 'Accountability in numbers.' })).toBeVisible()
  await expect(page.getByText('Total grievances', { exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Accountability in numbers.' })).toBeVisible()
})
