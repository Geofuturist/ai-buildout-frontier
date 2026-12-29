// Register block of a dataset of kind table (SPEC_WEB_DCPOWER r2 5, 9): the groups, their order, the lines, the edges, the official
// filter, the chart rule, the countries without statements. Synthetic data only: no real dataset, country or table is named; the
// strings are the ones of content/site.json table_views. Real files: tests/table-real.test.ts.
//
// Run from the repository root:  node tests/run.cjs tests/table-view.test.ts
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { Body, GroupLine, Statement } from '../components/map/TableBlock';
import type { TableView } from '../lib/data';
import { blockState, buildGroups, chartsOf, citeText, copyLinks, countryCsv, formatValue, kindOf, missingEdgeIds, officialGroups, officialKind, parseTable, splitTemplate, statementsOf, textDir } from '../lib/tableView';
import type { Row } from '../lib/tableView';

const site = JSON.parse(readFileSync(join(__dirname, '..', 'content', 'site.json'), 'utf8'));
const cfg = Object.values(site.table_views)[0] as any;
const view = { ...cfg, dataset: 'ds-x', version: '9.9.9', doi: '10.5281/zenodo.1', colors: cfg.colors, countries: {}, citation: { text: 'Cite {version} {doi_url}', record_pattern: 'Rec {version}, {record_key}. {doi_url}' }, sources: [], license: { attribution_text: 'A' } } as unknown as TableView;
const OFFICIAL = view.official_types;

const base = { iso3: 'AAA', geo_scope: 'country', region: '', dc_scope: 'all_dc', quantity: 'operating_capacity', dimension: 'power', unit_std: 'MW' };
let n = 0;
const m = (o: Partial<Row>): Row => {
  n++;
  return { mention_id: `AAA-${String(n).padStart(3, '0')}`, ...base, power_basis: 'unspecified', value_as_written: `${o.value_low_std ?? '1'} MW`, value_low_std: '1', value_high_std: '1', ref_period: '', period_year: '', target_year: '', publisher: 'P', publisher_type: 'news', origin_key: 'O', origin_type: 'news', url: 'https://example.org/a%20b', doc_title: 'T', language: 'de', phrase: 'Wort', note_en: '', copies_seen: '0', verification: 'confirmed', published_date: '2026', attributed_to: '', ...o } as Row;
};
const s = (o: Partial<Row>): Row => ({ ...base, geo_scope: 'country', region: '', ref_period: '', period_year: '', target_year: '', n_mentions: '1', n_origins: '1', value_min: '1', value_max: '1', min_ids: '', max_ids: '', n_official: '0', official_min: '', official_max: '', status: 'found', ...o }) as Row;

