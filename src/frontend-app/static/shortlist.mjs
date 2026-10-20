// Session-only state: no profile or course information is written to browser storage.
export function courseKey(course, synthetic) {
  return JSON.stringify([synthetic ? 'synthetic' : 'live', course.course_id]);
}

export function toggleCourse(saved, course, synthetic, datasetVersion) {
  const next = new Map(saved);
  const key = courseKey(course, synthetic);
  if (next.has(key)) next.delete(key);
  else next.set(key, {course, synthetic, datasetVersion});
  return next;
}
