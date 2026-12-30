// The register block on the real files of a release of a dataset of kind table (SPEC_WEB_DCPOWER r2 9). Needs a folder in the
// bucket layout (the files of the release in <folder>/<dataset>/v<version>/); without ABF_DATA_LOCAL the tests are skipped.
// The release is found by its manifest (kind table), not by name.
//
// Run from the repository root:  ABF_DATA_LOCAL=/path/to/bucket node tests/run.cjs tests/table-real.test.ts
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { Body } from '../components/map/TableBlock';
import type { TableView } from '../lib/data';
import { buildGroups, chartsOf, missingEdgeIds, parseTable } from '../lib/tableView';

const LOCAL = process.env.ABF_DATA_LOCAL || '';
const load = new Function('p', 'return import(p)') as (p: string) => Promise<any>;
const sha = (b: Buffer | string) => createHash('sha256').update(b).digest('hex');
const site = JSON.parse(readFileSync(join(__dirname, '..', 'content', 'site.json'), 'utf8'));

/** The folder and manifest of the first release of kind table in the bucket */
function find(): { name: string; dir: string; man: any } | null {
  if (!LOCAL || !existsSync(LOCAL)) return null;
  for (const name of readdirSync(LOCAL)) {
    const root = join(LOCAL, name);
    if (!existsSync(root) || !/^abf-/.test(name)) continue;
    for (const v of readdirSync(root)) {
      const mp = join(root, v, 'manifest.json');
      if (!existsSync(mp)) continue;
      const man = JSON.parse(readFileSync(mp, 'utf8'));
      if (man.kind === 'table') return { name, dir: join(root, v), man };
    }
  }
  return null;
}
const rel = find();
const opts = { skip: rel ? false : 'ABF_DATA_LOCAL has no release of kind table' };

test('the release passes the checks of the build (final mode: any problem is an error)', opts, async () => {
  const { readTableSet, checkAgainstBoundaries } = await load(join(__dirname, '..', 'scripts', 'web', 'table-manifest.mjs'));
  const { name, man } = rel!;
  const problems: string[] = [];
  const bytes = (p: string) => readFileSync(join(LOCAL, p));
  const deps = {
    getBytes: async (p: string) => bytes(p),
    getJson: async (p: string) => ({ json: JSON.parse(bytes(p).toString()), bytes: bytes(p) }),
    sha256: sha,
    strict: (m: string) => problems.push(m),
    fail: (m: string) => { throw new Error(m); },
    fileUrl: (b: string, p: string) => `https://data.example/${b}${p}`,
  };
  const out = await readTableSet(man, name, site.table_views[name], deps);
  checkAgainstBoundaries(name, out.rows, Object.keys(out.rows), deps.strict);
  assert.deepEqual(problems, []);
  assert.equal(Object.keys(out.rows).length, 242);
});

function tables() {
  const dir = join(rel!.dir, 'tables');
  const summary = parseTable(readFileSync(join(dir, 'country_summary.csv'), 'utf8'));
  const mentionsText = readFileSync(join(dir, 'mentions.csv'), 'utf8');
  return { summary, mentions: parseTable(mentionsText), mentionsText };
}
/** Groups without a year whose figures differ, by the version of the release (RES_texts_DCPOWER 6 and SPEC_DCPOWER_v0_2_0) */
const NO_YEAR_SPREAD: Record<string, number> = { '0.1.0': 16, '0.2.0': 57 };
const view = () => ({ ...(site.table_views[rel!.name] as any), dataset: rel!.name, version: rel!.man.version, doi: rel!.man.doi, citation: { text: 'C', record_pattern: 'R {record_key}' }, countries: {} }) as TableView;

test('every id of min_ids / max_ids is a mention_id of the statements', opts, () => {
  const { summary, mentions } = tables();
  assert.deepEqual(missingEdgeIds(summary, mentions), []);
});

test('each country has as many groups as it has summary rows, and every statement is in a group', opts, () => {
  const { summary, mentions } = tables();
  const v = view();
  const countries = [...new Set(summary.map((r) => r.iso3))];
  assert.ok(countries.length >= 4);
  let n = 0;
  for (const c of countries) {
    const g = buildGroups(summary, mentions, c, v);
    assert.equal(g.length, summary.filter((r) => r.iso3 === c).length, c);
    for (const x of g) assert.equal(x.statements.length, Number(x.row.n_mentions), `${c} ${x.id}`);
    n += g.reduce((a, x) => a + x.statements.length, 0);
  }
  assert.equal(n, mentions.length);
});

