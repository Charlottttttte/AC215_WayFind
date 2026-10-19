import test from 'node:test';
import assert from 'node:assert/strict';
import {courseKey, toggleCourse} from '../static/shortlist.mjs';
import {normalizeResponse} from '../static/api.mjs';

const course = {course_id:'TEST-101', title:'Synthetic fixture', source_urls:[]};
test('saving and unsaving the same course does not duplicate it or mutate prior state', () => {
  const before = new Map();
  const after = toggleCourse(before, course, false, 'version-a');
  assert.equal(before.size, 0);
  assert.equal(after.size, 1);
  assert.equal(toggleCourse(after, course, false, 'version-a').size, 0);
  assert.equal(after.size, 1);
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
