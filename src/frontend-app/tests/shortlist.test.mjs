import test from 'node:test';
import assert from 'node:assert/strict';
import {courseKey, toggleCourse} from '../src/shortlist.mjs';
import {buildRequest, normalizeResponse, rankingLabel, searchCourses} from '../src/api.mjs';

const course = {course_id:'TEST-101', title:'Synthetic fixture', source_urls:[]};
test('economics profile searches the stated interests by default through the API', async () => {
  const payload = buildRequest({background:'masters in economics', goal:'other', custom_direction:'Quant finance',
    interests:' finance or econometrics ', completed:'STAT 111'});
  assert.equal(payload.query, 'finance or econometrics');
  assert.equal(payload.top_k, 5);
  const data = await searchCourses(payload, {fetchImpl:async (url, options) => {
    assert.equal(url, '/api/search');
    assert.deepEqual(JSON.parse(options.body), {query:'finance or econometrics', top_k:5});
    return {ok:true, json:async () => ({results:[course], ranking_mode:'reranked', model_version:'fixture-v1'})};
  }});
  assert.equal(data.results[0].course_id, course.course_id);
  assert.throws(() => buildRequest({interests:'   '}), /Tell us what/);
});
test('profile context is included only when explicitly selected', () => {
  const profile = {background:'masters in economics', goal:'other', custom_direction:'Quant finance',
    interests:'finance or econometrics', completed:'STAT 111, STAT 139'};
  for (const include_profile of [true, 'on']) {
    assert.equal(buildRequest({...profile, include_profile}).query,
      'Interests: finance or econometrics\nDirection: Quant finance\nBackground: masters in economics\nCompleted courses: STAT 111, STAT 139');
  }
  assert.equal(buildRequest({...profile, include_profile:false}).query, 'finance or econometrics');
});
test('an undecided or unknown direction never silently adds an ML career goal', () => {
  for (const goal of ['still_exploring', '', undefined, 'unknown', '__proto__']) {
    const payload = buildRequest({interests:'forecasting', goal, include_profile:true, custom_direction:'unused'});
    assert.equal(payload.query, 'Interests: forecasting');
  }
});
test('selected and custom directions are explicit query context, not filters', () => {
  const profile = {interests:'forecasting', include_profile:'on'};
  assert.deepEqual(buildRequest({...profile, goal:'statistical_modeling', custom_direction:'ignored'}),
    {query:'Interests: forecasting\nDirection: Statistics & Statistical Modeling', top_k:5});
  assert.deepEqual(buildRequest({...profile, goal:'other', custom_direction:' causal inference '}),
    {query:'Interests: forecasting\nDirection: causal inference', top_k:5});
  assert.deepEqual(buildRequest({...profile, goal:'other', custom_direction:'   '}),
    {query:'Interests: forecasting', top_k:5});
});
test('native model_version reaches the UI and saved provenance through /api/search', async () => {
  const data = await searchCourses({query:'statistics', top_k:5}, {fetchImpl:async (url, options) => {
    assert.equal(url, '/api/search');
    assert.equal(JSON.parse(options.body).query, 'statistics');
    return {ok:true, json:async () => ({results:[course], dataset_version:'courses-v1',
      ranking_mode:'reranked', model_version:'linear-labels-v1-123', ranker_version:'older-alias'})};
  }});
  assert.equal(rankingLabel(data), 'Ranker: linear-labels-v1-123');
  const saved = toggleCourse(new Map(), data.results[0], false, data.dataset_version, data);
  assert.equal(saved.get(courseKey(course, false)).rankerVersion, data.model_version);
});
test('saving and unsaving the same course does not duplicate it or mutate prior state', () => {
  const before = new Map();
  const after = toggleCourse(before, course, false, 'version-a');
  assert.equal(before.size, 0);
  assert.equal(after.size, 1);
  assert.equal(toggleCourse(after, course, false, 'version-a').size, 0);
  assert.equal(after.size, 1);
});

test('model provenance stays with a saved course across later searches', () => {
  const first = {ranking_mode:'reranked', ranker_version:'ranker-v1', ranker_artifact_sha256:'a'.repeat(64)};
  let saved = toggleCourse(new Map(), course, false, 'dataset-a', first);
  saved = toggleCourse(saved, {...course, course_id:'TEST-202'}, false, 'dataset-b', {...first, ranker_version:'ranker-v2'});
  const original = saved.get(courseKey(course, false));
  assert.equal(original.rankerVersion, 'ranker-v1');
  assert.equal(original.rankerArtifactSha256, first.ranker_artifact_sha256);
  assert.equal(original.datasetVersion, 'dataset-a');
});

test('response metadata distinguishes a ranker, baseline, and legacy API', () => {
  const data = normalizeResponse({results:[course], dataset_version:'data-v1', ranking_mode:'reranked', ranker_version:'ranker-v1'});
  assert.equal(rankingLabel(data), 'Ranker: ranker-v1');
  assert.equal(rankingLabel(normalizeResponse({results:[], ranking_mode:'embedding'})), 'Embedding baseline');
  assert.equal(rankingLabel(normalizeResponse({results:[]})), 'Ranker version not reported');
});

test('model failure produces an explicit error instead of preview results', async () => {
  await assert.rejects(searchCourses({query:'course'}, {fetchImpl:async () => ({ok:false, status:503,
    json:async () => ({code:'RANKER_UNAVAILABLE'})})}), /ranker could not load/);
  await assert.rejects(searchCourses({query:'course'}, {fetchImpl:async () => ({ok:false, status:503,
    json:async () => ({code:'RANKER_PREDICTION_FAILED'})})}), /ranker could not score/);
});
test('synthetic and live courses with the same ID remain separately labeled', () => {
  let saved = toggleCourse(new Map(), course, false, 'live-a');
  saved = toggleCourse(saved, course, true, 'sample-a');
  assert.equal(saved.size, 2);
  assert.equal(saved.get(courseKey(course, false)).synthetic, false);
  assert.equal(saved.get(courseKey(course, true)).synthetic, true);
});
test('saving a second course preserves the first source record and dataset version', () => {
  let saved = toggleCourse(new Map(), course, false, 'version-a');
  saved = toggleCourse(saved, {...course, course_id:'TEST-202'}, false, 'version-b');
  assert.equal(saved.get(courseKey(course, false)).datasetVersion, 'version-a');
  assert.deepEqual(saved.get(courseKey(course, false)).course, course);
});
test('optional catalog category is preserved without accepting unsafe source links', () => {
  const data = normalizeResponse({results:[{...course, requirement_area:'Statistics elective', source_urls:['javascript:alert(1)', 'https://example.com/course']}]});
  assert.equal(data.results[0].requirement_area, 'Statistics elective');
  assert.deepEqual(data.results[0].source_urls, ['https://example.com/course']);
  assert.equal(normalizeResponse({results:[course]}).results[0].requirement_area, '');
});
