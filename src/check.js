import { randomUUID } from 'node:crypto';
import { chromium, errors } from 'playwright';
import { startLocalProxy } from './local-proxy.js';

function finding(check, result, code, message) {
  return { check, result, code, message };
}

function tagState(url, name) {
  const values = url.searchParams.getAll(name);
  if (values.length === 0) return { error: 'MISSING' };
  if (values.length > 1) return { error: 'DUPLICATE' };
  if (values[0].trim() === '') return { error: 'BLANK' };
  return { value: values[0] };
}

function checkTags(start, destinations, requiredTags) {
  const findings = [];
  for (const tag of requiredTags) {
    const expected = tagState(start, tag);
    if (expected.error) {
      findings.push(finding('tags', 'fail', `INPUT_TAG_${expected.error}`,
        `${tag} is ${expected.error.toLowerCase()} in the starting URL.`));
      continue;
    }
    for (const { url, label } of destinations) {
      const observed = tagState(url, tag);
      if (observed.error || observed.value !== expected.value) {
        const reason = observed.error ?? 'CHANGED';
        findings.push(finding('tags', 'fail', `TAG_${reason}`, `${tag} is ${reason.toLowerCase()} at ${label}.`));
      }
    }
  }
  if (findings.length) return findings;
  const message = destinations.length
    ? 'Required campaign tags kept their starting values at every checked URL.'
    : 'The starting URL contains all required campaign tags.';
  return [finding('tags', 'pass', 'TAGS_OK', message)];
}

function observeClick({ key, layerName }) {
  const baseline = { document, armed: false, recorded: false, layer: null, from: 0 };
  Object.defineProperty(window, key, { value: baseline });
  window.addEventListener('click', event => {
    if (!baseline.armed || baseline.recorded || !event.isTrusted) return;
    baseline.recorded = true;
    const layer = window[layerName];
    baseline.layer = Array.isArray(layer) ? layer : null;
    baseline.from = baseline.layer?.length ?? 0;
  }, { capture: true, passive: true });
}

function inspectEvent({ baseline, layerName, name, fields, final }) {
  if (baseline && !baseline.recorded) return final ? { state: 'missing-click' } : false;
  const layer = window[layerName];
  if (baseline && (document !== baseline.document || (baseline.layer && baseline.layer !== layer) ||
      (Array.isArray(layer) && layer.length < baseline.from))) {
    return { state: 'reset' };
  }
  if (!Array.isArray(layer)) return final ? { state: 'missing-layer' } : false;

  function matches(actual, expected) {
    if (expected === null || typeof expected !== 'object') return actual === expected;
    if (actual === null || typeof actual !== 'object') return false;
    if (Array.isArray(expected)) {
      return Array.isArray(actual) && actual.length === expected.length &&
        expected.every((value, index) => matches(actual[index], value));
    }
    return !Array.isArray(actual) && Object.keys(expected).every(key =>
      Object.hasOwn(actual, key) && matches(actual[key], expected[key]));
  }

  let closestFields;
  for (const entry of layer.slice(baseline?.from ?? 0)) {
    if (!entry || !Object.hasOwn(entry, 'event') || entry.event !== name) continue;
    const wrongFields = Object.keys(fields).filter(key => !Object.hasOwn(entry, key) || !matches(entry[key], fields[key]));
    if (!wrongFields.length) return { state: 'matched' };
    if (!closestFields || wrongFields.length < closestFields.length) closestFields = wrongFields;
  }
  if (!final) return false;
  return closestFields ? { state: 'fields', wrongFields: closestFields } : { state: 'missing-event' };
}

function describeEvent(outcome, event, layerName) {
  const source = event.trigger === 'click' ? 'after the click' : 'on page load';
  switch (outcome.state) {
    case 'matched':
      return finding('dataLayer', 'pass', 'EVENT_OK', `Found "${event.name}" with the expected fields ${source}.`);
    case 'missing-click':
      return finding('dataLayer', 'fail', 'CLICK_NOT_OBSERVED', 'The click did not reach the page document.');
    case 'missing-layer':
      return finding('dataLayer', 'fail', 'LAYER_MISSING', `window.${layerName} was never observed as an array ${source}.`);
    case 'reset':
      return finding('dataLayer', 'fail', 'LAYER_RESET', `window.${layerName} was replaced or cleared after the click.`);
    case 'fields':
      return finding('dataLayer', 'fail', 'EVENT_FIELDS_MISMATCH',
        `"${event.name}" fired ${source} with missing or different fields: ${outcome.wrongFields.join(', ')}.`);
    default:
      return finding('dataLayer', 'fail', 'EVENT_MISSING', `No new "${event.name}" event found ${source}.`);
  }
}

