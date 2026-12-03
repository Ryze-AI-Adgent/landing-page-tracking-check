function oneLine(value) {
  return String(value).replace(/[\x00-\x1f\x7f]/g, ' ');
}

function markdownCell(value) {
  return oneLine(value).replace(/[&<>]/g, character => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[character])
    .replace(/[\\|*_`\[\]~]/g, '\\$&');
}

export function makeReport(cases, error) {
  const failedCases = cases.filter(entry => entry.findings.some(item => item.result === 'fail')).length;
  return { schemaVersion: 1, result: error ? 'error' : failedCases ? 'fail' : 'pass',
    failedCases, cases, ...(error ? { error } : {}) };
}

export function asMarkdown(report) {
  const lines = ['## Landing page tracking check', ''];
  if (report.error) return [...lines, `**ERROR** · ${markdownCell(report.error)}`, ''].join('\n');
  lines.push(`**${report.result.toUpperCase()}** · ${report.failedCases} of ${report.cases.length} cases failed.`, '',
    '| Case | Check | Result | Detail |', '| --- | --- | --- | --- |');
  for (const { id, findings } of report.cases) {
    for (const { check, result, message } of findings) {
      lines.push(`| ${markdownCell(id)} | ${check} | ${result} | ${markdownCell(message)} |`);
    }
  }
  const routed = report.cases.filter(entry => entry.hops.length);
  if (routed.length) {
    lines.push('', 'HTTP navigation', '');
    for (const { id, hops } of routed) {
      const path = hops.map(hop => `${markdownCell(hop.path)} (${hop.status ?? 'unknown'})`).join(' → ');
      lines.push(`- **${markdownCell(id)}** · ${path}`);
    }
  }
  return [...lines, ''].join('\n');
}

export function asText(report) {
  if (report.error) return `Landing page tracking check: ERROR\n  ${oneLine(report.error)}`;
  const lines = [`Landing page tracking check: ${report.result.toUpperCase()} (${report.failedCases}/${report.cases.length} failed)`];
  for (const { id, findings, hops } of report.cases) {
    const result = findings.some(item => item.result === 'fail') ? 'FAIL' : 'PASS';
    lines.push(`${result} ${id}`);
    if (hops.length) lines.push(`  HTTP: ${hops.map(({ path, status }) => `${oneLine(path)} (${status ?? 'unknown'})`).join(' -> ')}`);
    for (const { result, code, message } of findings) lines.push(`  ${result.toUpperCase()} ${code}: ${oneLine(message)}`);
  }
  return lines.join('\n');
}

export function githubAnnotations(report) {
  const escape = value => String(value).replace(/%/g, '%25').replace(/\r/g, '%0D').replace(/\n/g, '%0A');
  if (report.error) return [`::error title=Landing page tracking check::${escape(report.error)}`];
  return report.cases.flatMap(({ id, findings }) => {
    const failures = findings.filter(item => item.result === 'fail');
    if (!failures.length) return [];
    const messages = failures.slice(0, 3).map(item => item.message);
    if (failures.length > messages.length) messages.push('See the job summary for additional failures.');
    return [`::error title=Tracking check - ${id}::${escape(messages.join(' '))}`];
  });
}
