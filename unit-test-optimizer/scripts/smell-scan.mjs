#!/usr/bin/env node
/**
 * smell-scan.mjs — static smell scan for unit-test optimization candidates.
 *
 * Part of the unit-test-optimizer skill. Walks test files, matches them
 * against the smell catalog's static detections, and ranks candidate files
 * by a weighted score. Runs nothing: zero cost, instant, no side effects.
 * Smell ids match `references/smell-catalog.md` (S1..S8).
 *
 * Usage:
 *   node smell-scan.mjs [root ...]        # default: staffily's five roots
 *   node smell-scan.mjs --json [root ...] # machine-readable
 *   node smell-scan.mjs --top 50 [root ...]
 *   node smell-scan.mjs --help
 *
 * Exit code is always 0 (except --help misuse): smells are findings to
 * review, not errors. A high score means "read this file first", nothing
 * more — every rule is a heuristic and the catalog's fix ladders are the
 * real guide.
 */

import { readdirSync, readFileSync, statSync, existsSync } from 'node:fs';
import { join, relative } from 'node:path';

const DEFAULT_ROOTS = ['api/src', 'web/src', 'web/internals', 'scripts', 'e2e/support'];
const SKIP_DIRS = new Set(['node_modules', '.git', 'dist', 'build', 'coverage', '.pi', '.agents']);
const TEST_RE = /\.(integration\.)?(test|spec)\.[cm]?[jt]sx?$/;

