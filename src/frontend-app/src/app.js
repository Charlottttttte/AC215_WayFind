import {buildRequest, normalizeResponse, searchCourses, rankingLabel, courseNotices} from './api.mjs';
import {mockSearch} from './mock.mjs';
import {courseKey, toggleCourse, courseLabel} from './shortlist.mjs';

const $ = id => document.getElementById(id);
const form = $('search-form');
let saved = new Map();
let lastSearch;

function element(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function sourceLinks(course, synthetic) {
  const links = element('div', '', 'sources');
  course.source_urls.forEach((url, i) => {
    const link = element('a', synthetic ? `Sample link ${i + 1} ↗` : `Source ${i + 1} ↗`);
    link.href = url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    links.append(link);
  });
  if (!course.source_urls.length) links.append(element('p', 'Source link not provided.'));
  return links;
}

function updateSaveButtons() {
  document.querySelectorAll('[data-course-key]').forEach(button => {
    const isSaved = saved.has(button.dataset.courseKey);
    button.textContent = isSaved ? 'Saved ✓' : 'Save course +';
    button.setAttribute('aria-pressed', String(isSaved));
  });
}

function renderShortlist() {
  const container = $('shortlist');
  container.replaceChildren();
  $('shortlist-count').textContent = `${saved.size} saved`;
  if (!saved.size) container.append(element('p', 'See something interesting? Choose “Save course” on a result to keep it here.', 'shortlist-empty'));
  for (const [key, {course, synthetic, datasetVersion, rankerVersion, rankingMode}] of saved) {
    const row = element('article', '', 'saved-course');
    const heading = element('div', '', 'saved-heading');
    const title = element('div');
    title.append(element('p', `${courseLabel(course)}${synthetic ? ' · Synthetic sample' : ''}`, 'card-label'), element('h3', course.title));
    const remove = element('button', 'Remove', 'text-button');
    remove.type = 'button';
    remove.setAttribute('aria-label', `Remove ${courseLabel(course)} from shortlist`);
    remove.addEventListener('click', () => {
      saved.delete(key);
      renderShortlist();
      updateSaveButtons();
      $('shortlist-status').textContent = `${courseLabel(course)} removed from your shortlist.`;
      $('shortlist-title').setAttribute('tabindex', '-1');
      $('shortlist-title').focus();
    });
    heading.append(title, remove);
    row.append(heading, element('p', `${course.term || 'Term not provided'} · Dataset: ${datasetVersion || 'Version not provided'}`, 'hint'), sourceLinks(course, synthetic));
    if (!synthetic) row.append(element('p', rankingLabel({ranking_mode: rankingMode, ranker_version: rankerVersion}), 'hint'));
    container.append(row);
  }
}

function renderCard(course, synthetic, datasetVersion, ranking = {}) {
  const card = element('article', '', 'course-card');
  const meta = element('div', '', 'course-meta');
  meta.append(element('span', courseLabel(course)), element('span', course.term || 'Term not provided'));
  card.append(meta, element('h3', course.title));
  if (synthetic) card.append(element('p', 'Synthetic sample · not a real course', 'sample-label'));
  if (course.requirement_area) card.append(element('p', `Catalog category: ${course.requirement_area}`, 'hint'));
  if (course.description) card.append(element('p', course.description));
  const context = element('details', '', 'course-context');
  context.open = true;
  context.append(element('summary', 'Read supporting course context'), element('blockquote', course.context || 'Supporting context was not provided by the search service.'));
  card.append(context, sourceLinks(course, synthetic), element('p', `Source retrieved: ${course.retrieved_at || 'Date not provided'}`, 'hint'));
  const notices = courseNotices(course);
  if (notices.length) card.append(element('p', notices.join(' '), 'uncertainty'));
  const save = element('button', 'Save course +', 'secondary-button save-course');
  save.type = 'button';
  save.dataset.courseKey = courseKey(course, synthetic);
  save.setAttribute('aria-label', `Save or unsave ${courseLabel(course)}`);
  save.addEventListener('click', () => {
    saved = toggleCourse(saved, course, synthetic, datasetVersion, ranking);
    const isSaved = saved.has(courseKey(course, synthetic));
    renderShortlist();
    updateSaveButtons();
    $('shortlist-status').textContent = `${courseLabel(course)} ${isSaved ? 'saved to' : 'removed from'} your shortlist${synthetic ? ' as a synthetic sample' : ''}.`;
  });
  card.append(save);
  return card;
}

function renderEmpty() {
  const empty = element('div', '', 'empty-state no-matches');
  empty.append(element('div', '↗', 'compass'), element('h3', 'Try a different direction.'), element('p', 'No courses were returned for this search. Try a broader topic, fewer constraints, or one of the example interests.'));
  const edit = element('button', 'Edit my interests', 'secondary-button');
  edit.type = 'button';
  edit.addEventListener('click', () => $('interests').focus());
  empty.append(edit);
  $('results').append(empty);
}

async function runSearch(search) {
  if ($('submit').disabled) return;
  lastSearch = search;
  const {payload, synthetic, scenario, interests, includeProfile} = search;
  $('error').hidden = true;
  $('retry-search').hidden = true;
  $('results').replaceChildren();
  $('provenance').textContent = '';
  $('search-summary').textContent = `Exploring: ${interests} · ${includeProfile ? 'With profile context' : 'Interests only'}`;
  $('search-summary').hidden = false;
  $('mode-label').textContent = synthetic ? 'Synthetic preview' : 'Live search';
  $('status').textContent = synthetic ? 'Loading synthetic sample results…' : 'Searching for courses…';
  $('results').setAttribute('aria-busy', 'true');
  $('submit').disabled = true;
  $('try-demo').disabled = true;
  const loading = element('div', '', 'loading-cards');
  loading.setAttribute('aria-hidden', 'true');
  for (let i = 0; i < 3; i++) {
    const card = element('div', '', 'loading-card');
    card.append(element('span'), element('span'), element('span'));
    loading.append(card);
  }
  $('results').append(loading);
  try {
    const data = synthetic ? normalizeResponse(await mockSearch(scenario)) : await searchCourses(payload);
    $('results').replaceChildren();
    $('status').textContent = data.results.length ? `${data.results.length} ${synthetic ? 'synthetic sample results' : 'courses returned'}. Review the sources and save courses that interest you.` : 'No matches found.';
    $('provenance').textContent = `Dataset: ${data.dataset_version || 'Version not provided'} · ${synthetic ? 'Interface preview only; not real retrieval.' : rankingLabel(data)}`;
    for (const course of data.results) $('results').append(renderCard(course, synthetic, data.dataset_version, data));
    if (!data.results.length) renderEmpty();
    updateSaveButtons();
    if (window.matchMedia('(max-width: 700px)').matches) $('results-title').scrollIntoView({behavior: 'smooth', block: 'start'});
  } catch (error) {
    $('results').replaceChildren();
    $('status').textContent = 'Search could not be completed. Your shortlist is still here.';
    $('error').textContent = error.message;
    $('error').hidden = false;
    $('retry-search').hidden = false;
  } finally {
    $('results').setAttribute('aria-busy', 'false');
    $('submit').disabled = false;
    $('try-demo').disabled = false;
  }
}

form.addEventListener('submit', event => {
  event.preventDefault();
  if ($('submit').disabled) return;
  const profile = Object.fromEntries(new FormData(form));
  try {
    const payload = buildRequest(profile);
    runSearch({payload, interests: profile.interests.trim(), includeProfile: profile.include_profile === 'on', synthetic: $('mock-mode').checked, scenario: $('scenario').value});
  } catch (error) {
    $('error').textContent = error.message;
    $('error').hidden = false;
    $('status').textContent = 'Update your interests to continue.';
    $('interests').focus();
  }
});

$('retry-search').addEventListener('click', () => lastSearch && runSearch(lastSearch));
$('try-demo').addEventListener('click', () => {
  if ($('submit').disabled) return;
  if (!$('interests').value.trim()) $('interests').value = 'Interpretable machine learning and responsible AI';
  $('mock-mode').checked = true;
  $('scenario').value = 'success';
  form.requestSubmit();
});
function updateDirectionField() {
  const custom = $('goal').value === 'other';
  $('custom-direction-field').hidden = !custom;
  $('custom-direction').disabled = !custom;
}

$('goal').addEventListener('change', updateDirectionField);
updateDirectionField();

document.querySelectorAll('[data-example]').forEach(button => button.addEventListener('click', () => {
  $('interests').value = button.dataset.example;
  $('goal').value = button.dataset.goal;
  updateDirectionField();
  $('interests').focus();
}));