// A small country: facts of two years, a forecast, a group without year, an additions group, a subnational part
const mentions: Row[] = [
  m({ period_year: '2024', value_low_std: '100', value_high_std: '100' }), // AAA-001
  m({ period_year: '2025', value_low_std: '200', value_high_std: '200', publisher_type: 'regulator' }), // 002
  m({ period_year: '2025', value_low_std: '300', value_high_std: '400' }), // 003
  m({ target_year: '2030', value_low_std: '900', value_high_std: '900', quantity: 'projection' }), // 004
  m({ target_year: '2027', value_low_std: '500', value_high_std: '500', quantity: 'projection' }), // 005
  m({ value_low_std: '7', value_high_std: '7' }), // 006 no year
  m({ value_low_std: '9', value_high_std: '9' }), // 007 no year
  m({ quantity: 'additions', ref_period: '2026-2030', value_low_std: '50', value_high_std: '50' }), // 008
  m({ quantity: 'additions', ref_period: '2026-2030', value_low_std: '60', value_high_std: '60' }), // 009
  m({ geo_scope: 'subnational', region: 'Zone B', period_year: '2025', value_low_std: '5', value_high_std: '5' }), // 010
  m({ geo_scope: 'subnational', region: 'Zone A', period_year: '2025', value_low_std: '6', value_high_std: '6' }), // 011
  m({ dc_scope: 'ai_dc', period_year: '2025', value_low_std: '3', value_high_std: '3' }), // 012
];
const summary: Row[] = [
  s({ geo_scope: 'subnational', region: 'Zone B', period_year: '2025', value_min: '5', value_max: '5', min_ids: 'AAA-010', max_ids: 'AAA-010' }),
  s({ dc_scope: 'ai_dc', period_year: '2025', value_min: '3', value_max: '3', min_ids: 'AAA-012', max_ids: 'AAA-012' }),
  s({ period_year: '2024', value_min: '100', value_max: '100', min_ids: 'AAA-001', max_ids: 'AAA-001' }),
  s({ quantity: 'additions', ref_period: '2026-2030', n_mentions: '2', value_min: '50', value_max: '60', min_ids: 'AAA-008', max_ids: 'AAA-009' }),
  s({ period_year: '2025', n_mentions: '2', value_min: '200', value_max: '400', min_ids: 'AAA-002', max_ids: 'AAA-003;AAA-099', n_official: '1', official_min: '200', official_max: '200' }),
  s({ quantity: 'projection', target_year: '2030', value_min: '900', value_max: '900', min_ids: 'AAA-004', max_ids: 'AAA-004' }),
  s({ n_mentions: '2', value_min: '7', value_max: '9', min_ids: 'AAA-006', max_ids: 'AAA-007' }),
  s({ quantity: 'projection', target_year: '2027', value_min: '500', value_max: '500', min_ids: 'AAA-005', max_ids: 'AAA-005' }),
  s({ geo_scope: 'subnational', region: 'Zone A', period_year: '2025', value_min: '6', value_max: '6', min_ids: 'AAA-011', max_ids: 'AAA-011' }),
];

test('the order of the groups: country first, parts by region, indicator, scope; facts latest first, forecasts by year, no year last', () => {
  const g = buildGroups(summary, mentions, 'AAA', view);
  const label = g.map((x) => `${x.row.geo_scope === 'country' ? 'C' : x.row.region}|${x.row.quantity}|${x.row.dc_scope}|${x.row.period_year || x.row.target_year || x.row.ref_period || '-'}`);
  assert.deepEqual(label, [
    'C|operating_capacity|all_dc|2025',
    'C|operating_capacity|all_dc|2024',
    'C|operating_capacity|all_dc|-',
    'C|operating_capacity|ai_dc|2025',
    'C|projection|all_dc|2027',
    'C|projection|all_dc|2030',
    'C|additions|all_dc|2026-2030',
    'Zone A|operating_capacity|all_dc|2025',
    'Zone B|operating_capacity|all_dc|2025',
  ]);
});

test('each statement lands in the group of its summary row; the groups hold all of them', () => {
  const g = buildGroups(summary, mentions, 'AAA', view);
  assert.equal(g.reduce((a, x) => a + x.statements.length, 0), mentions.length);
  for (const x of g) assert.equal(x.statements.length, Number(x.row.n_mentions));
  assert.deepEqual(g.find((x) => x.row.quantity === 'additions')?.statements.map((y) => y.mention_id), ['AAA-008', 'AAA-009']);
});

test('the kind of a group: single, range, forecast, no year; additions are kept apart by their period', () => {
  const g = buildGroups(summary, mentions, 'AAA', view);
  const by = (f: (x: (typeof g)[number]) => boolean) => g.find(f)!;
  assert.equal(by((x) => x.row.period_year === '2024').kind, 'single');
  assert.equal(by((x) => x.row.period_year === '2025' && x.row.n_mentions === '2').kind, 'range');
  assert.equal(by((x) => x.row.target_year === '2030').kind, 'single');
  assert.equal(by((x) => x.row.quantity === 'additions').kind, 'range');
  assert.equal(by((x) => x.row.quantity === 'additions').period, '2026-2030');
  assert.equal(by((x) => x.row.n_mentions === '2' && !x.row.period_year && x.row.quantity !== 'additions').kind, 'no_year');
  assert.equal(kindOf(s({ n_mentions: '3', target_year: '2031', value_min: '1', value_max: '2' })), 'forecast');
  assert.equal(kindOf(s({ quantity: 'additions', ref_period: 'unspecified', n_mentions: '2' })), 'no_year');
});

