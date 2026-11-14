// Session-only state: no profile or course information is written to browser storage.
export function courseKey(course, synthetic) {
  const identity = course.canonical_course_id || [course.school || '', course.course_id];
  return JSON.stringify([synthetic ? 'synthetic' : 'live', identity]);
}

export function toggleCourse(saved, course, synthetic, datasetVersion, ranking = {}) {
  const next = new Map(saved);
  const key = courseKey(course, synthetic);
  if (next.has(key)) next.delete(key);
  else next.set(key, {course, synthetic, datasetVersion,
    rankerVersion: ranking.ranker_version || null,
    rankingMode: ranking.ranking_mode || 'not_reported',
    rankerArtifactSha256: ranking.ranker_artifact_sha256 || null});
  return next;
}

export function courseLabel(course) {
  return [course.subject_catalog || course.course_id, course.school || 'Institution not provided'].join(' · ');
}
