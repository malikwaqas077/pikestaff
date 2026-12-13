import AxeBuilder from '@axe-core/playwright'
import { expect, type Page, test } from '@playwright/test'

async function asUser(page: Page, id: string) {
  await page.getByLabel('Switch demo user').selectOption(id)
}

test('CFG-06: the example prices instantly and every line shows where it comes from', async ({ page }) => {
  await page.goto('./#/')
  // Golden quote 01 is this example; its date is always today + 21 days, so the price matches it to the penny.
  await expect(page.getByTestId('total-ex-vat')).toHaveText('£1,330.55')
  await expect(page.getByTestId('derived')).toContainText('24')
  await expect(page.getByRole('heading', { name: /How the price is built/ })).toBeVisible()
  await expect(page.locator('[data-line="labour_cutting"]')).toContainText('worker_rate')
})

test('CFG-02/04: books change re-prices, and eco build greys out PVC and blocks it', async ({ page }) => {
  await page.goto('./#/')
  const total = page.getByTestId('total-ex-vat')
  await expect(total).toContainText('£')
  const before = await total.textContent()
  await page.getByLabel('Number of books').fill('120')
  await expect(total).not.toHaveText(before!)
  await page.getByLabel('Cover', { exact: true }).selectOption('pvc_coated')
  await page.getByText('Eco build', { exact: true }).click()
  await expect(page.getByText(/PVC-coated cover can't be used/)).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Cannot be quoted yet' })).toBeVisible()
  await expect(page.locator('#f-cover option[value="pvc_coated"]')).toBeDisabled()
})