test('the edges come from min_ids / max_ids, several ids separated by ;', () => {
  const g = buildGroups(summary, mentions, 'AAA', view).find((x) => x.row.period_year === '2025' && x.row.n_mentions === '2')!;
  assert.deepEqual(g.minIds, ['AAA-002']);
  assert.deepEqual(g.maxIds, ['AAA-003', 'AAA-099']);
  // the edge of the line is a link to the first statement, the other ids are links too
  const html = renderToStaticMarkup(createElement(GroupLine, { view, g, official: false, onJump: () => undefined }));
  assert.match(html, /<a href="#AAA-002">200<\/a>/);
  assert.match(html, /<a href="#AAA-003">400<\/a>/);
  assert.match(html, /href="#AAA-099"/);
  assert.match(html, /Smallest and largest named figure, 2025: .*200.*–.*400.* MW/);
  // an id that is not a statement is reported
  assert.deepEqual(missingEdgeIds(summary, mentions), ['AAA-099']);
});

test('a group without a year has no pair of smallest and largest; a forecast and a single group have their lines', () => {
  const g = buildGroups(summary, mentions, 'AAA', view);
  const line = (x: (typeof g)[number], official = false) => renderToStaticMarkup(createElement(GroupLine, { view, g: x, official, onJump: () => undefined }));
  const noYear = g.find((x) => x.kind === 'no_year')!;
  const h = line(noYear);
  assert.match(h, /Named figures, year not stated: they may refer to different years\./);
  assert.doesNotMatch(h, /Smallest and largest|7|9|href/);
  assert.match(line(g.find((x) => x.row.target_year === '2030')!), /One named figure: (<a[^>]*>)?900(<\/a>)? MW/);
  assert.match(line(g.find((x) => x.row.period_year === '2024')!), /One named figure: (<a[^>]*>)?100(<\/a>)? MW/);
});

test('the official filter: groups with n_official 0 are gone, the line uses official_min / official_max without links', () => {
  const g = buildGroups(summary, mentions, 'AAA', view);
  const off = officialGroups(g);
  assert.equal(off.length, 1);
  assert.equal(officialKind(off[0]), 'single');
  const html = renderToStaticMarkup(createElement(GroupLine, { view, g: off[0], official: true, onJump: () => undefined }));
  assert.match(html, /Official publisher: 200 MW/);
  assert.doesNotMatch(html, /href/);
  assert.deepEqual(statementsOf(off[0], OFFICIAL).map((x) => x.mention_id), ['AAA-002']);
  // a range of official publishers
  const range = { ...off[0], row: { ...off[0].row, n_official: '2', official_min: '200', official_max: '350' } };
  assert.equal(officialKind(range), 'range');
  assert.match(renderToStaticMarkup(createElement(GroupLine, { view, g: range, official: true, onJump: () => undefined })), /Official publishers, 2025: 200–350 MW/);
  // a group without a year keeps its no-year line in the filter
  const ny = { ...g.find((x) => x.kind === 'no_year')!, row: { ...g.find((x) => x.kind === 'no_year')!.row, n_official: '2' } };
  assert.equal(officialKind(ny), 'no_year');
});

test('the chart: one chart per dimension of a geography with facts and forecasts together; two different years needed; no-year statements are not plotted', () => {
  const g = buildGroups(summary, mentions, 'AAA', view);
  const charts = chartsOf(g, OFFICIAL);
  const whole = charts.filter((c) => c.region === '');
  assert.equal(whole.length, 1);
  assert.equal(whole[0].dimension, 'power');
  // facts 2024 and 2025 and forecasts 2027 and 2030 stand on one axis
  assert.deepEqual(whole[0].years, [2024, 2025, 2027, 2030]);
  assert.equal(whole[0].points.filter((p) => !p.forecast).length, 4); // 001, 002, 003 and the other scope 012; the two no-year statements are not plotted
  assert.deepEqual(whole[0].points.filter((p) => !p.forecast).map((p) => [p.id, p.official]), [['AAA-001', false], ['AAA-012', false], ['AAA-002', true], ['AAA-003', false]]);
  const p3 = whole[0].points.find((p) => p.id === 'AAA-003')!;
  assert.deepEqual({ id: p3.id, x: p3.x, lo: p3.lo, hi: p3.hi, official: p3.official, forecast: p3.forecast }, { id: 'AAA-003', x: 2025, lo: 300, hi: 400, official: false, forecast: false });
  assert.ok(whole[0].points.filter((p) => p.forecast).every((p) => [2027, 2030].includes(p.x)));
  assert.ok(new Set(whole[0].points.map((p) => p.family)).size >= 2, 'several indicators on one chart');
  // one year only: nothing
  assert.equal(chartsOf(g.filter((x) => x.row.region === 'Zone A'), OFFICIAL).length, 0);
});

