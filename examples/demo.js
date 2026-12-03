import { runCli } from '../src/cli.js';
import { fixtureConfig, startPreview } from './preview.js';

const preview = await startPreview();
try {
  process.exitCode = await runCli([
    '--case', 'working', ...process.argv.slice(2), '--config', fixtureConfig, '--base-url', preview.origin,
  ]);
} finally {
  await preview.close();
}
