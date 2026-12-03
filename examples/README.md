# Sample tracking reports

Chromium generated both reports using the included newsletter preview and sample data.

| Case | What the check sees | Reports |
| --- | --- | --- |
| Working | The redirect keeps all UTM values and one test click adds the expected lead event. | [Markdown](passing.md) · [JSON](passing.json) |
| Broken | The redirect drops `utm_campaign`. A matching event already exists on load, but the click adds a lead with a different `form_id`. | [Markdown](failing.md) · [JSON](failing.json) |

Run these commands from the repository root to regenerate both reports.

```sh
npm run demo -- --json examples/passing.json --markdown examples/passing.md
npm run demo -- --case broken --json examples/failing.json --markdown examples/failing.md
```

The second command exits `1` and still writes both files. To keep the preview running while you inspect it, run `node examples/preview.js --port 4173`.
