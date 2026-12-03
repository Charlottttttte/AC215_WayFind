import {normalizeMetadata, safeSourceUrl} from './metadata.mjs';
export {safeSourceUrl};

export function buildRequest(profile) {
  const interests = String(profile.interests || '').trim();
  if (!interests) throw new Error('Tell us what you would like to explore.');
  // Keep the topic intact by default. Degree/career text can dilute its embedding.
  if (interests.length > 4000) throw new Error('Keep your search within 4,000 characters.');
  if (profile.include_profile !== true && profile.include_profile !== 'on') return {query: interests, top_k: 5};
  const labels = {
    economics_econometrics: 'Economics & Econometrics',
    finance: 'Finance & Financial Economics',
    machine_learning: 'AI & Machine Learning',
    statistical_modeling: 'Statistics & Statistical Modeling',
    applied_data_science: 'Applied Data Science',
    data_systems: 'Data Engineering & Computing Systems',
    scientific_computing: 'Scientific Computing & Mathematical Modeling',
    algorithms: 'Algorithms & Computer Science Foundations',
    responsible_ai: 'Responsible & Human-Centered AI',
    visualization: 'Data Visualization',
  };
  const goal = profile.goal === 'other' ? String(profile.custom_direction || '').trim()
    : Object.hasOwn(labels, profile.goal) ? labels[profile.goal] : '';
  const background = String(profile.background || '').trim();
  const completed = String(profile.completed || '').split(',').map(x => x.trim()).filter(Boolean);
  const query = [`Interests: ${interests}`, goal && `Direction: ${goal}`, background && `Background: ${background}`, completed.length && `Completed courses: ${completed.join(', ')}`].filter(Boolean).join('\n');
  if (query.length > 4000) throw new Error('Keep your combined interests and profile within 4,000 characters.');
  return {query, top_k: 5};
}

export function normalizeResponse(data) {
  if (!data || !Array.isArray(data.results)) throw new Error('The search service returned an unexpected response. Please try again.');
  const text = value => typeof value === 'string' ? value : '';
  const results = data.results.map(row => {
    if (!row || typeof row.course_id !== 'string' || !row.course_id.trim() || typeof row.title !== 'string' || !row.title.trim()) throw new Error('A course result is missing its ID or title. Please try again.');
    return {...normalizeMetadata(row), course_id: row.course_id, canonical_course_id: text(row.canonical_course_id),
      subject_catalog: text(row.subject_catalog) || row.course_id, school: text(row.school),
      source_course_id: text(row.source_course_id), course_id_type: text(row.course_id_type),
      offering_ids: (Array.isArray(row.offering_ids) ? row.offering_ids : []).filter(x => typeof x === 'string'),
      title: row.title, term: text(row.term), requirement_area: text(row.requirement_area),
      context: text(row.context), description: text(row.description), retrieved_at: text(row.retrieved_at),
      source_urls: (Array.isArray(row.source_urls) ? row.source_urls : []).map(safeSourceUrl).filter(Boolean),
      missing_or_uncertain_fields: (Array.isArray(row.missing_or_uncertain_fields) ? row.missing_or_uncertain_fields : []).filter(x => typeof x === 'string')};
  });
  return {results, dataset_version: text(data.dataset_version),
    ranking_mode: text(data.ranking_mode) || 'not_reported',
    model_version: text(data.model_version) || text(data.ranker_version) || null,
    ranker_version: text(data.model_version) || text(data.ranker_version) || null,
    ranker_artifact_sha256: text(data.ranker_artifact_sha256) || null};
}

export function rankingLabel(data) {
  if (data.ranking_mode === 'reranked' && data.ranker_version) return `Ranker: ${data.ranker_version}`;
  if (data.ranking_mode === 'embedding') return 'Embedding baseline';
  return 'Ranker version not reported';
}

export function courseNotices(course) {
  // Keep source flags in the API record; translate them only for student-facing text.
  const flags = new Set(course.missing_or_uncertain_fields || []);
  const notices = [];
  if (flags.has('term') || flags.has('term_specific_offering_unverified')) {
    notices.push('Semester and scheduling details haven’t been verified. Check the course source.');
  } else if (flags.has('meeting_days') || flags.has('meeting_time')) {
    notices.push('Scheduling details haven’t been verified. Check the course source.');
  }
  const missing = [
    ['instructors', 'instructor information'], ['credits', 'credit information'],
    ['requirement_area', 'degree requirement information'], ['description', 'a course description'],
    ['source_urls', 'a course source link'],
  ].filter(([flag]) => flags.has(flag)).map(([, label]) => label);
  if (missing.length) notices.push(`This record doesn’t include ${missing.join(', ')}.`);
  if (flags.has('multiple_sections_meeting_schedule') || flags.has('additional_sections_not_listed_in_meeting_fields')) {
    notices.push('Schedules may vary by section. Check the course source.');
  }
  const understood = new Set(['term', 'term_specific_offering_unverified', 'meeting_days', 'meeting_time',
    'instructors', 'credits', 'requirement_area', 'description', 'source_urls',
    'multiple_sections_meeting_schedule', 'additional_sections_not_listed_in_meeting_fields',
    'course_id_is_catalog_code', 'course_id_not_numeric_harvard_id']);
  if ([...flags].some(flag => !understood.has(flag))) {
    notices.push('Some course details still need verification. Check the course source.');
  }
  return notices;
}

export async function searchCourses(payload, {fetchImpl = globalThis.fetch, timeoutMs = 15000} = {}) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  let requestId = '';
  try {
    const response = await fetchImpl('/api/search', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload), signal:controller.signal});
    const suppliedId = response.headers?.get('X-Request-ID') || '';
    requestId = /^[A-Za-z0-9_-]{1,64}$/.test(suppliedId) ? suppliedId : '';
    if (!response.ok) {
      const problem = await response.json().catch(() => ({}));
      if (problem.code === 'SEARCH_NOT_CONFIGURED') throw new Error('Live course search is not connected yet. Use “Try a sample search” to explore the interface.');
      if (problem.code === 'RANKER_UNAVAILABLE') throw new Error('The configured course ranker could not load. Please try again after the service is restored.');
      if (problem.code === 'RANKER_PREDICTION_FAILED') throw new Error('The course ranker could not score this search. Please try again.');
      if (response.status === 422) throw new Error('The search request is invalid. Check your interests and try again.');
      throw new Error(`Search is unavailable (HTTP ${response.status}). Please try again shortly.`);
    }
    return {...normalizeResponse(await response.json()), request_id: requestId};
  } catch (error) {
    let failure = error;
    if (error.name === 'AbortError') failure = new Error('Search took too long. Please try again.');
    if (error instanceof TypeError) failure = new Error('Could not reach the search service. Check your connection and try again.');
    if (error instanceof SyntaxError) failure = new Error('The search service returned unreadable data. Please try again.');
    if (requestId) failure.requestId = requestId;
    throw failure;
  } finally {clearTimeout(timeout);}
}
