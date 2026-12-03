import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';

export const fixtureConfig = fileURLToPath(new URL('./tracking.config.json', import.meta.url));

export async function startPreview(port = 0) {
  const pages = new Map(await Promise.all(['working', 'broken'].map(async name => [
    name, await readFile(new URL(`./pages/${name}.html`, import.meta.url)),
  ])));
  const server = createServer((request, response) => {
    const url = new URL(request.url, 'http://127.0.0.1');
    for (const [name, page] of pages) {
      if (url.pathname === `/go/${name}`) {
        if (name === 'broken') url.searchParams.delete('utm_campaign');
        response.writeHead(302, { location: `/landing/${name}${url.search}` }).end();
        return;
      }
      if (url.pathname === `/landing/${name}`) {
        response.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }).end(page);
        return;
      }
    }
    response.writeHead(404).end();
  });
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(port, '127.0.0.1', resolve);
  });
  return {
    origin: `http://127.0.0.1:${server.address().port}`,
    async close() {
      await new Promise(resolve => server.close(resolve));
    },
  };
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  const { values } = parseArgs({ options: { port: { type: 'string', default: '4173' } } });
  const preview = await startPreview(Number(values.port));
  console.log(`Sample preview listening at ${preview.origin}`);
}
