import test from 'node:test';
import assert from 'node:assert/strict';
import {normalizeResponse, buildRequest, searchCourses} from '../src/api.mjs';
import {approvalNotice} from '../src/metadata.mjs';
import {toggleCourse} from '../src/shortlist.mjs';

const course = {course_id:'harvard:FIXTURE 101', canonical_course_id:'harvard:FIXTURE 101', title:'Synthetic metadata fixture'};
const decision = {status:'approved', source:'https://example.edu/fixtures/approval', date:'2026-01-01'};
const normalized = row => normalizeResponse({results:[{...course,...row}]}).results[0];

test('approval remains unknown for legacy, malformed and unsupported decisions', () => {
  for (const approval of [undefined, {status:'approved'}, {...decision,date:'2026-02-30'}, {...decision,status:'maybe'}]) {
    const result = normalized({approval});
    assert.equal(result.approval.status, 'unknown');
    assert.equal(approvalNotice(result).label, 'Approval unknown');
    assert.match(approvalNotice(result).detail, /program advisor/);
  }
});
test('verified decisions retain provenance and always require advisor confirmation', () => {
  for (const [status,label] of [['approved','Listed as approved'],['not_approved','Listed as not approved']]) {
    const result = normalized({approval:{...decision,status,notes:'Fixture decision for testing'}});
    assert.equal(approvalNotice(result).label,label);
    assert.match(approvalNotice(result).detail,/program advisor/);
    assert.equal(result.approval.source,decision.source);
    assert.equal(result.approval.date,decision.date);
  }
});
test('fixture decisions and preview records cannot look like real approvals', () => {
  const result=normalized({approval:{...decision,record_type:'fixture'}});
  assert.equal(approvalNotice(result).status,'unknown');
  assert.equal(approvalNotice(result).label,'Test fixture · approval simulated');
  assert.equal(approvalNotice(normalized({approval:decision}),true).status,'unknown');
});
test('aliases require matching canonical identity and safe provenance', () => {
  const alias={alias:'FIXTURE 001', canonical_course_id:course.course_id, source_url:'https://example.edu/fixtures/alias'};
  const result=normalized({verified_aliases:['FIXTURE 001','GUESS 001'],alias_provenance:[alias,
    {...alias,alias:'GUESS 001',source_url:'javascript:alert(1)'}, {...alias,canonical_course_id:'mit:FIXTURE 101'}]});
  assert.deepEqual(result.verified_aliases,['FIXTURE 001']);
  assert.equal(result.alias_provenance.length,1);
});
test('offering and historical syllabus evidence survives normalization and saving', () => {
  const result=normalized({approval:decision,syllabi:[{term:'2026 Fall',status:'available',reference:'https://example.edu/fixtures/syllabus'},
    {term:'2027 Spring',status:'unknown'}], historical_syllabi:[{term:'2020 Fall',reference:'https://example.edu/fixtures/historical'}]});
  const saved=toggleCourse(new Map(),result,false,'synthetic-metadata-fixture-v1').values().next().value.course;
  assert.deepEqual(saved.approval,result.approval);
  assert.deepEqual(saved.syllabi,result.syllabi);
  assert.equal(saved.historical_syllabi[0].term,'2020 Fall');
  assert.deepEqual(normalized({syllabi:'invalid',historical_syllabi:[null,2]}).syllabi,[]);
});
test('combined profile length is validated before sending a request', () => {
  assert.throws(()=>buildRequest({interests:'a'.repeat(4001)}),/4,000/);
  assert.throws(()=>buildRequest({interests:'a'.repeat(2000),background:'b'.repeat(2100),include_profile:true}),/4,000/);
});
test('an invalid course result fails the response instead of becoming a partial success', () => {
  for (const row of [null,{}, {...course,title:''}]) assert.throws(()=>normalizeResponse({results:[row]}),/ID or title/);
  assert.throws(()=>normalizeResponse({results:{}}),/unexpected response/);
});
test('validation and unreadable-response errors keep a safe diagnostic request ID', async () => {
  const headers={get:()=> 'ms4-visible-error-1'};
  await assert.rejects(searchCourses({query:'test'},{fetchImpl:async()=>({ok:false,status:422,headers,json:async()=>({})})}),
    error=>error.requestId==='ms4-visible-error-1' && /invalid/.test(error.message));
  await assert.rejects(searchCourses({query:'test'},{fetchImpl:async()=>({ok:true,headers,json:async()=>{throw new SyntaxError('untrusted raw response');}})}),
    error=>error.requestId==='ms4-visible-error-1' && /unreadable/.test(error.message) && !error.message.includes('untrusted'));
});
test('timeout aborts the request and network failures produce a usable message', async () => {
  await assert.rejects(searchCourses({query:'test'},{timeoutMs:5,fetchImpl:(_,options)=>new Promise((resolve,reject)=>{
    options.signal.addEventListener('abort',()=>reject(new DOMException('Aborted','AbortError')));
  })}),/too long/);
  await assert.rejects(searchCourses({query:'test'},{fetchImpl:async()=>{throw new TypeError('internal network details');}}),/Could not reach/);
});
