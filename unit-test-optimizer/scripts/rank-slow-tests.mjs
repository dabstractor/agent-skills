#!/usr/bin/env node
/**
 * rank-slow-tests.mjs — rank the slowest files and tests from a Vitest JSON
 * reporter dump. Part of the unit-test-optimizer skill; the measurement
 * instrument for Phase 1 ("no before/after numbers, no claim").
 *
 * Produce the dump first (plain run, not a coverage run — instrumentation
 * inflates durations). In staffily everything goes through make, e.g.:
 *
 *   make test file=api/src/foo.test.ts \
 *        args='--reporter=json --outputFile=/tmp/vitest-report.json'
 *   node rank-slow-tests.mjs /tmp/vitest-report.json
 *
 * Or from any runner that supports the jest-style JSON shape:
 *
 *   npx vitest run --reporter=json --outputFile=/tmp/report.json [filters]
 *
 * Usage:
 *   node rank-slow-tests.mjs <report.json> [--top N] [--json]
 *   node rank-slow-tests.mjs - < report.json        (read from stdin)
 *   node rank-slow-tests.mjs --help
 *
 * The parser is defensive about the JSON shape: file duration comes from
 * `duration`, else `endTime - startTime`, else the sum of its tests'
 * durations. Missing numbers print as 'n/a' rather than crashing.
 */

import { readFileSync } from 'node:fs';

const HELP = `rank-slow-tests.mjs — rank slowest files/tests from a Vitest JSON report

  node rank-slow-tests.mjs <report.json> [--top N] [--json]
  node rank-slow-tests.mjs - < report.json

  --top N   how many rows to list (default 25)
  --json    machine-readable output
  --help    this text

  Make the report first:
    vitest run --reporter=json --outputFile=report.json
  (in staffily, through make — see references/staffily-test-map.md).`;

function parseArgs(argv) {
  const args = { file: null, top: 25, json: false, help: false };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--help' || a === '-h') args.help = true;
    else if (a === '--json') args.json = true;
    else if (a === '--top') {
      const n = Number(argv[i + 1]);
      if (!Number.isFinite(n) || n < 1) throw new Error('--top needs a positive number');
      args.top = n;
      i += 1;
    } else if (a === '-') args.file = '-';
    else if (!a.startsWith('-') && args.file === null) args.file = a;
    else throw new Error(`unexpected argument: ${a}`);
  }
  if (!args.help && args.file === null) throw new Error('a report file (or - for stdin) is required');
  return args;
}

function fmt(ms) {
  if (ms == null || !Number.isFinite(ms)) return 'n/a';
  if (ms < 1000) return `${Math.round(ms)}ms`;
  if (ms < 60_000) return `${(ms / 1000).toFixed(1)}s`;
  const m = Math.floor(ms / 60_000);
  const s = Math.round((ms % 60_000) / 1000);
  return `${m}m${String(s).padStart(2, '0')}s`;
}

