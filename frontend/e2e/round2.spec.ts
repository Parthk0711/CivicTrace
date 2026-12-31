import { expect, test, type Page } from '@playwright/test'

async function asRole(page: Page, name: string) {
  const response=await page.request.post('/api/login',{data:{email:name+'@civictrace.test',
    password: process.env['DEMO_'+name.toUpperCase()+'_PASSWORD'] || process.env.CIVICTRACE_DEMO_PASSWORD || 'CivicTrace2027!'}})
  expect(response.ok()).toBeTruthy()
  const {access_token, user} = await response.json()
  await page.evaluate(token=>sessionStorage.setItem('ct-token',token),access_token)
  return user
}

test('profile and PMC CARE contact work on desktop and mobile', async ({page}) => {
  for (const [role, width] of [['citizen', 1280], ['officer', 320]] as const) {
    await page.setViewportSize({width, height: 640})
    await page.goto('/')
    const phone = page.getByRole('banner').getByRole('link', {name: /PMC CARE toll-free/})
    await expect(phone).toBeVisible()
    await expect(phone).toHaveAttribute('href', 'tel:18001030222')
    const user = await asRole(page, role)
    await page.goto('/workspace')
    const avatar = page.getByRole('button', {name: 'My profile'})
    const profile = page.getByRole('region', {name: 'My profile'})
    await avatar.press('Enter')
    await expect(profile).toBeVisible()
    await expect(profile).toContainText(user.name)
    await expect(profile).toContainText(role + '@civictrace.test')
    await expect(profile).toContainText(role === 'citizen' ? 'Citizen' : 'Officer')
    if (role === 'officer') await expect(profile).toContainText('Department')
    await expect(profile.getByRole('link', {name:/PMC CARE/})).toHaveAttribute('href', 'tel:18001030222')
    expect(await profile.evaluate(el => el.scrollWidth <= el.clientWidth && el.getBoundingClientRect().left >= 0)).toBe(true)
    await page.keyboard.press('Escape')
    await expect(profile).toBeHidden()
    await avatar.click()
    await profile.getByRole('link', {name: 'Settings'}).click()
    await expect(page).toHaveURL(/\/workspace\/settings$/)
    await expect(profile).toBeHidden()
  }
})

test('password controls are independent, keyboard usable and preserve input',async({page})=>{
  await page.goto('/register')
  const password=page.getByLabel('Password',{exact:true})
  const confirm=page.getByLabel('Confirm password',{exact:true})
  await password.fill('Example-only-test')
  await confirm.fill('Different-example')
  await expect(password).toHaveAttribute('type','password')
  await password.press('Tab')
  await page.keyboard.press('Enter')
  await expect(password).toHaveAttribute('type','text')
  await expect(confirm).toHaveAttribute('type','password')
  await page.keyboard.press('Space')
  await expect(password).toHaveValue('Example-only-test')
  await expect(password).toHaveAttribute('type','password')
  await page.getByLabel('Full name').fill('Test User')
  await page.getByLabel('Email',{exact:true}).fill('demoPerson@example.test')
  await page.getByRole('button',{name:'Create account'}).click()
  await expect(page.getByRole('alert')).toContainText('Passwords do not match')
  await page.getByLabel('Language').selectOption('mr')
  await expect(page.getByRole('alert')).toContainText('पासवर्ड')
  await page.getByLabel('Language').selectOption('hi')
  await expect(page.getByRole('alert')).toContainText('मेल नहीं')
})

