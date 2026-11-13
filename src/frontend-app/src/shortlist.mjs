// Session-only state: no profile or course information is written to browser storage.
export function courseKey(course, synthetic) {
  return JSON.stringify([synthetic ? 'synthetic' : 'live', course.course_id]);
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