test('OVR-01/02: an override needs a reason and keeps the original visible', async ({ page }) => {
  await page.goto('./#/')
  await expect(page.getByTestId('total-ex-vat')).toContainText('£')
  await page.getByRole('button', { name: 'Override total' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('New value (£, ex VAT)').fill('1500')
  await dialog.getByRole('button', { name: 'Apply override' }).click()
  await expect(dialog.getByRole('alert')).toContainText('reason category')
  await dialog.getByLabel('Reason category').selectOption('complexity_underestimated')
  await dialog.getByLabel('Reason', { exact: true }).fill('Velvet needs slow cutting')
  await dialog.getByRole('button', { name: 'Apply override' }).click()
  await expect(page.getByTestId('total-ex-vat')).toHaveText('£1,500.00')
  await expect(page.getByText('1 override')).toBeVisible()
})

test('CFG-07, HIS-01: save a draft, issue it, and the PDF opens', async ({ page }) => {
  await page.goto('./#/')
  await expect(page.getByTestId('total-ex-vat')).toContainText('£')
  await page.getByRole('button', { name: 'Issue quote' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Q-')
  await expect(page.getByRole('heading', { level: 1 }).getByText('issued')).toBeVisible()
  await expect(page.getByText(/Reproducible: recalculating/)).toBeVisible()
  const pdf = await page.request.get(await page.getByRole('link', { name: 'Customer PDF' }).getAttribute('href').then((h) => `./${h}`))
  expect(pdf.headers()['content-type']).toBe('application/pdf')
})

test('WF-01..03: admin drafts a rate change, sees impact, approver makes it live', async ({ page }) => {
  await page.goto('./#/admin/rates')
  await asUser(page, 'alex.admin')
  await page.getByLabel('Worker rate (incl. on-costs) value').fill('21.50')
  await page.getByLabel('Change note').fill('Pay review December')
  await page.getByRole('button', { name: 'Save as draft' }).click()
  await page.getByRole('button', { name: /Review impact and submit/ }).click()
  await expect(page.getByText('Quotes checked')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Biggest movers' })).toBeVisible()
  await page.getByRole('button', { name: 'Submit for approval' }).click()
  await expect(page.getByRole('heading', { name: /Rate set v2/ })).toContainText('pending')
  await expect(page.getByRole('button', { name: 'Approve and make live' })).toBeDisabled() // the author cannot approve
  await asUser(page, 'jo.approver')
  await page.getByRole('button', { name: 'Approve and make live' }).click()
  await expect(page.getByText('rates v2')).toBeVisible()
})

test('ADM-04: a rule edited in plain terms reads back in plain English', async ({ page }) => {
  await page.goto('./#/admin/rules')
  await asUser(page, 'alex.admin')
  await page.getByRole('button', { name: 'New rule' }).click()
  const d = page.getByRole('dialog')
  await d.getByLabel('Name').fill('Ring binders: warn on very large runs')
  await d.getByLabel('Variable 1').selectOption('spec.binding')
  await d.getByLabel('Value 1').selectOption('ring')
  await d.getByRole('button', { name: 'Add condition' }).click()
  await d.getByLabel('Variable 2').selectOption('spec.books')
  await d.getByLabel('Comparison 2').selectOption('>')
  await d.getByLabel('Value 2').fill('500')
  await d.getByLabel('Message the designer sees').fill('Check ring stock for {books} binders')
  await expect(d.getByText('Reads as:')).toContainText('Binding is Ring and Number of books is over 500')
  await d.getByRole('button', { name: 'Keep change in draft' }).click()
  await expect(page.getByText('If Binding is Ring and Number of books is over 500 then warn the designer')).toBeVisible()
})

test('HIS-03: history search finds a customer', async ({ page }) => {
  await page.goto('./#/quotes')
  await page.getByLabel('Search').fill('Marlow')
  await expect(page.getByRole('cell', { name: /Marlow & Finch/ }).first()).toBeVisible()
})

test('AI-03: suggestions are shown with their numbers', async ({ page }) => {
  await page.goto('./#/insights')
  await expect(page.getByText('binding=stitched')).toBeVisible()
  await expect(page.getByText(/of \d+ overrides/).first()).toBeVisible()
})

for (const [name, path] of [
  ['Quote', '#/'],
  ['History', '#/quotes'],
  ['Rates', '#/admin/rates'],
  ['Rules', '#/admin/rules'],
  ['Approvals', '#/approvals/rates/1'],
  ['Insights', '#/insights'],
  ['Audit', '#/audit'],
]) {
  test(`NFR-03: ${name} has no WCAG 2.2 AA violations (axe)`, async ({ page }) => {
    await page.goto(`./${path}`)
    await page.waitForLoadState('networkidle')
    await page.waitForTimeout(500)
    const r = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze()
    const summary = r.violations.map((v) => `${v.id}: ${v.nodes.length} (${v.nodes[0]?.target.join(' ')})`)
    expect(summary).toEqual([])
  })
}

test('AI-01: email intake drafts the spec, designer confirms, then it prices', async ({ page }) => {
  await page.goto('./#/')
  await page.getByRole('button', { name: /Start from an enquiry/ }).click()
  await page.getByRole('button', { name: 'Clear enquiry' }).click()
  await page.getByRole('button', { name: 'Draft the spec' }).click()
  await expect(page.getByText('Check the AI draft before pricing.')).toBeVisible()
  await expect(page.getByTestId('total-ex-vat')).toHaveCount(0) // nothing priced before confirmation
  await expect(page.getByLabel('Number of books')).toHaveValue('60')
  await expect(page.getByText('AI · medium').first()).toBeVisible()
  await page.getByRole('button', { name: 'Confirm spec' }).click()
  await expect(page.getByTestId('total-ex-vat')).toContainText('£')
  await expect(page.getByTestId('derived')).toContainText('20')
})

test('A second reviewer can approve a waiting synthetic quote', async ({ page }) => {
  await page.goto('./#/approvals')
  await page.locator('a[href*="/approvals/quote/"]').first().click()
  const approve = page.getByRole('button', { name: 'Approve', exact: true })
  await expect(approve).toBeDisabled()
  await asUser(page, 'jo.approver')
  await approve.click()
  await expect(page.getByText('approved', { exact: true }).first()).toBeVisible()
  await page.reload()
  await expect(approve).toHaveCount(0)
  await expect(page.getByText('approved', { exact: true }).first()).toBeVisible()
})

for (const [path, heading] of [['chat', 'Sample book request'], ['contact', 'Sample books']]) {
  test(`Direct customer link opens ${path}`, async ({page}) => {
    await page.goto('./' + path)
    await expect(page.getByRole('heading', { level: 1 })).toContainText(heading)
    await expect(page.locator('textarea')).toBeVisible()
  })
}

test('Knowledge capture: a synthetic transcript becomes draft rules linked to timestamps', async ({ page }) => {
  await page.goto('./#/capture')
  await asUser(page, 'alex.admin')
  await page.getByRole('button', { name: 'Production planner: rush jobs' }).click()
  await expect(page.getByRole('list', { name: 'Timestamped transcript' })).toContainText('0:18')
  await page.getByRole('button', { name: 'Propose rules' }).click()
  await expect(page.getByText('at 0:05')).toBeVisible()
  await expect(page.getByRole('alert').first()).toContainText('Needs a new option or rate')
  for (const b of await page.getByRole('button', { name: 'Reject' }).all()) await b.click()
  await page.getByRole('button', { name: 'Accept' }).first().click()
  await page.getByRole('button', { name: /Save decisions/ }).click()
  await expect(page).toHaveURL(/approvals\/rules\/\d+/)
})

test('Rules: a plain-English description becomes a checked draft rule', async ({ page }) => {
  await page.goto('./#/admin/rules')
  await asUser(page, 'alex.admin')
  await page.getByRole('button', { name: /^Hanger cards can hold at most 12/ }).click()
  await page.getByRole('button', { name: 'Draft the rule' }).click()
  const drafted = page.getByRole('region', { name: 'Drafted rule' })
  await expect(drafted).toContainText('Is this what you meant?')
  await expect(drafted).toContainText('How the engine reads it')
  await expect(drafted).toContainText(/Tried on \d+ saved quotes/)
  await page.getByRole('button', { name: 'Yes, this is right' }).click()
  // the normal editor opens for a last check, then the rule joins the unsaved draft
  await expect(page.getByRole('dialog')).toContainText('New rule')
  await page.getByRole('dialog').getByRole('button', { name: 'Keep change in draft' }).click()
  await expect(page.getByText('Hanger card colourway limit')).toBeVisible()
  await expect(page.getByText('new', { exact: true }).first()).toBeVisible()
})

test('Staff review on mobile covers corrections, no and yes',async({page})=>{
  await page.setViewportSize({width:375,height:812})
  await page.goto('./#/lab/review')
  await page.getByText('Not quite',{exact:true}).click()
  await page.getByLabel(/Correction/).fill('Use 12%')
  await page.getByText('Review correction',{exact:true}).click()
  await expect(page.getByText(/extra 12%/)).toBeVisible()
  const result=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']).analyze()
  expect(result.violations).toEqual([])
  await page.getByRole('button',{name:'No',exact:true}).click()
  await expect(page.getByText(/Staff decision recorded/)).toBeVisible()
  await page.getByText('Yes, that’s right').click()
  await expect(page.getByText(/Staff decision recorded/)).toBeVisible()
})
