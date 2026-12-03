import { createServer, request } from 'node:http';

const hopHeaders = ['connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization', 'proxy-connection',
  'te', 'trailer', 'transfer-encoding', 'upgrade'];

function forwardHeaders(headers) {
  const forwarded = { ...headers };
  const named = (headers.connection ?? '').split(',').map(name => name.trim().toLowerCase());
  for (const name of [...hopHeaders, ...named]) delete forwarded[name];
  return forwarded;
}

export async function startLocalProxy(origin, timeoutMs) {
  const server = createServer((incoming, outgoing) => {
    const target = URL.parse(incoming.url);
    const readOnly = incoming.method === 'GET' || incoming.method === 'HEAD';
    const hasBody = incoming.headers['transfer-encoding'] !== undefined ||
      Number(incoming.headers['content-length'] ?? 0) !== 0;
    if (!target || target.origin !== origin || target.username || target.password || !readOnly || hasBody) {
      outgoing.writeHead(403, { 'content-type': 'text/plain' }).end('Blocked by the tracking check.');
      return;
    }

    const upstream = request(target, {
      method: incoming.method,
      headers: { ...forwardHeaders(incoming.headers), host: target.host },
      timeout: timeoutMs,
    }, response => {
      outgoing.writeHead(response.statusCode, forwardHeaders(response.headers));
      response.on('error', () => outgoing.destroy());
      response.pipe(outgoing);
    });
    upstream.on('timeout', () => upstream.destroy());
    upstream.on('error', () => {
      if (outgoing.headersSent) outgoing.destroy();
      else outgoing.writeHead(502, { 'content-type': 'text/plain' }).end('Preview request failed.');
    });
    outgoing.on('close', () => upstream.destroy());
    upstream.end();
  });
  for (const event of ['connect', 'upgrade']) {
    server.on(event, (_request, socket) => socket.destroy());
  }
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  return {
    server: `http://127.0.0.1:${server.address().port}`,
    async close() {
      await new Promise(resolve => {
        server.close(resolve);
        server.closeAllConnections();
      });
    },
  };
}
