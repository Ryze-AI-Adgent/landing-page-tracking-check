import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdir, mkdtemp, readFile, rm } from 'node:fs/promises';
import { join } from 'node:path';
import { test } from 'node:test';
import { asMarkdown, githubAnnotations, makeReport } from '../src/report.js';

async function command(script, args, env = process.env) {
  const child = spawn(process.execPath, [script, ...args], { env, stdio: ['ignore', 'pipe', 'pipe'] });
  let stdout = '';
  let stderr = '';
  child.stdout.setEncoding('utf8').on('data', data => { stdout += data; });
  child.stderr.setEncoding('utf8').on('data', data => { stderr += data; });
  return new Promise((resolve, reject) => {
    child.once('error', reject);
    child.once('close', code => resolve({ code, stdout, stderr }));
  });
}

test('CLI demo writes a real failure report, GitHub summary, and outputs before returning 1', async t => {
  await mkdir('.tmp', { recursive: true });
  const root = await mkdtemp(join('.tmp', 'cli-'));
  t.after(() => rm(root, { recursive: true }));
  const json = join(root, 'reports', 'tracking.json');
  const markdown = join(root, 'reports', 'tracking.md');
  const env = { ...process.env, GITHUB_ACTIONS: 'true', GITHUB_OUTPUT: join(root, 'outputs'),
    GITHUB_STEP_SUMMARY: join(root, 'summary') };
  const result = await command('examples/demo.js', ['--case', 'broken', '--json', json, '--markdown', markdown], env);
  assert.equal(result.code, 1, result.stderr);
  assert.match(result.stdout, /::error title=Tracking check - broken::/);
  const report = JSON.parse(await readFile(json, 'utf8'));
  assert.equal(report.result, 'fail');
  assert.equal(report.failedCases, 1);
  assert.equal(report.schemaVersion, 1);
  assert.equal(await readFile(env.GITHUB_OUTPUT, 'utf8'), 'result=fail\nfailed-cases=1\n');
  const md = await readFile(markdown, 'utf8');
  assert.match(md, /landing\/broken \(200\)/);
  assert.equal(await readFile(env.GITHUB_STEP_SUMMARY, 'utf8'), md + '\n');
  for (const data of [result.stdout, md, JSON.stringify(report)]) assert.doesNotMatch(data, /fictional_spring|utm_medium=cpc/);
});

test('CLI returns 0 for a pass and 2 for setup or usage errors', async () => {
  const env = { ...process.env, GITHUB_ACTIONS: '', GITHUB_OUTPUT: '', GITHUB_STEP_SUMMARY: '' };
  const pass = await command('examples/demo.js', [], env);
  assert.equal(pass.code, 0, pass.stderr);
  assert.match(pass.stdout, /PASS working/);
  const missing = await command('src/cli.js', ['--config', 'absent.config.json'], env);
  assert.equal(missing.code, 2);
  assert.match(missing.stdout, /Could not read the configuration \(ENOENT\)/);
  const bad = await command('src/cli.js', ['--bogus'], env);
  assert.equal(bad.code, 2);
  assert.match(bad.stderr, /Usage:/);
});

test('reports escape Markdown table content and GitHub workflow control text', () => {
  const message = 'Bad | <img src=x>\n::warning:: %0A';
  const report = makeReport([{ id: 'check', hops: [], findings: [{ check: 'tags', result: 'fail', code: 'TEST', message }] }]);
  assert.match(asMarkdown(report), /Bad \\\| &lt;img src=x&gt; ::warning::/);
  assert.equal(githubAnnotations(report)[0], '::error title=Tracking check - check::Bad | <img src=x>%0A::warning:: %250A');
});
