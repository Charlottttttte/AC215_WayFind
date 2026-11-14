import test from 'node:test';
import assert from 'node:assert/strict';
import {courseKey, toggleCourse, courseLabel} from '../src/shortlist.mjs';
import {buildRequest, normalizeResponse, rankingLabel, searchCourses, courseNotices} from '../src/api.mjs';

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

test('expanded economics results retain institution identity and source/model provenance', async () => {
  const row = {...course, course_id:'brown:ECON 1630', canonical_course_id:'brown:ECON 1630',
    subject_catalog:'ECON 1630', school:'Brown University', source_course_id:'ECON 1630',
    course_id_type:'institution_catalog_code', offering_ids:['brown:ECON 1630|'],
    title:'Econometrics', source_urls:['https://bulletin.brown.edu/search/?P=ECON%201630']};
  const data = await searchCourses(buildRequest({interests:'finance or econometrics'}), {fetchImpl:async (url, options) => {
    assert.equal(url, '/api/search');
    assert.equal(JSON.parse(options.body).query, 'finance or econometrics');
    return {ok:true, json:async () => ({results:[row], dataset_version:'expanded-catalog', ranking_mode:'reranked',
      model_version:'linear-ms3-labels-v0.2-641ab3db15', ranker_artifact_sha256:'b'.repeat(64)})};
  }});
  assert.equal(data.results[0].school, row.school);
  assert.equal(data.results[0].subject_catalog, 'ECON 1630');
  assert.equal(data.results[0].canonical_course_id, row.canonical_course_id);
  assert.deepEqual(data.results[0].offering_ids, row.offering_ids);
  const entry = toggleCourse(new Map(), data.results[0], false, data.dataset_version, data).values().next().value;
  assert.deepEqual(entry.course.source_urls, row.source_urls);
  assert.equal(entry.rankerVersion, data.model_version);
  assert.equal(entry.rankerArtifactSha256, 'b'.repeat(64));
});

test('shortlist distinguishes identical catalog codes at different institutions', () => {
  const brown = {...course, course_id:'brown:ECON 101', canonical_course_id:'brown:ECON 101',
    subject_catalog:'ECON 101', school:'Brown University'};
  const mit = {...brown, course_id:'mit:ECON 101', canonical_course_id:'mit:ECON 101', school:'Massachusetts Institute of Technology'};
  let saved = toggleCourse(new Map(), brown, false, 'expanded');
  saved = toggleCourse(saved, mit, false, 'expanded');
  assert.equal(saved.size, 2);
  // A different term is the same course, not another shortlist item.
  saved = toggleCourse(saved, {...brown, term:'Spring'}, false, 'expanded');
  assert.equal(saved.size, 1);
  assert.equal(saved.values().next().value.course.school, mit.school);
  assert.notEqual(courseKey({...course, school:brown.school}, false), courseKey({...course, school:mit.school}, false));
});

test('finance and econometrics directions enter the query only with profile context', () => {
  for (const [goal, label] of [['finance', 'Finance & Financial Economics'], ['economics_econometrics', 'Economics & Econometrics']]) {
    assert.equal(buildRequest({interests:'time series', goal}).query, 'time series');
    assert.equal(buildRequest({interests:'time series', goal, include_profile:true}).query,
      `Interests: time series\nDirection: ${label}`);
  }
});

test('cards and shortlist labels show catalog code and institution, including missing metadata', () => {
  assert.equal(courseLabel({course_id:'brown:ECON 101', subject_catalog:'ECON 101', school:'Brown University'}),
    'ECON 101 · Brown University');
  assert.equal(courseLabel(course), 'TEST-101 · Institution not provided');
});

test('student notices explain unavailable details without leaking identifier flags or changing API metadata', () => {
  const flags = ['term','meeting_days','meeting_time','instructors','credits',
    'term_specific_offering_unverified','course_id_is_catalog_code'];
  const result = normalizeResponse({results:[{...course, missing_or_uncertain_fields:flags}]}).results[0];
  const notices = courseNotices(result);
  assert.equal(notices.filter(text => text.includes('Semester and scheduling')).length, 1);
  assert.ok(notices.join(' ').includes('Check the course source.'));
  assert.ok(notices.join(' ').includes('instructor information'));
  assert.ok(notices.join(' ').includes('credit information'));
  assert.ok(!notices.join(' ').includes('course_id') && !notices.join(' ').includes('meeting_days'));
  assert.deepEqual(result.missing_or_uncertain_fields, flags);
});

test('catalog-code identity alone is not a student warning', () => {
  assert.deepEqual(courseNotices({...course, missing_or_uncertain_fields:
    ['course_id_is_catalog_code','course_id_not_numeric_harvard_id']}), []);
  assert.deepEqual(courseNotices(course), []);
});

test('notices distinguish scheduling gaps, section differences and other unresolved details', () => {
  const result = {...course, term:'2026 Fall', missing_or_uncertain_fields:['meeting_time',
    'multiple_sections_meeting_schedule','description','new_internal_source_flag']};
  const notices = courseNotices(result).join(' ');
  assert.ok(notices.includes('Scheduling details') && !notices.includes('Semester and scheduling'));
  assert.ok(notices.includes('Schedules may vary by section.'));
  assert.ok(notices.includes('a course description'));
  assert.ok(notices.includes('Some course details still need verification.'));
  assert.ok(!notices.includes('new_internal_source_flag'));
  assert.equal(result.term, '2026 Fall');
});
