import { mkdtemp, mkdir, rm, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readConfig } from '../src/config.js';

const origin = 'http://127.0.0.1:4173';
const valid = { baseUrl: origin, cases: [{ id: 'offer', url: '/offer', event: { name: 'view_item' } }] };

async function configFile(t) {
  await mkdir('.tmp', { recursive: true });
  const directory = await mkdtemp(join('.tmp', 'config-'));
  t.after(() => rm(directory, { recursive: true }));
  const file = join(directory, 'tracking.config.json');
  return async (value, options) => {
    await writeFile(file, typeof value === 'string' ? value : JSON.stringify(value));
    return readConfig(file, options);
  };
}

test('applies defaults, selects a case, and overrides the port', async t => {
  const read = await configFile(t);
  const config = await read({ ...valid, cases: [...valid.cases, { ...valid.cases[0], id: 'other' }] },
    { baseUrl: 'http://127.0.0.1:5061', caseId: 'other' });
  assert.equal(config.origin, 'http://127.0.0.1:5061');
  assert.equal(config.dataLayerName, 'dataLayer');
  assert.equal(config.timeoutMs, 5000);
  assert.deepEqual(config.requiredTags, ['utm_source', 'utm_medium', 'utm_campaign']);
  assert.equal(config.cases.length, 1);
  assert.equal(config.cases[0].id, 'other');
  assert.equal(config.cases[0].url.href, 'http://127.0.0.1:5061/offer');
  assert.equal(config.cases[0].event.trigger, 'load');
});

test('rejects invalid addresses and URL paths', async t => {
  const read = await configFile(t);
  for (const baseUrl of ['https://127.0.0.1:4173', 'http://localhost:4173', 'http://127.0.0.1:66000',
    'http://127.0.0.1', 'http://www.example.test:4173', `${origin}/test`]) {
    await assert.rejects(read({ ...valid, baseUrl }), /baseUrl/);
  }
  for (const url of ['//example.test/offer', '/\\example.test/offer', 'https://example.test/offer']) {
    await assert.rejects(read({ ...valid, cases: [{ ...valid.cases[0], url }] }), /must (be a root-relative|stay on)/);
  }
  await assert.rejects(read({ ...valid, cases: [{ ...valid.cases[0], expectedPath: '/offer?x=y' }] }), /expectedPath/);
});

test('rejects malformed, ambiguous, or misspelled settings', async t => {
  const read = await configFile(t);
  await assert.rejects(read('{'), /not valid JSON/);
  await assert.rejects(read({ ...valid, requiredTags: ['utm_source', 'utm_source'] }), /unique tag names/);
  await assert.rejects(read({ ...valid, timeoutMs: 99 }), /timeoutMs/);
  await assert.rejects(read({ ...valid, cases: [...valid.cases, ...valid.cases] }), /must be unique/);
  await assert.rejects(read({ ...valid, cases: [{ ...valid.cases[0], event: { name: 'lead', trigger: 'click' } }] }), /selector/);
  await assert.rejects(read({ ...valid, cases: [{ ...valid.cases[0], event: { name: 'lead', feilds: {} } }] }), /unknown setting/);
  await assert.rejects(read(valid, { caseId: 'missing' }), /selected case/);
});
