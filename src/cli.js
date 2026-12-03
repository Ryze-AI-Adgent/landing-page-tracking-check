import { appendFile, mkdir, writeFile } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';
import { readConfig } from './config.js';
import { runChecks } from './check.js';
import { asMarkdown, asText, githubAnnotations, makeReport } from './report.js';

const help = `Usage: npm run check -- [options]

  --config <path>     JSON configuration (default: tracking.config.json)
  --base-url <url>    Override the local preview origin
  --case <id>         Run one configured case
  --json <path>       Write a JSON report
  --markdown <path>   Write a Markdown report
  --help              Show this help

Exit: 0 passed, 1 tracking check failed, 2 setup or usage error.`;

const options = {
  config: { type: 'string', default: 'tracking.config.json' },
  'base-url': { type: 'string' },
  case: { type: 'string' },
  json: { type: 'string' },
  markdown: { type: 'string' },
  help: { type: 'boolean', short: 'h' },
};

async function save(path, contents) {
  await mkdir(dirname(resolve(path)), { recursive: true });
  await writeFile(path, contents);
}

export async function runCli(args, env = process.env) {
  let values;
  try {
    ({ values } = parseArgs({ args, options }));
    for (const [name, value] of Object.entries(values)) {
      if (typeof value === 'string' && !value.trim()) throw new Error(`--${name} needs a non-empty value.`);
    }
    if (values.json && values.markdown && resolve(values.json) === resolve(values.markdown)) {
      throw new Error('--json and --markdown need different paths.');
    }
  } catch (error) {
    console.error(`Landing page tracking check: ${error.message}\n\n${help}`);
    return 2;
  }
  if (values.help) {
    console.log(help);
    return 0;
  }

  let report;
  try {
    const config = await readConfig(values.config, { baseUrl: values['base-url'], caseId: values.case });
    report = makeReport(await runChecks(config));
  } catch (error) {
    report = makeReport([], error.message);
  }

  console.log(asText(report));
  if (env.GITHUB_ACTIONS === 'true') {
    for (const annotation of githubAnnotations(report)) console.log(annotation);
  }
  try {
    const markdown = asMarkdown(report);
    if (values.json) await save(values.json, JSON.stringify(report, null, 2) + '\n');
    if (values.markdown) await save(values.markdown, markdown);
    if (env.GITHUB_STEP_SUMMARY) await appendFile(env.GITHUB_STEP_SUMMARY, markdown + '\n');
    if (env.GITHUB_OUTPUT) {
      await appendFile(env.GITHUB_OUTPUT, `result=${report.result}\nfailed-cases=${report.failedCases}\n`);
    }
  } catch (error) {
    console.error(`Could not write the tracking report (${error.code ?? 'file error'}).`);
    return 2;
  }
  return { pass: 0, fail: 1, error: 2 }[report.result];
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  process.exitCode = await runCli(process.argv.slice(2));
}
