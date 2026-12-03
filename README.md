<!-- ryze-readme-header-v7 -->

<p align="center">
  <a href="https://www.get-ryze.ai/?utm_source=github&amp;utm_medium=readme&amp;utm_campaign=ryze-ai-agent-landing-page-tracking-check&amp;utm_content=readme_logo">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="assets/ryze-wordmark-dark.png">
      <img alt="Ryze AI" src="assets/ryze-wordmark-light.png" width="270">
    </picture>
  </a>
</p>

<h1 align="center">Ryze AI - Landing Page Tracking Check for GitHub Actions</h1>

<p align="center">Test a landing page before it goes live. Give the CLI a campaign URL and the browser event you expect. It reports whether URL tags, redirects, and the <code>dataLayer</code> event pass.</p>

<p align="center"><a href="#workflow-preview">Workflow preview</a> · <a href="#quick-start">Quick start</a> · <a href="#related-ryze-repositories">Related repositories</a> · <a href="#license">License</a></p>

<p align="center">
  <a href="https://www.get-ryze.ai/?utm_source=github&amp;utm_medium=readme&amp;utm_campaign=ryze-ai-agent-landing-page-tracking-check&amp;utm_content=readme_badge"><img alt="Ryze AI" src="https://img.shields.io/badge/Ryze_AI-FF6B35"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-16a34a"></a>
</p>

## Workflow preview

<p align="center"><img src="assets/features/skill-and-ryze.gif" width="1280" height="640" alt="Ryze AI - Landing Page Tracking Check for GitHub Actions workflow comparison"></p>