const PROJECT_RES = [
  ['api', /(^|\/)api\//],
  ['generators', /(^|\/)web\/internals\//],
  ['web', /(^|\/)web\//],
  ['scripts', /(^|\/)scripts\//],
  ['e2e-support', /(^|\/)e2e\//],
];

function projectOf(path) {
  for (const [name, re] of PROJECT_RES) if (re.test(path)) return name;
  return 'other';
}

function readReport(file) {
  const text = file === '-' ? readFileSync(0, 'utf8') : readFileSync(file, 'utf8');
  const data = JSON.parse(text);
  const results = data?.testResults ?? data?.data?.testResults;
  if (!Array.isArray(results)) {
    process.stderr.write(
      `error: no testResults[] in the report. Produce it with:\n` +
        `  vitest run --reporter=json --outputFile=<file>\n` +
        `(in staffily, through make — see references/staffily-test-map.md)\n`,
    );
    process.exit(1);
  }
  return data;
}

function num(v) {
  return typeof v === 'number' && Number.isFinite(v) ? v : null;
}

function main() {
  let args;
  try {
    args = parseArgs(process.argv.slice(2));
  } catch (err) {
    process.stderr.write(`${err.message}\n\n${HELP}\n`);
    process.exit(2);
  }
  if (args.help) {
    process.stdout.write(`${HELP}\n`);
    return;
  }

  const data = readReport(args.file);
  const files = [];
  const tests = [];

  for (const r of data.testResults) {
    const name = String(r.name ?? '<unnamed>');
    const assertions = Array.isArray(r.assertionResults) ? r.assertionResults : [];
    const perTest = [];
    for (const a of assertions) {
      const duration = num(a.duration);
      tests.push({
        file: name,
        name: String(a.fullName ?? a.title ?? '<unnamed>'),
        status: String(a.status ?? 'unknown'),
        duration,
      });
      if (duration != null) perTest.push(duration);
    }
    let duration = num(r.duration);
    if (duration == null && num(r.startTime) != null && num(r.endTime) != null) {
      duration = r.endTime - r.startTime;
    }
    if (duration == null) duration = perTest.length > 0 ? perTest.reduce((s, d) => s + d, 0) : null;
    files.push({ name, duration, tests: assertions.length, status: String(r.status ?? 'unknown') });
  }

  const known = files.filter((f) => f.duration != null).map((f) => f.duration);
  const total = known.length > 0 ? known.reduce((s, d) => s + d, 0) : null;
  const rankedFiles = [...files].sort((a, b) => (b.duration ?? -1) - (a.duration ?? -1));
  const rankedTests = [...tests].sort((a, b) => (b.duration ?? -1) - (a.duration ?? -1));

  const projects = {};
  for (const f of files) {
    const p = projectOf(f.name);
    projects[p] ??= { files: 0, tests: 0, total: 0, known: 0 };
    projects[p].files += 1;
    projects[p].tests += f.tests;
    if (f.duration != null) {
      projects[p].total += f.duration;
      projects[p].known += 1;
    }
  }

  if (args.json) {
    process.stdout.write(
      `${JSON.stringify(
        {
          generatedAt: new Date().toISOString(),
          files: rankedFiles,
          tests: rankedTests,
          projects,
          total,
        },
        null,
        2,
      )}\n`,
    );
    return;
  }

  process.stdout.write(`vitest timing rank — ${files.length} files, ${tests.length} tests, total ${fmt(total)}\n`);
  if (total == null) process.stdout.write(`(no durations found in the report — check the reporter flags)\n`);
  const failed = files.filter((f) => f.status === 'failed').length;
  if (failed > 0) process.stdout.write(`warning: ${failed} file(s) failed — timings of failed runs are not a baseline\n`);

  process.stdout.write(`\nby project:\n`);
  const rows = Object.entries(projects).sort((a, b) => b[1].total - a[1].total);
  for (const [name, p] of rows) {
    const share = total != null && p.total > 0 ? ` (${((p.total / total) * 100).toFixed(1)}%)` : '';
    process.stdout.write(`  ${name.padEnd(12)} ${fmt(p.total).padStart(9)}${share}  ${p.files} files, ${p.tests} tests\n`);
  }

  process.stdout.write(`\nslowest files:\n`);
  for (const f of rankedFiles.slice(0, args.top)) {
    const share = total != null && f.duration != null && total > 0 ? ` ${((f.duration / total) * 100).toFixed(1)}%` : '';
    process.stdout.write(`  ${fmt(f.duration).padStart(9)}${share.padStart(7)}  ${f.tests} tests  ${f.name}\n`);
  }

  process.stdout.write(`\nslowest tests:\n`);
  for (const t of rankedTests.slice(0, args.top)) {
    if (t.duration == null) continue;
    process.stdout.write(`  ${fmt(t.duration).padStart(9)}  ${t.name}  [${t.file}]\n`);
  }

  process.stdout.write(
    `\nnext: cross-reference with the smell scan — a target must be slow AND smell.\n` +
      `Check for progressive slowdown (each file slower than the last = accumulation, catalog S8).\n` +
      `Baselines must come from plain runs, never coverage runs.\n`,
  );
}

main();
