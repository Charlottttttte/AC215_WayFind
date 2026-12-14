import {test, expect} from '@playwright/test';
import {writeFileSync} from 'node:fs';
import {safeSourceUrl} from '../../src/metadata.mjs';

// No mock routes, synthetic data, cloud credentials or hard-coded MS4 model.
// The release owner can pin the expected identity when verifying a new rollout.
function assertRelease(data) {
  expect(data.ranking_mode).toBe('reranked');
  for (const key of ['dataset_version','model_version','embedding_model']) {
    expect(typeof data[key]).toBe('string');
    expect(data[key].length).toBeGreaterThan(0);
    expect(data[key]).not.toMatch(/synthetic|fixture/i);
  }
  expect(data.ranker_artifact_sha256).toMatch(/^[a-f0-9]{64}$/);
  for (const [variable,field] of [
    ['E2E_EXPECTED_DATASET_VERSION','dataset_version'],
    ['E2E_EXPECTED_MODEL_VERSION','model_version'],
    ['E2E_EXPECTED_ARTIFACT_SHA256','ranker_artifact_sha256'],
  ]) {
    if (process.env[variable]) expect(data[field],variable).toBe(process.env[variable]);
  }
}

async function ready(request) {
  expect((await request.get('/healthz')).status()).toBe(200);
  const readiness=await request.get('/readyz');
  expect(readiness.status()).toBe(200);
  expect((await readiness.json()).backend).toBe('ready');
  const status=await request.get('/api/status');
  expect(status.status()).toBe(200);
  const data=await status.json();
  assertRelease(data);
  expect(data.courses).toBeGreaterThan(0);
  expect(data.chunks).toBeGreaterThan(0);
  return data;
}

test('exposed API is ready, validates inputs and serves the active release',async({request},testInfo)=>{
  const release=await ready(request);
  for (const body of [{query:' '},{query:'test',top_k:true},{query:'test',unexpected:'private-profile-marker'}]) {
    const response=await request.post('/api/search',{
      data:body,headers:{'X-Request-ID':'ms5-hosted-validation'},
    });
    expect(response.status()).toBe(422);
    expect(response.headers()['x-request-id']).toBe('ms5-hosted-validation');
    expect(await response.text()).not.toContain('private-profile-marker');
  }
  const response=await request.post('/api/search',{
    data:{query:'financial econometrics and time series',top_k:3},
    headers:{'X-Request-ID':'ms5-hosted-search'},
  });
  expect(response.status()).toBe(200);
  expect(response.headers()['x-request-id']).toBe('ms5-hosted-search');
  const data=await response.json();
  assertRelease(data);
  for (const key of ['dataset_version','model_version','ranker_artifact_sha256']) expect(data[key]).toBe(release[key]);
  expect(data.results.length).toBeGreaterThan(0);
  expect(data.results.length).toBeLessThanOrEqual(3);
  expect(new Set(data.results.map(course=>course.canonical_course_id)).size).toBe(data.results.length);
  for (const course of data.results) {
    expect(course.course_id).toBe(course.canonical_course_id);
    expect(course.school).toBeTruthy();
    expect(course.title).toBeTruthy();
    expect(course.context).toBeTruthy();
    expect(course.source_urls.map(safeSourceUrl).filter(Boolean).length).toBeGreaterThan(0);
    expect(['approved','not_approved','unknown']).toContain(course.approval.status);
  }
  const path=testInfo.outputPath('deployment-verification.json');
  writeFileSync(path,JSON.stringify({recorded_at_utc:new Date().toISOString(),
    app_url:process.env.E2E_APP_URL,release,request_id:response.headers()['x-request-id'],response:data},null,2));
  await testInfo.attach('deployment-release-and-response',{path,contentType:'application/json'});
});

