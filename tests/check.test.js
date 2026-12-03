import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { test } from 'node:test';
import { fixtureConfig, startPreview } from '../examples/preview.js';
import { runChecks } from '../src/check.js';
import { readConfig } from '../src/config.js';

const codes = entry => entry.findings.filter(item => item.result === 'fail').map(item => item.code);
const campaign = '?utm_source=spring%2Bsearch&utm_medium=cpc';
const click = { name: 'generate_lead', trigger: 'click', selector: '#lead', fields: {} };
const load = { name: 'view_item', trigger: 'load', fields: { item: { id: 'demo' }, channels: ['search'] } };
const html = (script, body = '') => `<!doctype html>${body}<script>${script}</script>`;
const productView = 'window.dataLayer = [{ event: "view_item", item: { id: "demo", color: "blue" }, channels: ["search"] }];';

async function startServer(t, handler) {
  const server = createServer(handler);
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  t.after(() => new Promise(resolve => {
    server.close(resolve);
    server.closeAllConnections();
  }));
  return `http://127.0.0.1:${server.address().port}`;
}

function scenarios(origin, descriptors) {
  return runChecks({
    origin, requiredTags: ['utm_source', 'utm_medium'], timeoutMs: 1200, dataLayerName: 'dataLayer',
    cases: descriptors.map(([id, path, event = load, expectedPath]) => ({ id, url: new URL(path, origin), event, expectedPath })),
  });
}

test('fictional preview passes a delayed click and catches a broken redirect and event payload', async t => {
  const preview = await startPreview();
  t.after(() => preview.close());
  const config = await readConfig(fixtureConfig, { baseUrl: preview.origin });
  const [working, broken] = await runChecks(config);
  assert.deepEqual(codes(working), []);
  assert.deepEqual(working.hops, [{ path: '/go/working', status: 302 }, { path: '/landing/working', status: 200 }]);
  assert.deepEqual(codes(broken), ['EVENT_FIELDS_MISMATCH', 'TAG_MISSING']);
  assert.match(broken.findings.find(item => item.code === 'TAG_MISSING').message, /utm_campaign.*HTTP hop 2/);
});

test('checks every HTTP hop, even when a missing value is restored later', async t => {
  const origin = await startServer(t, (req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    const redirects = {
      '/skip': '/restore?utm_medium=cpc',
      '/restore': `/offer${campaign}`,
      '/rewrite': '/offer?utm_medium=cpc&utm_source=other',
      '/duplicate': `/offer${campaign}&utm_medium=extra`,
      '/blank': `/offer${campaign.replace('cpc', '%20')}`,
      '/reorder': '/offer?utm_medium=cpc&utm_source=spring%2bsearch',
    };
    if (Object.hasOwn(redirects, url.pathname)) res.writeHead(302, { location: redirects[url.pathname] }).end();
    else res.writeHead(200, { 'content-type': 'text/html' }).end(html(productView));
  });
  const report = await scenarios(origin, [
    ['restored', `/skip${campaign}`, load, '/offer'],
    ['changed', `/rewrite${campaign}`],
    ['duplicate', `/duplicate${campaign}`],
    ['blank', `/blank${campaign}`],
    ['reordered', `/reorder${campaign}`],
    ['invalid-start', '/offer?utm_source=&utm_source=other&utm_medium=%20'],
    ['missing-start', '/offer?utm_source=search'],
    ['wrong-destination', `/offer${campaign}`, load, '/something-else'],
  ]);
  assert.deepEqual(report.map(codes), [
    ['TAG_MISSING'], ['TAG_CHANGED'], ['TAG_DUPLICATE'], ['TAG_BLANK'], [],
    ['INPUT_TAG_DUPLICATE', 'INPUT_TAG_BLANK'], ['INPUT_TAG_MISSING'], ['PATH_MISMATCH'],
  ]);
  assert.deepEqual(report[0].hops.map(item => item.status), [302, 302, 200]);
  assert.match(report[0].findings.find(item => item.code === 'TAG_MISSING').message, /\/restore/);
});

