import {test, expect} from '@playwright/test';

const cards = page => page.locator('.course-card');
const submit = page => page.getByRole('button',{name:'Explore courses'});
async function search(page, query='financial econometrics') {
  await page.getByLabel('What would you like to explore?').fill(query);
  const response = page.waitForResponse(r => r.url().endsWith('/api/search') && r.request().method()==='POST');
  await submit(page).click();
  return response;
}
async function showResults(page, query) {
  const response = await search(page,query);
  expect(response.status()).toBe(200);
  await expect(cards(page)).toHaveCount(3);
  return response;
}
test.beforeEach(async ({page}) => { await page.goto('/'); });

test('profile submits through the real proxy/API and supporting sources open', async ({page,context}) => {
  await page.getByLabel('Your background').fill('Masters in economics');
  await page.getByLabel('What is your direction?').selectOption('finance');
  await page.getByRole('textbox',{name:'Completed courses Optional',exact:true}).fill('STAT 111');
  await page.getByLabel('Include my background').check();
  const response=await showResults(page);
  expect(response.request().postDataJSON()).toEqual({query:'Interests: financial econometrics\nDirection: Finance & Financial Economics\nBackground: Masters in economics\nCompleted courses: STAT 111',top_k:5});
  expect(response.headers()['x-request-id']).toMatch(/^[a-f0-9]{32}$/);
  await expect(page.locator('#mode-label')).toHaveText('Live search');
  await expect(page.locator('#provenance')).toContainText('synthetic-browser-fixture-v1');
  await expect(page.locator('#provenance')).toContainText('Embedding baseline');
  await expect(cards(page).first().getByRole('blockquote')).toBeVisible();
  await expect(page.locator('a[href^="javascript:"]')).toHaveCount(0);
  await context.route('https://example.edu/**',route=>route.fulfill({contentType:'text/html',body:'<title>Synthetic source</title><h1>Synthetic source fixture</h1>'}));
  const opened=context.waitForEvent('page');
  await cards(page).first().getByRole('link',{name:'Source 1'}).click();
  const source=await opened;
  await expect(source.getByRole('heading')).toHaveText('Synthetic source fixture');
  await source.close();
});

test('interests-only is the default despite optional profile fields', async ({page}) => {
  await page.getByLabel('Your background').fill('Economics');
  await page.getByLabel('What is your direction?').selectOption('finance');
  const response=await showResults(page,'time series');
  expect(response.request().postDataJSON()).toEqual({query:'time series',top_k:5});
  await expect(page.locator('#search-summary')).toContainText('Interests only');
});

test('loading is visible and prevents duplicate submissions', async ({page}) => {
  let calls=0; page.on('request',r=>{if(r.url().endsWith('/api/search')) calls++;});
  await page.getByLabel('What would you like to explore?').fill('e2e:delayed');
  await submit(page).click();
  await expect(page.locator('#status')).toHaveText('Searching for courses…');
  await expect(submit(page)).toBeDisabled();
  await expect(page.locator('#results')).toHaveAttribute('aria-busy','true');
  await expect(page.locator('.loading-card')).toHaveCount(3);
  await page.getByLabel('What would you like to explore?').press('Enter');
  await expect(cards(page)).toHaveCount(3);
  await expect(submit(page)).toBeEnabled();
  await expect(page.locator('#results')).toHaveAttribute('aria-busy','false');
  expect(calls).toBe(1);
});

test('empty result clears old cards, keeps the shortlist and offers an edit action', async ({page}) => {
  await showResults(page);
  await cards(page).first().getByRole('button',{name:/Save or unsave/}).click();
  const response=await search(page,'e2e:no-results'); expect(response.status()).toBe(200);
  await expect(page.locator('#status')).toHaveText('No matches found.');
  await expect(cards(page)).toHaveCount(0);
  await expect(page.locator('#shortlist-count')).toHaveText('1 saved');
  await page.getByRole('button',{name:'Edit my interests'}).click();
  await expect(page.getByLabel('What would you like to explore?')).toBeFocused();
});

test('an upstream failure is visible and retry preserves the exact request and shortlist', async ({page}) => {
  await showResults(page);
  await cards(page).first().getByRole('button',{name:/Save or unsave/}).click();
  const failed=await search(page,'e2e:retry'); expect(failed.status()).toBe(503);
  await expect(page.locator('#error')).toContainText('HTTP 503');
  await expect(page.locator('#error')).toContainText('Request ID:');
  await expect(cards(page)).toHaveCount(0);
  await expect(page.locator('#shortlist-count')).toHaveText('1 saved');
  await page.getByLabel('What would you like to explore?').fill('edited but not submitted');
  const retried=page.waitForResponse(r=>r.url().endsWith('/api/search'));
  await page.getByRole('button',{name:'Retry this search'}).click();
  expect((await retried).request().postDataJSON().query).toBe('e2e:retry');
  await expect(cards(page)).toHaveCount(3);
  await expect(page.locator('#error')).toBeHidden();
});