async function checkEvent(page, event, config, clickKey) {
  const { dataLayerName: layerName, timeoutMs } = config;
  let baseline = null;
  let navigated = false;
  const trackNavigation = frame => { if (frame === page.mainFrame()) navigated = true; };
  page.on('framenavigated', trackNavigation);
  try {
    if (event.trigger === 'click') {
      baseline = await page.evaluateHandle(key => {
        window[key].armed = true;
        return window[key];
      }, clickKey);
      const locator = page.locator(event.selector);
      try {
        await locator.click({ timeout: timeoutMs });
      } catch {
        return finding('dataLayer', 'fail', 'CLICK_FAILED',
          'The test selector could not be clicked. Check that it resolves to one visible, enabled element.');
      }
    }
    const args = { baseline, layerName, name: event.name, fields: event.fields };
    let outcome;
    try {
      const result = await page.waitForFunction(inspectEvent, { ...args, final: false }, { timeout: timeoutMs, polling: 50 });
      try {
        outcome = await result.jsonValue();
      } finally {
        await result.dispose();
      }
    } catch (error) {
      if (!(error instanceof errors.TimeoutError)) throw error;
      outcome = await page.evaluate(inspectEvent, { ...args, final: true });
    }
    return describeEvent(outcome, event, layerName);
  } catch {
    return navigated
      ? finding('dataLayer', 'fail', 'EVENT_DOCUMENT_CHANGED', 'The document navigated while checking the event. Use a same-page test click.')
      : finding('dataLayer', 'fail', 'EVENT_READ_FAILED', 'The browser could not inspect the data layer.');
  } finally {
    page.off('framenavigated', trackNavigation);
    await baseline?.dispose();
  }
}

async function navigationHops(response) {
  const hops = [];
  for (let request = response.request(); request; request = request.redirectedFrom()) {
    const hop = await request.response();
    hops.push({ url: new URL(request.url()), status: hop?.status() ?? null });
  }
  return hops.reverse();
}

function browserDestination(page, label) {
  return { url: new URL(page.url()), label };
}

async function checkCase(page, testCase, config) {
  const { id, url, expectedPath, event } = testCase;
  const clickKey = event.trigger === 'click' ? randomUUID() : null;
  if (clickKey) await page.addInitScript(observeClick, { key: clickKey, layerName: config.dataLayerName });
  let response;
  try {
    response = await page.goto(url.href, { waitUntil: 'domcontentloaded', timeout: config.timeoutMs });
  } catch (error) {
    const loop = error.message.includes('ERR_TOO_MANY_REDIRECTS');
    const message = error instanceof errors.TimeoutError
      ? 'The preview did not finish loading before the timeout.'
      : loop ? 'The browser exceeded its HTTP redirect limit.' : 'The preview could not be loaded. Check the local server and its redirects.';
    return { id, path: url.pathname, hops: [], findings: [
      finding('navigation', 'fail', loop ? 'REDIRECT_LIMIT' : 'NAVIGATION_FAILED', message), ...checkTags(url, [], config.requiredTags),
    ] };
  }
  const hops = response ? await navigationHops(response) : [];
  const findings = [];
  const destinations = hops.slice(1).map((hop, index) => ({ url: hop.url, label: `HTTP hop ${index + 2} (${hop.url.pathname})` }));
  const initialPage = browserDestination(page, 'the loaded page');
  if (hops.some(hop => hop.url.origin !== config.origin) || initialPage.url.origin !== config.origin) {
    findings.push(finding('navigation', 'fail', 'ORIGIN_BLOCKED', 'The page left the allowed local preview origin.'));
  } else if (!response?.ok() || !/^(?:text\/html|application\/xhtml\+xml)\b/i.test(response.headers()['content-type'] ?? '')) {
    findings.push(finding('navigation', 'fail', 'PAGE_NOT_HTML',
      `Expected a successful HTML response. Got HTTP ${response?.status() ?? 'unknown'}.`));
  } else {
    findings.push(finding('navigation', 'pass', 'PAGE_OK', `Loaded HTML at ${initialPage.url.pathname}.`));
    findings.push(await checkEvent(page, event, config, clickKey));
  }
  const finalPage = browserDestination(page, 'the browser URL after the event check');
  if (initialPage.url.href !== hops.at(-1)?.url.href) destinations.push(initialPage);
  if (finalPage.url.href !== initialPage.url.href) destinations.push(finalPage);
  if (finalPage.url.origin !== config.origin && !findings.some(item => item.code === 'ORIGIN_BLOCKED')) {
    findings.push(finding('navigation', 'fail', 'ORIGIN_BLOCKED', 'The event check left the allowed local preview origin.'));
  }
  if (expectedPath && finalPage.url.pathname !== expectedPath) {
    findings.push(finding('navigation', 'fail', 'PATH_MISMATCH', `Expected the final path ${expectedPath}. Got ${finalPage.url.pathname}.`));
  }
  findings.push(...checkTags(url, destinations, config.requiredTags));
  return { id, path: url.pathname, hops: hops.map(hop => ({ path: hop.url.pathname, status: hop.status })), findings };
}

export async function runChecks(config) {
  const proxy = await startLocalProxy(config.origin, config.timeoutMs);
  let browser;
  try {
    try {
      browser = await chromium.launch({
        proxy: { server: proxy.server, bypass: '<-loopback>' },
        args: ['--force-webrtc-ip-handling-policy=disable_non_proxied_udp'],
      });
    } catch {
      throw new Error('Chromium could not start. Run npx playwright install --only-shell chromium and check the browser dependencies.');
    }
    const cases = [];
    for (const testCase of config.cases) {
      const context = await browser.newContext({ serviceWorkers: 'block', acceptDownloads: false });
      try {
        cases.push(await checkCase(await context.newPage(), testCase, config));
      } finally {
        await context.close();
      }
    }
    return cases;
  } finally {
    try {
      await browser?.close();
    } finally {
      await proxy.close();
    }
  }
}