| Capability | Without [Ryze](https://www.get-ryze.ai/) | With [Ryze](https://www.get-ryze.ai/) |
| --- | :---: | :---: |
| Check URLs, query parameters, and redirects in a browser | ✅ | ✅ |
| Check expected dataLayer events on a loaded page | ✅ | ✅ |
| Run the tracking check in GitHub Actions | ✅ | ✅ |
| Pull recent landing-page sessions from connected GA4 for the checked URL | ❌ | ✅ |
| Read live conversion totals by acquisition source from connected GA4 | ❌ | ✅ |
| Compare the checked landing page with current linked ad campaign performance | ❌ | ✅ |

The tracking check runs on its own in GitHub Actions without Ryze. [Connect Ryze](https://help.get-ryze.ai/claude/connect) to save time reviewing connected analytics alongside the results.

## Quick start

Unpack the repository. With Node.js 22.1 or later, install the npm packages and Chromium Headless Shell, then run the demo. It serves sample pages locally and needs no ad account or API credentials.

```sh
npm ci
npx playwright install --only-shell chromium
npm run demo
```

The `working` case exits `0` with `Landing page tracking check: PASS (0/1 failed)`. The redirect preserves all three UTM values. A test click adds the expected `generate_lead` event.

```sh
npm run demo -- --case broken
```

The `broken` case exits `1`. Its landing page still loads with HTTP `200`, but the redirect drops `utm_campaign` and the new click event has a different `form_id`.

```text
Landing page tracking check: FAIL (1/1 failed)
FAIL broken
  HTTP: /go/broken (302) -> /landing/broken (200)
  PASS PAGE_OK: Loaded HTML at /landing/broken.
  FAIL EVENT_FIELDS_MISMATCH: "generate_lead" fired after the click with missing or different fields: form_id.
  FAIL TAG_MISSING: utm_campaign is missing at HTTP hop 2 (/landing/broken).
```

The [fixture and generated reports](examples/README.md) include Markdown and JSON for both cases. In PowerShell, use `npm.cmd` and `npx.cmd` if script execution is disabled. On Linux, add `--with-deps` to the browser install command if Chromium's system libraries are missing.

## GitHub Action

Start the preview server on `127.0.0.1` in the same job. When the server is ready, run this step from a checkout of this repository. The [pull-request workflow](.github/workflows/test.yml) shows the full setup with a sample site and report upload.

```yaml
- name: Check campaign tracking
  id: tracking
  uses: ./
  with:
    config: tracking.config.json
```

| Input | Default | Use |
| --- | --- | --- |
| `config` | `tracking.config.json` | JSON file in the caller's workspace. |
| `base-url` | From config | Override the preview origin, for example when CI chooses the port. |
| `case` | All cases | Run one case by ID. |
| `report-directory` | `.tracking-check` | Directory for `tracking-report.json` and `tracking-report.md`. |

To call the action from another repository, use an accessible release or commit and authorize that repository to use the action if it is private. A failed check fails the step and adds an annotation and job summary. The outputs are `result` (`pass`, `fail`, or `error`) and `failed-cases`. The example workflow uses `contents: read`.

## Configuration

Copy the [sample config](examples/tracking.config.json), point it at your preview, and replace the cases with your own fictional campaign URLs and expected events.

```json
{
  "baseUrl": "http://127.0.0.1:4173",
  "requiredTags": ["utm_source", "utm_medium", "utm_campaign"],
  "cases": [
    {
      "id": "newsletter-lead",
      "url": "/go/newsletter?utm_source=search&utm_medium=cpc&utm_campaign=spring",
      "expectedPath": "/newsletter",
      "event": {
        "trigger": "click",
        "selector": "#demo-signup",
        "name": "generate_lead",
        "fields": { "form_id": "newsletter" }
      }
    }
  ]
}
```

- `requiredTags` defaults to the three UTM names above. Set it per config. Include a fictional `gclid` or `fbclid` for campaigns that require one.
- `url` is root-relative. Tag names and decoded values are case-sensitive. The optional `expectedPath` is the final path without a query string.
- For a page-load event, use `"trigger": "load"` or omit `trigger`. A `click` needs a selector for one clickable element and checks new entries after that click in the same document. Expected fields match by value and type. Nested objects can include additional fields.
- `timeoutMs` defaults to `5000` for each wait. Set `dataLayerName` if your page uses a different global array.

Run against a preview already running on your machine:

```sh
npm run check -- --config tracking.config.json --json tracking-report.json --markdown tracking-report.md
```

The CLI exits `0` for a pass, `1` for a failed check, or `2` for a setup or usage error.

## What the result covers

Use a test preview with stubbed backends. Chromium opens the page, and the proxy forwards only GET and HEAD requests to the local address in your config. The report shows paths and event field names. It leaves out URL query values and submitted field values. Use sample parameters and keep sensitive data out of paths, case IDs, and event names.

The check covers the campaign URL, each redirect, the final HTML page, and the browser event. Verify server-side tracking, delivery to ad platforms, and attributed conversions separately. For a live conversion drop, compare campaign clicks and conversions with the same attribution settings and account for reporting lag.

The CLI and composite action use the same config and run the same checks. The CLI drives Chromium and returns an exit code for CI. Both cover the full workflow.

## Contributing

Run `npm test` before submitting a change. See [Contributing](CONTRIBUTING.md) and the [changelog](CHANGELOG.md). Released under the [MIT License](LICENSE).

## Related [Ryze](https://www.get-ryze.ai/) repositories

- [Ryze AI - HTML email campaign preview for Claude Code](https://github.com/irinabuht12-oss/ryze-email-campaigns-claude): Claude Code skill and offline CLI that turn a product brief and PNG into HTML and plain-text campaign email previews.
- [Ryze AI - Claude Skills for Marketing: 49 free marketing skills for Claude Code and claude.ai](https://github.com/irinabuht12-oss/ryze-claude-marketing-skills): Marketing skills for Claude Code and Claude.ai covering paid ads, SEO, landing pages, email, and analytics, with optional live data via [Ryze AI](https://www.get-ryze.ai/) MCP.
- [Ryze AI - Social media Claude skills](https://github.com/Ryze-AI-Adgent/ryze-ai-agent-social-media-claude-skills): Claude skills for editorial calendars, organic social posts, repurposing and tracked link review.

## License

[MIT](LICENSE)

---

<p align="center"><a href="https://www.get-ryze.ai/">Ryze AI</a> · <a href="https://help.get-ryze.ai/">Help Center</a></p>