for (const [device,viewport] of [['desktop',{width:1440,height:1000}],['mobile',{width:390,height:844}]]) {
  test(`${device}: live profile → sourced cards → shortlist → retry`,async({page},testInfo)=>{
    // Browser journeys also work against the current deployment, before the
    // new readiness routes ship. The separate API test always requires them.
    await page.setViewportSize(viewport);
    await page.goto('/');
    await expect(page.getByLabel('Use synthetic sample results')).not.toBeChecked();
    await page.getByLabel('Your background').fill('Masters in economics');
    await page.getByLabel('What is your direction?').selectOption('economics_econometrics');
    await page.getByLabel('What would you like to explore?').fill('financial econometrics and time series');
    await page.screenshot({path:testInfo.outputPath(`${device}-profile.png`)});
    if (process.env.RECORD_DEMO==='1') await page.waitForTimeout(1500);
    const pending=page.waitForResponse(r=>r.url().endsWith('/api/search') && r.request().method()==='POST');
    await page.getByRole('button',{name:'Explore courses'}).click();
    const response=await pending;
    expect(response.status()).toBe(200);
    expect(response.request().postDataJSON()).toEqual({query:'financial econometrics and time series',top_k:5});
    const data=await response.json();
    assertRelease(data);
    expect(response.headers()['x-request-id']).toMatch(/^[A-Za-z0-9_-]{1,64}$/);
    const evidencePath=testInfo.outputPath(`${device}-search.json`);
    writeFileSync(evidencePath,JSON.stringify({recorded_at_utc:new Date().toISOString(),
      app_url:process.env.E2E_APP_URL,viewport,request:response.request().postDataJSON(),
      request_id:response.headers()['x-request-id'],response:data},null,2));
    await testInfo.attach(`${device}-live-response`,{path:evidencePath,contentType:'application/json'});
    const cards=page.locator('.course-card');
    expect(data.results.length).toBeGreaterThan(0);
    await expect(cards).toHaveCount(data.results.length);
    await expect(page.locator('#mode-label')).toHaveText('Live search');
    await expect(page.locator('#provenance')).toContainText(data.model_version);
    await expect(page.locator('#provenance')).toContainText(data.dataset_version);
    for (const [index,course] of data.results.entries()) {
      const card=cards.nth(index);
      await expect(card.getByRole('heading')).toHaveText(course.title);
      await expect(card).toContainText(course.school);
      await expect(card.getByRole('blockquote')).toHaveText(course.context);
      const source=course.source_urls.map(safeSourceUrl).find(Boolean);
      expect(source).toBeTruthy();
      await expect(card.getByRole('link',{name:'Source 1'})).toHaveAttribute('href',source);
      await expect(card).toContainText('program advisor');
    }
    await cards.first().getByText('Inspect approval, aliases and syllabus evidence').click();
    await page.screenshot({path:testInfo.outputPath(`${device}-recommendations.png`),fullPage:true});
    await cards.first().getByRole('button',{name:/Save or unsave/}).click();
    await expect(page.locator('#shortlist-count')).toHaveText('1 saved');
    await expect(page.locator('.saved-course')).toContainText(data.results[0].title);
    await expect(page.locator('.saved-course')).toContainText(data.dataset_version);
    await page.locator('#shortlist-title').scrollIntoViewIfNeeded();
    await page.screenshot({path:testInfo.outputPath(`${device}-shortlist.png`)});
    if (process.env.RECORD_DEMO==='1') await page.waitForTimeout(1500);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);

    // Explicit client-only fault injection: never bring down the deployed API.
    // Real service recovery is covered by proxy tests, not claimed by this step.
    await page.route('**/api/search',route=>route.abort('connectionfailed'));
    await page.getByRole('button',{name:'Explore courses'}).click();
    await expect(page.locator('#error')).toContainText('Could not reach the search service');
    await expect(cards).toHaveCount(0);
    await expect(page.locator('#shortlist-count')).toHaveText('1 saved');
    await expect(page.getByLabel('Use synthetic sample results')).not.toBeChecked();
    await page.unroute('**/api/search');
    const retry=page.waitForResponse(r=>r.url().endsWith('/api/search') && r.request().method()==='POST');
    await page.getByRole('button',{name:'Retry this search'}).click();
    expect((await retry).status()).toBe(200);
    await expect(cards.first()).toBeVisible();
    await expect(page.locator('#error')).toBeHidden();
  });
}