test('distinguishes a missing layer, stale event, selector failure, layer reset, and URL change', async t => {
  const origin = await startServer(t, (req, res) => {
    const path = new URL(req.url, 'http://127.0.0.1').pathname;
    const scripts = {
      '/no-layer': '',
      '/stale': 'window.dataLayer = [{ event: "generate_lead" }];',
      '/no-selector': 'window.dataLayer = [];',
      '/reset': 'window.dataLayer = []; document.querySelector("button").onclick = () => { window.dataLayer = [{ event: "generate_lead" }]; };',
      '/new-layer': 'document.querySelector("button").onclick = () => { window.dataLayer = [{ event: "generate_lead" }]; };',
      '/late-ready': 'window.dataLayer = []; setTimeout(() => { window.dataLayer.push({ event: "generate_lead" }); document.querySelector("button").disabled = false; }, 250);',
      '/early-handler': 'window.dataLayer = []; window.addEventListener("click", () => { window.dataLayer.push({ event: "generate_lead" }); }, true);',
      '/spa': 'window.dataLayer = []; document.querySelector("button").onclick = () => { history.replaceState(null, "", "/spa"); window.dataLayer.push({ event: "generate_lead" }); };',
      '/navigate': 'window.dataLayer = []; document.querySelector("button").onclick = () => { location.href = "/new-layer" + location.search; };',
    };
    const button = path === '/no-selector' ? '' : `<button id="lead" ${path === '/late-ready' ? 'disabled' : ''}>Synthetic signup</button>`;
    res.writeHead(200, { 'content-type': 'text/html' }).end(html(scripts[path] ?? '', button));
  });
  const report = await scenarios(origin, [
    ['no-layer', `/no-layer${campaign}`],
    ['stale', `/stale${campaign}`, click],
    ['selector', `/no-selector${campaign}`, click],
    ['reset', `/reset${campaign}`, click],
    ['new-layer', `/new-layer${campaign}`, click],
    ['pre-click-event', `/late-ready${campaign}`, click],
    ['capturing-event', `/early-handler${campaign}`, click],
    ['spa', `/spa${campaign}`, click],
    ['full-navigation', `/navigate${campaign}`, click],
  ]);
  assert.deepEqual(report.map(codes), [
    ['LAYER_MISSING'], ['EVENT_MISSING'], ['CLICK_FAILED'], ['LAYER_RESET'], [], ['EVENT_MISSING'], [],
    ['TAG_MISSING', 'TAG_MISSING'], ['EVENT_DOCUMENT_CHANGED'],
  ]);
});

test('blocks requests and redirects off the preview origin and blocks writes and WebSockets', async t => {
  const otherHits = [];
  const ownHits = [];
  const other = await startServer(t, (req, res) => {
    otherHits.push(req.url);
    res.end('unexpected');
  });
  const origin = await startServer(t, (req, res) => {
    ownHits.push(`${req.method} ${req.url}`);
    const url = new URL(req.url, 'http://127.0.0.1');
    const redirects = { '/leave': `${other}/unexpected${url.search}`, '/resource-redirect': `${other}/unexpected` };
    if (Object.hasOwn(redirects, url.pathname)) {
      res.writeHead(302, { location: redirects[url.pathname] }).end();
      return;
    }
    if (url.pathname === '/read-test') {
      res.end('allowed');
      return;
    }
    const script = `
      const ws = new Promise((resolve, reject) => {
        const socket = new WebSocket(location.origin.replace('http:', 'ws:') + '/socket');
        socket.onopen = reject;
        socket.onerror = resolve;
      });
      Promise.all([fetch('/read-test'), fetch('/write-test', { method: 'POST' }),
        fetch('${other}/unexpected', { mode: 'no-cors' }), fetch('/resource-redirect', { mode: 'no-cors' }), ws])
        .then(([read, write]) => {
          if (read.status === 200 && write.status === 403) { ${productView} }
        });
    `;
    res.writeHead(200, { 'content-type': 'text/html' }).end(html(script));
  });
  const report = await scenarios(origin, [['resources', `/preview${campaign}`], ['redirect', `/leave${campaign}`]]);
  assert.deepEqual(codes(report[0]), []);
  assert.ok(codes(report[1]).includes('ORIGIN_BLOCKED'), JSON.stringify(report[1]));
  assert.ok(ownHits.includes('GET /read-test'));
  assert.ok(ownHits.includes('GET /resource-redirect'));
  assert.ok(ownHits.every(hit => !hit.includes('/write-test') && !hit.includes('/socket')));
  assert.deepEqual(otherHits, []);
});

test('reports unusable preview responses', async t => {
  const origin = await startServer(t, (req, res) => {
    if (req.url.startsWith('/missing')) res.writeHead(404, { 'content-type': 'text/html' }).end('Missing');
    else if (req.url.startsWith('/loop')) res.writeHead(302, { location: req.url }).end();
    else res.writeHead(200, { 'content-type': 'text/plain' }).end('Not an HTML page');
  });
  const report = await scenarios(origin, [
    ['not-found', `/missing${campaign}`], ['wrong-content-type', `/text${campaign}`], ['loop', `/loop${campaign}`],
  ]);
  assert.deepEqual(report.map(codes), [['PAGE_NOT_HTML'], ['PAGE_NOT_HTML'], ['REDIRECT_LIMIT']]);
});