/** id, weight, legend text, and a per-file detector. Count is capped at 3 in the score. */
const RULES = [
  {
    id: 'sleep',
    weight: 5,
    legend: 'fixed sleeps / real-clock waits (S1: replace with awaits, fake timers, or polling)',
    detect(lines, ctx) {
      let count = 0;
      for (const line of lines) {
        if (/\b(setTimeout|sleep)\s*\(/.test(line)) count += 1;
        else if (/await\s+new\s+Promise[^)]*setTimeout/.test(line)) count += 1;
      }
      return { count, weight: ctx.fakeTimers ? 3 : this.weight };
    },
  },
  {
    id: 'long-timeout',
    weight: 3,
    legend: 'wait/timeout literals >= 1000ms (S1: worst-case waits paid every run)',
    detect(lines) {
      let count = 0;
      for (const line of lines) {
        if (!/setTimeout|waitFor|timeout/i.test(line)) continue;
        for (const m of line.matchAll(/(\d[\d_]*)/g)) {
          if (Number(m[1].replace(/_/g, '')) >= 1000) {
            count += 1;
            break;
          }
        }
      }
      return { count, weight: this.weight };
    },
  },
  {
    id: 'per-test-setup',
    weight: 3,
    legend: '>=3 beforeEach, or async beforeEach (S2: apply mutation test, then beforeAll)',
    detect(lines) {
      const count = lines.filter((l) => /\bbeforeEach\s*\(/.test(l)).length;
      const asyncSetup = lines.some((l) => /beforeEach\s*\(\s*async/.test(l));
      return { count, weight: this.weight, flag: count >= 3 || asyncSetup };
    },
  },
  {
    id: 'per-test-db-reset',
    weight: 4,
    legend: 'executed TRUNCATE / DELETE FROM as fixture management (S3: prefer useTransaction rollback)',
    detect(lines) {
      let count = 0;
      for (let i = 0; i < lines.length; i += 1) {
        const line = lines[i];
        // SQL statements being asserted on (content under test), not executed resets.
        if (/\b(includes|expect|toBe|toEqual|toMatchSnapshot)\s*\(/.test(line)) continue;
        if (!/TRUNCATE\s+(TABLE|["'])|DELETE\s+FROM/i.test(line)) continue;
        // A reset is executed: in a hook, or through a query call in the line or just above it.
        const context = lines.slice(Math.max(0, i - 2), i + 1).join('\n');
        if (/beforeEach|afterEach|beforeAll|afterAll|\.query\s*\(|\.execute\s*\(|queryRunner/.test(context)) {
          count += 1;
        }
      }
      return { count, weight: this.weight };
    },
  },
  {
    id: 'scratch-db',
    weight: 2,
    legend: 'useScratchDatabase: per-file DB + migrations (S3/S8: template-DB proposal)',
    detect(lines) {
      const count = lines.filter((l) => /useScratchDatabase|createScratchDatabase/.test(l)).length;
      return { count, weight: this.weight };
    },
  },
  {
    id: 'real-network',
    weight: 5,
    legend: 'fetch()/external URL that may leave the process (S4: unit tests must be self-contained)',
    detect(lines, ctx) {
      // Local-ish hosts are the app's own test server, not the outside world.
      const LOCALISH = /localhost|127\.0\.0\.1|0\.0\.0\.0|example\.|\.test\b/;
      let count = 0;
      for (const line of lines) {
        const urls = [...line.matchAll(/https?:\/\/[^'"\s)]+/g)].map((m) => m[0]);
        const external = urls.filter((u) => !LOCALISH.test(u));
        if (external.length > 0) {
          count += external.length;
          continue;
        }
        // A fetch with no URL literal on its line: target hidden in a variable — a lead to check.
        if (/\bfetch\s*\(/.test(line) && urls.length === 0) count += 1;
      }
      // msw / MockLink intercept at the boundary — presence downgrades, never clears.
      return { count, weight: ctx.mocksNetwork ? 1 : this.weight };
    },
  },
  {
    id: 'fs-sync',
    weight: 2,
    legend: 'sync fs calls in tests (S2/S5: build once in beforeAll when read-only)',
    detect(lines) {
      const count = lines.filter((l) => /\b(readFileSync|writeFileSync|mkdirSync|rmSync|mkdtempSync|copyFileSync)\s*\(/.test(l)).length;
      return { count, weight: this.weight };
    },
  },
  {
    id: 'kdf',
    weight: 4,
    legend: 'KDF/crypto-per-test: bcrypt/argon/scrypt/pbkdf2 (S5: amortize or inject)',
    detect(lines) {
      const count = lines.filter((l) => /bcrypt|argon2?|scrypt|pbkdf2|deriveBits/i.test(l)).length;
      return { count, weight: this.weight };
    },
  },
  {
    id: 'query-loop',
    weight: 3,
    legend: 'loop around .query(/SELECT: N+1 pattern (S3: production-code signal — report)',
    detect(lines) {
      let count = 0;
      for (let i = 0; i < lines.length; i += 1) {
        if (!/\bfor\s*\(|\.forEach\s*\(|\.map\s*\(/.test(lines[i])) continue;
        const window = lines.slice(i, i + 7).join('\n');
        if (/\.query\s*\(|SELECT\s/i.test(window)) count += 1;
      }
      return { count, weight: this.weight };
    },
  },
  {
    id: 'select-star',
    weight: 2,
    legend: 'SELECT * (S3: name the columns; fragile and more I/O)',
    detect(lines) {
      const count = lines.filter((l) => /SELECT\s+\*/i.test(l)).length;
      return { count, weight: this.weight };
    },
  },
  {
    id: 'render-repeat',
    weight: 2,
    legend: '>=6 render(< per file (S6: full-Providers mounts; mount what you assert)',
    detect(lines) {
      const count = lines.filter((l) => /render\s*</.test(l)).length;
      return { count, weight: this.weight, flag: count >= 6 };
    },
  },
  {
    id: 'console-capture',
    weight: 1,
    legend: 'console/log capture present (S8: verify buffers are cleared per test)',
    detect(lines) {
      const count = lines.filter((l) => /consoleLines|captureConsole|collectConsole/.test(l)).length;
      return { count, weight: this.weight };
    },
  },
  {
    id: 'wall-clock',
    weight: 1,
    legend: 'new Date() without fake/system time (flakiness risk, not speed)',
    detect(lines, ctx) {
      const count = lines.filter((l) => /new Date\s*\(\s*\)/.test(l)).length;
      return { count, weight: ctx.fakeTimers ? 0 : this.weight };
    },
  },
  {
    id: 'large-file',
    weight: 1,
    legend: '>=25 tests in one file (splitting is hygiene; check duplicate scenarios)',
    detect(lines) {
      const count = lines.filter((l) => /\b(it|test)\s*[(.]/.test(l)).length;
      return { count, weight: this.weight, flag: count >= 25 };
    },
  },
  {
    id: 'vi-mock',
    weight: 0,
    legend: 'vi.mock usage (info: check each is a boundary mock, not the thing under test)',
    detect(lines) {
      const count = lines.filter((l) => /vi\.mock\s*\(/.test(l)).length;
      return { count, weight: 0 };
    },
  },
];

const MARKERS = [
  { id: 'fake-timers', re: /useFakeTimers/ },
  { id: 'transaction', re: /useTransaction/ },
  { id: 'mocks-network', re: /msw|MockLink|node-mocks-http/ },
];

function parseArgs(argv) {
  const args = { json: false, top: 30, roots: [], help: false };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--help' || a === '-h') args.help = true;
    else if (a === '--json') args.json = true;
    else if (a === '--top') {
      const n = Number(argv[i + 1]);
      if (!Number.isFinite(n) || n < 1) throw new Error('--top needs a positive number');
      args.top = n;
      i += 1;
    } else if (a.startsWith('-')) throw new Error(`unknown option: ${a}`);
    else args.roots.push(a);
  }
  return args;
}

const HELP = `smell-scan.mjs — static scan for unit-test optimization candidates

  node smell-scan.mjs [options] [root ...]

  --json       machine-readable output
  --top N      how many candidates to list (default 30)
  --help       this text

  Roots default to staffily's five test roots when run from the repo root:
  ${DEFAULT_ROOTS.join(' ')}
  Any root that doesn't exist is skipped with a note. Smell ids and fix
  ladders: references/smell-catalog.md in this skill.`;

function* walk(dir, out = []) {
  let entries;
  try {
    entries = readdirSync(dir, { withFileTypes: true });
  } catch (err) {
    process.stderr.write(`warning: cannot read ${dir}: ${err.message}\n`);
    return;
  }
  for (const entry of entries) {
    if (entry.name.startsWith('.') && entry.name !== '.') continue;
    if (SKIP_DIRS.has(entry.name)) continue;
    const full = join(dir, entry.name);
    if (entry.isDirectory()) yield* walk(full, out);
    else if (entry.isFile() && TEST_RE.test(entry.name)) yield full;
  }
}

function scanFile(path) {
  let text;
  try {
    text = readFileSync(path, 'utf8');
  } catch (err) {
    process.stderr.write(`warning: cannot read ${path}: ${err.message}\n`);
    return null;
  }
  const lines = text.split('\n');
  const ctx = {};
  for (const marker of MARKERS) ctx[marker.id] = marker.re.test(text);
  const smells = {};
  let score = 0;
  for (const rule of RULES) {
    try {
      const { count, weight, flag } = rule.detect(lines, ctx);
      if (!count) continue;
      if (flag === false) continue; // heuristic not met (e.g. <3 beforeEach)
      smells[rule.id] = count;
      score += (weight || 0) * Math.min(count, 3);
    } catch (err) {
      process.stderr.write(`warning: rule ${rule.id} failed on ${path}: ${err.message}\n`);
    }
  }
  const tests = lines.filter((l) => /\b(it|test)\s*[(.]/.test(l)).length;
  const markers = MARKERS.filter((m) => ctx[m.id]).map((m) => m.id);
  return { path, tests, score, smells, markers };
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

  let roots = args.roots.length > 0 ? args.roots : DEFAULT_ROOTS.filter((r) => existsSync(r));
  if (roots.length === 0) {
    if (args.roots.length === 0) {
      process.stderr.write(`note: none of ${DEFAULT_ROOTS.join(', ')} exist here; scanning '.' instead\n`);
      roots = ['.'];
    }
  }
  const missing = args.roots.length > 0 ? args.roots.filter((r) => !existsSync(r)) : DEFAULT_ROOTS.filter((r) => !existsSync(r));
  for (const m of missing) process.stderr.write(`note: skipping missing root ${m}\n`);

  const results = [];
  let filesSeen = 0;
  for (const root of roots) {
    if (!statSync(root).isDirectory()) continue;
    for (const file of walk(root)) {
      filesSeen += 1;
      const r = scanFile(file);
      if (r) results.push(r);
    }
  }

  results.sort((a, b) => b.score - a.score || a.path.localeCompare(b.path));
  const totals = {};
  for (const r of results) for (const id of Object.keys(r.smells)) totals[id] = (totals[id] ?? 0) + 1;

  if (args.json) {
    process.stdout.write(
      `${JSON.stringify({ generatedAt: new Date().toISOString(), roots, filesScanned: filesSeen, results, totals }, null, 2)}\n`,
    );
    return;
  }

  const shown = results.filter((r) => r.score > 0).slice(0, args.top);
  process.stdout.write(`smell scan — ${filesSeen} test files in ${roots.join(' ')}\n\n`);
  if (shown.length === 0) {
    process.stdout.write('No smells matched. Run the timing rank before concluding anything: static silence is not speed.\n');
    return;
  }
  process.stdout.write(`top ${shown.length} candidates (score = Σ weight × count, count capped at 3 per smell):\n\n`);
  const scoreW = Math.max(...shown.map((r) => String(r.score).length));
  const testsW = Math.max(4, ...shown.map((r) => String(r.tests).length));
  for (const r of shown) {
    const smells = Object.entries(r.smells)
      .map(([id, n]) => `${id}:${n}`)
      .join(' ');
    const marks = r.markers.length > 0 ? `  [${r.markers.join(',')}]` : '';
    process.stdout.write(
      `  ${String(r.score).padStart(scoreW)}  ${String(r.tests).padStart(testsW)} tests  ${relative('.', r.path)}  ${smells}${marks}\n`,
    );
  }
  process.stdout.write(`\nsmell totals (files affected):\n`);
  for (const [id, n] of Object.entries(totals).sort((a, b) => b[1] - a[1])) {
    const rule = RULES.find((r) => r.id === id);
    process.stdout.write(`  ${String(n).padStart(4)}  ${id} (w${rule?.weight ?? '?'}) — ${rule?.legend ?? ''}\n`);
  }
  process.stdout.write(`\nmarkers: fake-timers/transaction/mocks-network are good patterns already in a file.\n`);
  process.stdout.write(`Fix ladders and do-not-fix conditions: references/smell-catalog.md in this skill.\n`);
}

main();