test('a country without statements: one line while the layer is on; none when it is off', () => {
  const v = { ...view, countries: { AAA: ['official', 3, 2, 1], BBB: ['not_found', 0, 0, 0], CCC: ['not_checked', 0, 0, 0] } } as unknown as TableView;
  assert.deepEqual(blockState(v, 'AAA', false), { kind: 'statements' });
  assert.deepEqual(blockState(v, 'AAA', true), { kind: 'statements' });
  assert.deepEqual(blockState(v, 'BBB', true), { kind: 'line', text: view.texts.card_not_found });
  assert.deepEqual(blockState(v, 'CCC', true), { kind: 'line', text: view.texts.card_not_checked });
  assert.equal(blockState(v, 'BBB', false), null);
  assert.equal(blockState(v, 'CCC', false), null);
  assert.equal(blockState(v, 'ZZZ', true), null);
});

test('a statement: as written, the quote in its own language and never altered, the link as published', () => {
  const row = m({ value_as_written: '1,5 GW', phrase: 'Der Satz "so"', url: 'https://example.org/a%20b?x=%C3%A4', doc_title: 'Titel', power_basis: 'grid', origin_key: 'Org', publisher: 'Other', attributed_to: 'Wer', copies_seen: '1', note_en: 'A note' });
  const html = renderToStaticMarkup(createElement(Statement, { view, s: row, first: true, cite: 'C', showLang: true }));
  assert.match(html, /1,5 GW/);
  assert.match(html, /<blockquote lang="de"[^>]*>“Der Satz &quot;so&quot;”<\/blockquote>/);
  assert.match(html, /Quoted in the language of the document\./);
  assert.match(html, /href="https:\/\/example\.org\/a%20b\?x=%C3%A4" target="_blank" rel="noopener noreferrer"/);
  assert.match(html, /Basis: Grid capacity/);
  assert.match(html, /Published by: <bdi>Other<\/bdi>/);
  assert.match(html, /Attributed to: <bdi>Wer<\/bdi>/);
  assert.match(html, /Also reported in one other document\./);
  assert.match(html, /Note: A note/);
  // unspecified basis: the sentence; the language line only when asked
  const h2 = renderToStaticMarkup(createElement(Statement, { view, s: m({}), first: false, cite: 'C', showLang: false }));
  assert.match(h2, /The source does not say whether this is IT load, site power or grid capacity\./);
  assert.doesNotMatch(h2, /Quoted in the language/);
});

test('the CSV of a country keeps the rows as they are; the citation fills version, DOI and key', () => {
  const text = 'mention_id,iso3,phrase\nAAA-001,AAA,"a, ""b"""\nBBB-001,BBB,x\nAAA-002,AAA,y\n';
  const out = countryCsv(text, 'AAA', 'C', ['S'])!;
  assert.equal(out, '# Cite: C\n# Source: S\nmention_id,iso3,phrase\nAAA-001,AAA,"a, ""b"""\nAAA-002,AAA,y\n');
  assert.equal(citeText('Rec {version}, {record_key}. {doi_url}', { version: '1.2.3', doi: '10.5281/zenodo.9', record_key: 'AAA-001' }), 'Rec 1.2.3, AAA-001. https://doi.org/10.5281/zenodo.9');
  assert.equal(citeText('X {version} {doi_url}', { version: '1', doi: null }), 'X 1');
  assert.deepEqual(parseTable('a,b\n1,"x,y"\n'), [{ a: '1', b: 'x,y' }]);
  assert.deepEqual(splitTemplate('a {x} b'), ['a ', { key: 'x' }, ' b']);
  assert.equal(formatValue('67000'), '67,000');
  assert.equal(formatValue('1.2000000001'), '1.2');
});