test('the blocks of four countries open: groups, lines, statements, the quote language once', opts, () => {
  const { summary, mentions, mentionsText } = tables();
  const v = view();
  for (const c of ['IRL', 'NLD', 'RUS', 'JPN']) {
    const html = renderToStaticMarkup(createElement(Body, { view: v, iso3: c, data: { summary, mentions, mentionsText } }));
    const g = buildGroups(summary, mentions, c, v);
    assert.ok(g.length > 0, c);
    assert.match(html, /Figures named by the sources below, as they wrote them/, c);
    assert.match(html, /Official publishers only/, c);
    assert.match(html, /Download these statements \(CSV\)/, c);
    assert.equal((html.match(/<section /g) ?? []).length, g.length, `${c}: one section per group`);
    assert.equal((html.match(/Quoted in the language of the document\./g) ?? []).length <= 1, true, c);
  }
});

test('the groups without a year that hold several statements show no smallest-largest pair', opts, () => {
  const { summary, mentions, mentionsText } = tables();
  const v = view();
  let spread = 0;
  for (const c of new Set(summary.map((r) => r.iso3))) {
    for (const g of buildGroups(summary, mentions, c, v)) {
      if (g.kind !== 'no_year') continue;
      if (Number(g.row.n_mentions) > 1 && g.row.value_min !== g.row.value_max) spread++;
    }
    const html = renderToStaticMarkup(createElement(Body, { view: v, iso3: c, data: { summary, mentions, mentionsText } }));
    // no line of a group without a year carries the words of a range
    const lines = html.match(/Named figures, year not stated[^<]*/g) ?? [];
    assert.equal(lines.length, buildGroups(summary, mentions, c, v).filter((g) => g.kind === 'no_year').length, c);
  }
  assert.equal(spread, NO_YEAR_SPREAD[rel!.man.version], `version ${rel!.man.version}`);
});

test('the charts: only families with two or more years; no statement without a year is plotted', opts, () => {
  const { summary, mentions } = tables();
  const v = view();
  for (const c of new Set(summary.map((r) => r.iso3))) {
    const g = buildGroups(summary, mentions, c, v);
    for (const ch of chartsOf(g, v.official_types)) {
      assert.ok(ch.years.length >= 2, `${c} ${ch.key}`);
      const ids = new Set(ch.points.map((p) => p.id));
      for (const gg of g) for (const st of gg.statements) if (!st.period_year && !st.target_year) assert.equal(ids.has(st.mention_id), false);
    }
  }
});

test('the sentence "the source does not say the basis" is shown only for power and apparent power, not for energy or share', opts, () => {
  const { summary, mentions, mentionsText } = tables();
  const v = view();
  let seen = 0;
  for (const c of ['IRL', 'NLD', 'RUS', 'JPN']) {
    const html = renderToStaticMarkup(createElement(Body, { view: v, iso3: c, data: { summary, mentions, mentionsText } }));
    const ids = [...html.matchAll(/<li id="([^"]+)"/g)].map((m) => m[1]);
    const want = ids.filter((id) => {
      const r = mentions.find((m: any) => m.mention_id === id);
      return r && r.power_basis === 'unspecified' && (r.dimension === 'power' || r.dimension === 'apparent_power');
    }).length;
    const got = (html.match(/The source does not say whether this is IT load/g) ?? []).length;
    assert.equal(got, want, c);
    seen += ids.filter((id) => {
      const r = mentions.find((m: any) => m.mention_id === id);
      return r && r.power_basis === 'unspecified' && (r.dimension === 'energy' || r.dimension === 'share');
    }).length;
  }
  assert.ok(seen > 0, 'the check meets at least one energy or share statement');
});

test('the chart colors the marks by indicator; the legend lists only the indicators of the chart, with the labels of the dictionary', opts, () => {
  const { summary, mentions, mentionsText } = tables();
  const v = view();
  const html = renderToStaticMarkup(createElement(Body, { view: v, iso3: 'RUS', data: { summary, mentions, mentionsText } }));
  const legend = [...html.matchAll(/Indicator:<\/span>(.*?)<\/p>/g)].map((m) => m[1]);
  assert.ok(legend.length >= 1);
  assert.match(legend[0], /Operating capacity/);
  assert.doesNotMatch(legend[0], /Electricity consumption/);
  const operating = v.quantity_colors['operating_capacity'];
  assert.match(operating, /^#[0-9a-f]{6}$/i);
  assert.ok(html.includes(`fill="${operating}"`));
  assert.match(html, /a higher mark of another color is not growth/);
});
