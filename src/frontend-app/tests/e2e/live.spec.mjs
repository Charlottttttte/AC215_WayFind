import {test,expect} from '@playwright/test';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';

const artifactBytes=readFileSync(new URL('../../../model-deploy/artifacts/ranker.json',import.meta.url));
const artifact=JSON.parse(artifactBytes.toString('utf8'));
test('real local frontend calls MiniLM/Chroma and the pinned MS4 ranker',async({page},testInfo)=>{
  const holdForDemo=async()=>{if(process.env.RECORD_DEMO==='1') await page.waitForTimeout(1500);};
  await page.goto('/');
  await expect(page.getByLabel('Use synthetic sample results')).not.toBeChecked();
  await page.getByLabel('Your background').fill('Masters in economics');
  await page.getByLabel('What is your direction?').selectOption('economics_econometrics');
  await page.getByLabel('What would you like to explore?').fill('financial econometrics and time series');
  await page.screenshot({path:testInfo.outputPath('local-profile.png')});
  await holdForDemo();
  const pending=page.waitForResponse(r=>r.url().endsWith('/api/search'));
  await page.getByRole('button',{name:'Explore courses'}).click();
  const response=await pending;
  expect(response.status()).toBe(200);
  const data=await response.json();
  expect(data.ranking_mode).toBe('reranked');
  expect(data.embedding_model).toBe('all-MiniLM-L6-v2 (onnx)');
  expect(data.model_version).toBe(artifact.model_version);
  expect(data.ranker_artifact_sha256).toBe(createHash('sha256').update(artifactBytes).digest('hex'));
  expect(data.dataset_version).toBe(artifact.metadata.course_dataset_version);
  expect(data.results.length).toBeGreaterThan(0);
  for(const course of data.results){
    expect(course.course_id).toBe(course.canonical_course_id);
    expect(course.school).toBeTruthy();
    expect(course.context).toBeTruthy();
    expect(course.source_urls.length).toBeGreaterThan(0);
    expect(course.approval.status).toBe('unknown');
    expect(course.syllabi.length).toBeGreaterThan(0);
  }
  const cards=page.locator('.course-card');
  await expect(cards).toHaveCount(data.results.length);
  await expect(page.locator('#provenance')).toContainText(artifact.model_version);
  await expect(cards.first()).toContainText('Approval unknown');
  await cards.first().getByText('Inspect approval, aliases and syllabus evidence').click();
  await cards.first().getByRole('heading').scrollIntoViewIfNeeded();
  await page.screenshot({path:testInfo.outputPath('local-recommendations.png')});
  await holdForDemo();
  await cards.first().getByRole('button',{name:/Save or unsave/}).click();
  await expect(page.locator('#shortlist-count')).toHaveText('1 saved');
  await expect(page.locator('.saved-course')).toContainText('Approval unknown');
  await page.locator('#shortlist-title').scrollIntoViewIfNeeded();
  await page.screenshot({path:testInfo.outputPath('local-shortlist.png')});
  await holdForDemo();
  const evidencePath=testInfo.outputPath('live-search.json');
  writeFileSync(evidencePath,JSON.stringify({recorded_at_utc:new Date().toISOString(),frontend_url:process.env.E2E_APP_URL,
    request:response.request().postDataJSON(),request_id:response.headers()['x-request-id'],response:data},null,2));
  await testInfo.attach('live-api-response',{path:evidencePath,contentType:'application/json'});
});
