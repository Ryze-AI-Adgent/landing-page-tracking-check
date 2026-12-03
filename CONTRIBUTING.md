# Contributing

Run the check and tests from the repository root with Node.js 22.1 or later.

```sh
npm ci
npx playwright install --only-shell chromium
npm test
```

For a tracking bug, include the CLI command, the finding code, the redirect statuses and a minimal fixture that reproduces it. Use fictional paths, campaign tags and event values.

Keep network tests on loopback. Add a regression test when changing a check or report format. If the demo output changes, regenerate the examples with the commands in [examples/README.md](examples/README.md).
