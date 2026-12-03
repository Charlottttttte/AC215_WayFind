// Catalog evidence describes a record. It never approves a student's degree plan.
export function safeSourceUrl(value) {
  try {
    const url = new URL(value);
    return ['https:', 'http:'].includes(url.protocol) && !url.username && !url.password ? url.href : null;
  } catch { return null; }
}

const text = value => typeof value === 'string' ? value : '';
const records = value => Array.isArray(value) ? value.filter(x => x && typeof x === 'object' && !Array.isArray(x)) : [];

function validDate(value) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(`${value}T00:00:00Z`);
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value;
}

export function normalizeMetadata(row) {
  const input = row.approval || {};
  const status = ['approved', 'not_approved', 'unknown'].includes(input.status) ? input.status : 'unknown';
  const evidenced = text(input.source).trim() && validDate(text(input.date));
  const approval = {status: status === 'unknown' || evidenced ? status : 'unknown',
    source: text(input.source), date: text(input.date), notes: text(input.notes),
    record_type: input.record_type === 'fixture' ? 'fixture' : evidenced ? 'verified' : 'unknown'};
  const aliases = Array.isArray(row.verified_aliases) ? row.verified_aliases.filter(x => typeof x === 'string') : [];
  const provenance = records(row.alias_provenance).filter(x => aliases.includes(x.alias)
    && x.canonical_course_id === row.canonical_course_id && safeSourceUrl(x.source_url))
    .map(x => ({alias:text(x.alias), alias_type:text(x.alias_type), source_url:safeSourceUrl(x.source_url), retrieved_at:text(x.retrieved_at)}));
  return {approval, verified_aliases:[...new Set(provenance.map(x => x.alias))], alias_provenance:provenance,
    also_listed_as: (Array.isArray(row.also_listed_as) ? row.also_listed_as : []).filter(x => typeof x === 'string'),
    syllabi:records(row.syllabi).map(x => ({offering_id:text(x.offering_id), term:text(x.term),
      status:['available','local_draft','unknown'].includes(x.status) ? x.status : 'unknown',
      reference:text(x.reference), source:text(x.source), notes:text(x.notes)})),
    historical_syllabi:records(row.historical_syllabi).map(x => ({reference:text(x.reference), term:text(x.term)}))};
}

export function approvalNotice(course, synthetic = false) {
  if (synthetic || course.approval?.record_type === 'fixture') return {
    label:'Test fixture · approval simulated', status:'unknown',
    detail:'Synthetic example only. This is not evidence of real course approval.'};
  const approval = course.approval || {};
  if (approval.status === 'approved' && approval.record_type === 'verified') return {
    label:'Listed as approved', status:'approved',
    detail:'This course has a recorded approval decision. Confirm its applicability to your degree with your program advisor.'};
  if (approval.status === 'not_approved' && approval.record_type === 'verified') return {
    label:'Listed as not approved', status:'not-approved',
    detail:'The recorded decision does not approve this course. Ask your program advisor before counting it toward your degree.'};
  return {label:'Approval unknown', status:'unknown',
    detail:'No verified approval decision is available. Ask your program advisor before counting this course toward your degree.'};
}
