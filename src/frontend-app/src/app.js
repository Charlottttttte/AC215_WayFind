import {buildRequest, normalizeResponse, searchCourses, rankingLabel, courseNotices, safeSourceUrl} from './api.mjs';
import {approvalNotice} from './metadata.mjs';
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

function evidenceLink(container, label, reference) {
  const url = safeSourceUrl(reference);
  if (!url) return;
  const link = element('a', label);
  link.href = url;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  container.append(link);
}

function courseMetadata(course, synthetic) {
  const panel = element('section', '', 'course-evidence');
  panel.setAttribute('aria-label', 'Approval and syllabus evidence');
  const notice = approvalNotice(course, synthetic);
  panel.append(element('p', notice.label, `approval-badge ${notice.status}`),
    element('p', notice.detail, 'approval-detail'));
  const details = element('details', '', 'metadata-details');
  details.append(element('summary', 'Inspect approval, aliases and syllabus evidence'));
  const approval = course.approval || {};
  if (approval.source) {
    details.append(element('p', `Approval source: ${approval.source}`, 'hint'));
    evidenceLink(details, 'Open approval source ↗', approval.source);
  }
  if (approval.date) details.append(element('p', `Decision date: ${approval.date}`, 'hint'));
  if (approval.notes) details.append(element('p', approval.notes, 'hint'));
  if (course.verified_aliases?.length) {
    details.append(element('p', `Verified aliases: ${course.verified_aliases.join(', ')}`, 'hint'));
    for (const alias of course.alias_provenance) evidenceLink(details, `Alias source: ${alias.alias} ↗`, alias.source_url);
  }
  if (course.also_listed_as?.length) details.append(element('p',
    `Other catalog identities returned with this result: ${course.also_listed_as.join(', ')}`, 'hint'));
  const syllabi = course.syllabi || [];
  if (!syllabi.length || syllabi.every(x => x.status === 'unknown')) {
    details.append(element('p', 'Syllabus availability unknown. Check the course source.', 'hint'));
  }
  for (const syllabus of syllabi.filter(x => x.status !== 'unknown')) {
    const term = syllabus.term || 'term not verified';
    details.append(element('p', syllabus.status === 'available'
      ? `Syllabus available for ${term}. Other offerings need verification.`
      : `Local draft syllabus for ${term}. This does not verify an official syllabus.`, 'hint'));
    if (syllabus.status === 'available') evidenceLink(details, `View syllabus (${term}) ↗`, syllabus.reference);
    evidenceLink(details, `Syllabus evidence source (${term}) ↗`, syllabus.source);
    if (syllabus.notes) details.append(element('p', syllabus.notes, 'hint'));
  }
  if (syllabi.some(x => x.status === 'available') && syllabi.some(x => x.status === 'unknown')) {
    details.append(element('p', 'Some other recorded offerings have unknown syllabus availability.', 'hint'));
  }
  for (const historical of course.historical_syllabi || []) {
    details.append(element('p', `Historical syllabus: ${historical.term || 'past term'}. This does not establish current availability.`, 'hint'));
    evidenceLink(details, `Historical syllabus (${historical.term || 'past term'}) ↗`, historical.reference);
  }
  panel.append(details);
  return panel;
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
    row.append(courseMetadata(course, synthetic));
    const notices = courseNotices(course);
    if (notices.length) row.append(element('p', notices.join(' '), 'uncertainty'));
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
  card.append(courseMetadata(course, synthetic));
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
    $('error').textContent = `${error.message}${error.requestId ? ` Request ID: ${error.requestId}` : ''}`;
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
    $('results').replaceChildren();
    $('provenance').textContent = '';
    $('search-summary').hidden = true;
    $('retry-search').hidden = true;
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