test('a phrase written from right to left gets its direction; the title and the names are isolated', () => {
  assert.equal(textDir('ar'), 'rtl');
  assert.equal(textDir('he'), 'rtl');
  assert.equal(textDir('zh'), undefined);
  assert.equal(textDir(''), undefined);
  assert.equal(textDir(undefined), undefined);
  const render = (o: Partial<Row>) => renderToStaticMarkup(createElement(Statement, { view, s: m(o), first: true, cite: 'C', showLang: false }));
  const ar = render({ language: 'ar', phrase: '\u0642\u062f\u0631\u0629', doc_title: '\u062a\u0642\u0631\u064a\u0631', publisher: '\u0648\u0643\u0627\u0644\u0629', attributed_to: '\u0648\u0632\u064a\u0631' });
  assert.match(ar, /<blockquote lang="ar" dir="rtl"/);
  assert.match(ar, /dir="auto">\u062a\u0642\u0631\u064a\u0631<\/a>/);
  assert.match(ar, /<bdi>\u0648\u0643\u0627\u0644\u0629<\/bdi>/);
  assert.match(ar, /<bdi>\u0648\u0632\u064a\u0631<\/bdi>/);
  assert.doesNotMatch(render({ language: 'zh' }), /dir="rtl"/);
});

test('copy links: http and https only, the domain as the text, a repeated domain is numbered', () => {
  assert.deepEqual(copyLinks('https://www.example.com/a; http://example.org/b;ftp://x.example/c;javascript:alert(1); https://example.com/d ;'), [
    { href: 'https://www.example.com/a', text: 'example.com' },
    { href: 'http://example.org/b', text: 'example.org' },
    { href: 'https://example.com/d', text: 'example.com (2)' },
  ]);
  assert.deepEqual(copyLinks(''), []);
  assert.deepEqual(copyLinks(undefined), []);
});

test('other documents: links when the table has addresses, the former line when it has none', () => {
  const render = (o: Partial<Row>) => renderToStaticMarkup(createElement(Statement, { view, s: m(o), first: true, cite: 'C', showLang: false }));
  const all = render({ copies_seen: '2', copy_urls: 'https://a.example/1;https://b.example/2' });
  assert.match(all, /Also reported in:/);
  assert.match(all, /<a href="https:\/\/a\.example\/1" target="_blank" rel="noopener noreferrer">a\.example<\/a>, <a href="https:\/\/b\.example\/2"/);
  assert.doesNotMatch(all, /other documents/);
  assert.match(render({ copies_seen: '7', copy_urls: 'https://a.example/1' }), /Also reported in 7 other documents, among them:/);
  // no column (the first release), an empty cell, or nothing that can be a link
  for (const copy_urls of [undefined, '', 'not an address']) {
    const html = render({ copies_seen: '3', copy_urls } as Partial<Row>);
    assert.match(html, /Also reported in 3 other documents\./, String(copy_urls));
    assert.doesNotMatch(html, /Also reported in:|among them/);
  }
  assert.doesNotMatch(render({ copies_seen: '0', copy_urls: '' }), /Also reported/);
});

test('the note on the AI reviewer: once in a card, under the first statement read by the reviewer', () => {
  const rows = [
    m({ period_year: '2025', verification: 'not_sampled' }),
    m({ period_year: '2024', verification: 'reviewed' }),
    m({ period_year: '2023', verification: 'reviewed' }),
  ];
  const sums = rows.map((r) => s({ period_year: r.period_year, min_ids: r.mention_id, max_ids: r.mention_id }));
  const html = renderToStaticMarkup(createElement(Body, { view, iso3: 'AAA', data: { summary: sums, mentions: rows, mentionsText: '' } }));
  assert.equal((html.match(/It is not an independent re-check\./g) ?? []).length, 1);
  const at = html.indexOf('It is not an independent re-check.');
  assert.ok(at > html.indexOf(`id="${rows[1].mention_id}"`) && at < html.indexOf(`id="${rows[2].mention_id}"`));
});
