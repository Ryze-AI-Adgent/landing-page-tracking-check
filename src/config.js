import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';

const defaultTags = ['utm_source', 'utm_medium', 'utm_campaign'];
const identifier = /^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$/;

function requireCondition(condition, message) {
  if (!condition) throw new Error(message);
}

function object(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function checkKeys(value, allowed, label) {
  requireCondition(object(value), `${label} must be an object.`);
  requireCondition(Object.keys(value).every(key => allowed.includes(key)), `${label} has an unknown setting.`);
}

function loopbackOrigin(value) {
  requireCondition(typeof value === 'string' && /^http:\/\/127\.0\.0\.1:[1-9][0-9]{0,4}\/?$/.test(value),
    'baseUrl must be http://127.0.0.1:<port> with an explicit port.');
  const parsed = URL.parse(value);
  requireCondition(parsed, 'baseUrl has an invalid port.');
  return parsed.origin;
}

function relativeUrl(value, origin, label) {
  requireCondition(typeof value === 'string' && value.startsWith('/') && !value.startsWith('//'),
    `${label} must be a root-relative URL.`);
  const url = URL.parse(value, origin);
  requireCondition(url && url.origin === origin, `${label} must stay on the preview origin.`);
  return url;
}

function parseEvent(value, label) {
  const eventLabel = `${label}.event`;
  checkKeys(value, ['name', 'trigger', 'selector', 'fields'], eventLabel);
  requireCondition(typeof value.name === 'string' && value.name.trim() === value.name && value.name.length > 0,
    `${eventLabel}.name must be a non-empty event name.`);
  const { name, trigger = 'load', selector, fields = {} } = value;
  requireCondition(trigger === 'load' || trigger === 'click', `${eventLabel}.trigger must be "load" or "click".`);
  requireCondition(trigger === 'click' ? typeof selector === 'string' && selector.trim() : selector === undefined,
    `${eventLabel}.selector is required for a click and must be omitted for a load.`);
  requireCondition(object(fields) && !Object.hasOwn(fields, 'event'), `${eventLabel}.fields must be an object without an "event" key.`);
  return { name, trigger, selector, fields };
}

export async function readConfig(file, { baseUrl, caseId } = {}) {
  let contents;
  try {
    contents = await readFile(resolve(file), 'utf8');
  } catch (error) {
    throw new Error(`Could not read the configuration (${error.code ?? 'file error'}).`);
  }
  let config;
  try {
    config = JSON.parse(contents.replace(/^\uFEFF/, ''));
  } catch {
    throw new Error('The configuration is not valid JSON.');
  }
  checkKeys(config, ['baseUrl', 'requiredTags', 'timeoutMs', 'dataLayerName', 'cases'], 'Configuration');
  const origin = loopbackOrigin(baseUrl ?? config.baseUrl);
  const { requiredTags = defaultTags, timeoutMs = 5000, dataLayerName = 'dataLayer' } = config;
  requireCondition(Array.isArray(requiredTags) && requiredTags.length > 0 &&
    requiredTags.every(tag => typeof tag === 'string' && identifier.test(tag)) &&
    new Set(requiredTags).size === requiredTags.length,
  'requiredTags must contain unique tag names such as utm_source or gclid.');
  requireCondition(Number.isInteger(timeoutMs) && timeoutMs >= 100 && timeoutMs <= 30000,
    'timeoutMs must be an integer from 100 to 30000.');
  requireCondition(typeof dataLayerName === 'string' && /^[a-zA-Z_$][\w$]*$/.test(dataLayerName),
    'dataLayerName must be a JavaScript identifier.');
  requireCondition(Array.isArray(config.cases) && config.cases.length > 0, 'cases must be a non-empty array.');
  const ids = new Set();
  const cases = config.cases.map((entry, index) => {
    const label = `cases[${index}]`;
    checkKeys(entry, ['id', 'url', 'expectedPath', 'event'], label);
    requireCondition(typeof entry.id === 'string' && identifier.test(entry.id), `${label}.id must be a short identifier.`);
    requireCondition(!ids.has(entry.id), `${label}.id must be unique.`);
    ids.add(entry.id);
    const url = relativeUrl(entry.url, origin, `${label}.url`);
    if (entry.expectedPath !== undefined) {
      const expected = relativeUrl(entry.expectedPath, origin, `${label}.expectedPath`);
      requireCondition(expected.pathname === entry.expectedPath, `${label}.expectedPath must be a URL pathname without a query or fragment.`);
    }
    return { id: entry.id, url, expectedPath: entry.expectedPath, event: parseEvent(entry.event, label) };
  });
  requireCondition(caseId === undefined || ids.has(caseId), 'The selected case does not exist.');
  return { origin, requiredTags, timeoutMs, dataLayerName, cases: cases.filter(entry => caseId === undefined || entry.id === caseId) };
}