test('course identity and original evidence survive another search; refresh clears the session', async ({page}) => {
  await showResults(page);
  for(const school of ['Harvard University','Brown University']) {
    await page.getByRole('button',{name:`Save or unsave FIXTURE 101 · ${school}`}).click();
  }
  await expect(page.locator('#shortlist-count')).toHaveText('2 saved');
  await showResults(page,'statistics');
  await expect(page.locator('.saved-course')).toHaveCount(2);
  await expect(page.locator('.saved-course').first()).toContainText('synthetic-browser-fixture-v1');
  await expect(page.locator('.saved-course').first()).toContainText('Test fixture · approval simulated');
  await page.getByRole('button',{name:'Remove FIXTURE 101 · Harvard University from shortlist'}).click();
  await expect(page.locator('#shortlist-count')).toHaveText('1 saved');
  await page.reload();
  await expect(page.locator('#shortlist-count')).toHaveText('0 saved');
});

test('unverified approval, missing schedule and historical syllabus remain explicit', async ({page}) => {
  await showResults(page);
  const brown=cards(page).filter({has:page.getByRole('heading',{name:'Synthetic Financial Markets'})});
  await expect(brown).toContainText('Approval unknown');
  await expect(brown).toContainText('program advisor');
  await expect(brown).toContainText('Scheduling details haven’t been verified');
  await expect(brown).not.toContainText('course_id_is_catalog_code');
  await brown.getByText('Inspect approval, aliases and syllabus evidence').click();
  await expect(brown).toContainText('Syllabus availability unknown');
  await expect(brown).toContainText('Historical syllabus: 2020 Fall');
  await expect(brown).toContainText('does not establish current availability');
});

test('synthetic approvals are labeled and syllabus/alias evidence is inspectable', async ({page}) => {
  await showResults(page);
  const harvard=cards(page).filter({has:page.getByRole('heading',{name:'Synthetic Econometrics'})});
  await expect(harvard).toContainText('Test fixture · approval simulated');
  await expect(harvard).not.toContainText('Listed as approved');
  await harvard.getByText('Inspect approval, aliases and syllabus evidence').click();
  await expect(harvard).toContainText('Decision date: 2026-01-01');
  await expect(harvard).toContainText('Verified aliases: FIXTURE 001');
  await expect(harvard.getByRole('link',{name:/View syllabus/})).toHaveAttribute('href','https://example.edu/fixtures/syllabus');
  await expect(page.getByRole('note')).toContainText('Confirm degree approval with your advisor');
});

test('verified-format decisions display their source without implying degree approval (mock response)', async ({page}) => {
  const response=await showResults(page);
  const data=await response.json();
  const base=data.results[0];
  data.results=['approved','not_approved'].map((status,i)=>({...base,course_id:`harvard:MOCK ${i+1}`,
    canonical_course_id:`harvard:MOCK ${i+1}`,title:`Synthetic decision example ${i+1}`,
    approval:{status,record_type:'verified',source:'https://example.edu/fixtures/approval',date:'2026-01-01'}}));
  await page.route('**/api/search',r=>r.fulfill({json:data}));
  await search(page,'mock decision display');
  await expect(cards(page)).toHaveCount(2);
  await expect(cards(page).nth(0)).toContainText('Listed as approved');
  await expect(cards(page).nth(1)).toContainText('Listed as not approved');
  for(const card of [cards(page).nth(0),cards(page).nth(1)]) await expect(card).toContainText('program advisor');
});

test('blank interests do not send a request or retain stale results', async ({page}) => {
  await showResults(page);
  let calls=0;page.on('request',r=>{if(r.url().endsWith('/api/search')) calls++;});
  await page.getByLabel('What would you like to explore?').fill('   ');
  await submit(page).click();
  await expect(page.locator('#error')).toContainText('Tell us what');
  await expect(cards(page)).toHaveCount(0);
  await expect(page.getByLabel('What would you like to explore?')).toBeFocused();
  expect(calls).toBe(0);
});

test('model failure and malformed data never become preview results (mock responses)', async ({page}) => {
  await page.route('**/api/search',r=>r.fulfill({status:503,json:{code:'RANKER_PREDICTION_FAILED'}}));
  await search(page);
  await expect(page.locator('#error')).toContainText('ranker could not score');
  await expect(page.getByLabel('Use synthetic sample results')).not.toBeChecked();
  await expect(cards(page)).toHaveCount(0);
  await page.unroute('**/api/search');
  await page.route('**/api/search',r=>r.fulfill({json:{results:[{title:'Missing identity'}]}}));
  await search(page);
  await expect(page.locator('#error')).toContainText('missing its ID or title');
});

test('proxy validates unsupported fields and preserves request IDs', async ({request}) => {
  for(const body of [{query:'   '},{query:'test',top_k:true},{query:'test',approval_status:'approved'}]) {
    const response=await request.post('/api/search',{data:body,headers:{'X-Request-ID':'ms4-browser-validation'}});
    expect(response.status()).toBe(422);
    expect(response.headers()['x-request-id']).toBe('ms4-browser-validation');
  }
});

test('a narrow viewport remains usable', async ({page}) => {
  await page.setViewportSize({width:390,height:844});
  await showResults(page);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await expect(submit(page)).toBeEnabled();
  await expect(page.locator('#results')).toHaveAttribute('aria-busy','false');
});