test('service shortcut survives login, mobile replacement and stale responses',async({page})=>{
  await page.setViewportSize({width:360,height:800})
  await page.goto('/')
  await page.getByRole('link',{name:'Potholes and roads'}).click()
  await page.getByLabel('Email',{exact:true}).fill('citizen@civictrace.test')
  await page.getByLabel('Password',{exact:true}).fill(process.env.DEMO_CITIZEN_PASSWORD || process.env.CIVICTRACE_DEMO_PASSWORD || 'CivicTrace2027!')
  await page.getByRole('button',{name:'Sign in',exact:true}).click()
  await expect(page.getByRole('combobox',{name:'Category',exact:true})).toHaveValue('1')
  await page.getByLabel('Title',{exact:true}).fill('Broken pavement')
  await page.getByLabel('Description',{exact:true}).fill('Deep cracks in broken asphalt road surface')
  const next=page.getByRole('button',{name:'Next',exact:true})
  await next.click()
  await page.getByLabel('Address',{exact:true}).fill('Market stop')
  await page.getByLabel('Ward or locality').fill('Kothrud')
  await next.click()
  const upload=page.getByLabel('Take a photo')
  await expect(upload).toHaveAttribute('capture','environment')
  let release!:()=>void
  const hold = new Promise<void>(done=>{release=done})
  let first=true
  await page.route('**/api/validate-photo',async route=>{
    if(first){
      first=false
      await hold
      await route.fulfill({json:{status:'ACCEPTED'}}).catch(()=>{})
    }else await route.continue()
  })
  await upload.setInputFiles('../backend/tests/samples/cracks.jpg')
  await expect(page.getByRole('button',{name:'Continue',exact:true})).toBeDisabled()
  await expect.poll(()=>first).toBe(false)
  await page.getByLabel('Replace').setInputFiles('../backend/tests/samples/portrait.png')
  await expect(page.getByRole('alert')).toContainText('unrelated')
  release()
  await expect(page.getByRole('button',{name:'Continue',exact:true})).toBeDisabled()
  await page.getByLabel('Replace').setInputFiles('../backend/tests/samples/cracks.jpg')
  await expect(page.getByRole('button',{name:'Continue',exact:true})).toBeEnabled()
  await expect(page.getByRole('textbox',{name:/Explain the concern/})).toHaveCount(0)
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
  await page.getByRole('button',{name:'Back'}).click()
  await page.getByRole('button',{name:'Back'}).click()
  await expect(page.getByLabel('Title',{exact:true})).toHaveValue('Broken pavement')
  await page.getByRole('combobox',{name:'Category',exact:true}).selectOption('2')
  await next.click()
  await expect(page.getByRole('alert')).toContainText('different civic category')
  await expect(page.getByLabel('Title',{exact:true})).toHaveValue('Broken pavement')
})

test('public and role layouts fit five widths with light and dark themes',async({page})=>{
  test.setTimeout(240000)
  const errors:string[]=[]
  page.on('pageerror',e=>errors.push(e.message))
  await page.goto('/')
  for(const [role, paths] of Object.entries({
    public:['/','/login','/register','/transparency','/demo'],
    citizen:['/workspace','/workspace/report','/workspace/track','/workspace/complaints','/workspace/complaints/28','/workspace/notifications','/workspace/settings'],
    officer:['/workspace','/workspace/complaints/1'],
    supervisor:['/workspace','/workspace/lens','/workspace/complaints/37'],
    admin:['/workspace','/workspace/admin'],
  })){
    if(role!=='public')await asRole(page,role)
    for (const path of paths) {
      await page.goto(path)
      await page.waitForLoadState('networkidle')
      await expect(page.locator('h1').first()).toBeVisible()
      await expect(page.locator('main .error[role=alert]')).toHaveCount(0)
      for(const width of [360,390,768,1024,1440]){
        await page.setViewportSize({width,height:870})
        const theme=width===390||width===1024?'dark':'light'
        await page.evaluate(theme=>document.documentElement.dataset.theme=theme,theme)
        await page.evaluate(()=>document.fonts.ready)
        const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)
        expect.soft(overflow,role+' '+path+' '+width).toBeLessThanOrEqual(0)
      }
    }
  }
  expect(errors).toEqual([])
})

test('a blocked PNG tile leaves the manual location flow available', async ({page}) => {
  await page.goto('/')
  await asRole(page, 'citizen')
  await page.route('https://tile.openstreetmap.org/**', route => route.fulfill({
    status: 403, contentType: 'image/png', path: '../backend/tests/samples/portrait.png',
    headers: { 'Access-Control-Allow-Origin': '*' },
  }))
  await page.goto('/workspace/report?category=1')
  await page.getByLabel('Title', {exact:true}).fill('Deep pothole on Market Road')
  await page.getByLabel('Description', {exact:true}).fill('The broken road has a pothole near the market.')
  const next = page.getByRole('button', {name:'Next', exact:true})
  await next.click()
  await expect(page.getByText(/Map temporarily unavailable/)).toBeVisible()
  await expect(page.locator('.leaflet-tile')).toHaveCount(0)
  await expect(page.getByRole('button', {name:'Retry Map'})).toBeVisible()
  await expect(page.getByRole('button', {name:'Use My Location'})).toBeEnabled()
  await page.getByLabel('Address', {exact:true}).fill('Market Road')
  await page.getByLabel('Ward or locality').fill('Pune')
  await page.getByLabel('Latitude').fill('18.52')
  await page.getByLabel('Longitude').fill('73.85')
  await next.click()
  await expect(page.getByRole('button', {name:'Continue'})).toBeVisible()
  await page.getByRole('button', {name:'Back'}).click()
  await expect(page.getByLabel('Latitude')).toHaveValue('18.52')
  await expect(page.getByLabel('Longitude')).toHaveValue('73.85')
})
