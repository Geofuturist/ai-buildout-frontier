// The site for boundaries 0.4.0 and 0.5.0 (SPEC_WEB_BND_v0_5_0 s4 item 2). Synthetic data: no real layer, country or unit
// is named; the strings checked are the ones of content/site.json.
//
// Run from the repository root:  node tests/run.cjs tests/boundaries-050.test.ts
//
// The control number of SPEC s2.3 is checked on the real tables when they are there: boundaries/unit_changes_v050.csv
// (or the folder named by ABF_BND_TABLES) and data/abf-index/v0.2.0; otherwise that test is skipped.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import UnitNotes from '../components/map/UnitNotes';
import { SetBlock } from '../components/map/UnitIndex';
import type { SetData } from '../components/map/UnitIndex';
import { borderLayers, isBasemapLost } from '../lib/borders';
import { splitFields } from '../lib/csv';
import type { IndexSource } from '../lib/data';
import { fillTemplate, indexState } from '../lib/indexCard';
import { boundaryFacts, missingLevelKey } from '../lib/unitNotes';
import type { BoundaryFacts, UnitNotesData } from '../lib/unitNotes';

// the module is plain ESM: loaded with import() so the TypeScript transform leaves it alone
const load = new Function('p', 'return import(p)') as (p: string) => Promise<any>;
const rules = () => load(join(__dirname, '..', 'scripts', 'web', 'unit-notes.mjs'));
const site = JSON.parse(readFileSync(join(__dirname, '..', 'content', 'site.json'), 'utf8'));
const tx = site.index_card.texts as Record<string, any>;
/** as React writes a string into the page */
const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#x27;');

const row = (unit_id: string, change: string, area_diff_pct = '') => ({ unit_id, change, area_diff_pct });
const CHANGES = [
  {
    version: '0.5.0',
    rows: [
      row('AAA-1-NEW', 'added'),
      row('AAA-1-MOVED', 'territory_changed', '45.7'),
      row('AAA-1-BIG', 'source_changed', '10.0'),
      row('AAA-1-SMALL', 'source_changed', '9.9'),
      row('AAA-1-NOAREA', 'source_changed'),
      row('AAA-1-GONE', 'removed'),
      row('AAA-1-NAME', 'renamed'),
      row('BBB-1-NEW', 'added'),
      row('CCC-1-NEW', 'added'),
    ],
  },
];
// AAA is split by the index, BBB is not, CCC has no records at all
const LEVELS = { AAA: { adm1: true, adm2: false }, BBB: { adm1: false, adm2: false } };

test('units the index does not lay out: the rule of s2.3', async () => {
  const { notSplitUnits, changesVersion, versionParts } = await rules();
  assert.equal(changesVersion('unit_changes_v050.csv'), '0.5.0');
  assert.equal(changesVersion('units.csv'), null);
  assert.deepEqual(versionParts('abf-boundaries-v0.3.0'), [0, 3, 0]);
  assert.deepEqual(notSplitUnits(CHANGES, 'abf-boundaries-v0.3.0', LEVELS, 10), ['AAA-1-BIG', 'AAA-1-MOVED', 'AAA-1-NEW']);
  // built on that version or a later one: nothing is newer
  assert.deepEqual(notSplitUnits(CHANGES, 'abf-boundaries-v0.5.0', LEVELS, 10), []);
  assert.deepEqual(notSplitUnits(CHANGES, 'abf-boundaries-v0.6.0', LEVELS, 10), []);
  assert.deepEqual(notSplitUnits(CHANGES, null, LEVELS, 10), []);
  assert.deepEqual(notSplitUnits([], 'abf-boundaries-v0.3.0', LEVELS, 10), []);
});

test('indexState: a listed unit is not indexed although its level is', () => {
  const levels = { adm1: true, adm2: false };
  assert.deepEqual(indexState(levels, 1, 'AAA-1-NEW', ['AAA-1-NEW']), { indexed: false, parent: 0 });
  assert.deepEqual(indexState(levels, 1, 'AAA-1-OLD', ['AAA-1-NEW']), { indexed: true });
  assert.deepEqual(indexState(levels, 0, 'AAA', ['AAA-1-NEW']), { indexed: true });
  assert.deepEqual(indexState(undefined, 1, 'AAA-1-NEW', ['AAA-1-NEW']), { indexed: true });
});

test('the word of a level: level_name_en, else unit_type_en', async () => {
  const { unitWordsOf } = await rules();
  assert.deepEqual(unitWordsOf([{ iso3: 'AAA', level: 'ADM1', level_name_en: 'municipality', unit_type_en: 'municipality / state city' }]), { AAA: { ADM1: 'municipality' } });
  // a registry without the column
  assert.deepEqual(unitWordsOf([{ iso3: 'AAA', level: 'ADM1', unit_type_en: 'state' }]), { AAA: { ADM1: 'state' } });
});

const UNITS = [
  { iso3: 'AAA', level: 'ADM0' },
  { iso3: 'AAA', level: 'ADM1' },
  { iso3: 'BBB', level: 'ADM0' },
  { iso3: 'DDD', level: 'ADM0' },
];

test('why there is no first level: only for countries without units, links by source_en or site name', async () => {
  const { boundaryLevels, noFirstLevel } = await rules();
  const levels = boundaryLevels(UNITS);
  assert.deepEqual(levels, { AAA: [1] });
  const got = noFirstLevel(
    [
      { iso3: 'AAA', reason_en: '', source_en: '', source_url: '' },
      { iso3: 'BBB', reason_en: 'Reason B.', source_en: 'First title; Second title', source_url: 'https://www.one.example/a;https://two.example/b' },
      { iso3: 'DDD', reason_en: 'Reason D.', source_en: 'A title; with a semicolon', source_url: 'https://one.example/a' },
      { iso3: 'EEE', reason_en: 'Reason E.', source_en: 'Only one title', source_url: 'https://www.one.example/a;https://two.example/b' },
    ],
    levels,
  );
  assert.deepEqual(Object.keys(got), ['BBB', 'DDD', 'EEE']);
  assert.deepEqual(got.BBB.links, [{ href: 'https://www.one.example/a', text: 'First title' }, { href: 'https://two.example/b', text: 'Second title' }]);
  assert.deepEqual(got.DDD.links, [{ href: 'https://one.example/a', text: 'A title; with a semicolon' }]);
  assert.deepEqual(got.EEE.links.map((l: any) => l.text), ['one.example', 'two.example']);
  // a release without the table
  assert.deepEqual(noFirstLevel([], levels), {});
});

const area = (ids: string, label: string, extent: string | undefined, control: string, claim: string) => ({
  frame_unit_ids: ids, label, ...(extent === undefined ? {} : { extent }), controlled_by: '', source_control: control, source_claim: claim,
});

async function notes(extra: Partial<UnitNotesData> = {}): Promise<UnitNotesData> {
  const { contestedAreas } = await rules();
  return {
    levels: { AAA: [1] },
    no_adm1: { BBB: { reason: 'Reason B.', links: [{ href: 'https://one.example/a', text: 'First title' }] } },
    contested: contestedAreas([
      area('AAA-1-01;AAA-1-02', 'Label whole', 'whole', 'http://www.one.example/x;https://two.example/y;https://three.example/z', 'https://four.example/c'),
      area('AAA-1-02', 'Label part', 'part', 'https://one.example/x', 'https://one.example/x'),
      area('BBB', 'Label country', 'whole', 'https://one.example/x', 'javascript:alert(1)'),
    ]),
    texts: tx,
    ...extra,
  };
}
const card = (n: UnitNotesData, unit_id: string, level: number) =>
  renderToStaticMarkup(createElement(UnitNotes, { notes: n, unit: { unit_id, name: 'x', level }, iso3: unit_id.slice(0, 3), countryName: 'Country X' }));

test('contested areas: by named unit only; a table without extent is all "whole"', async () => {
  const { contestedAreas } = await rules();
  const old = contestedAreas([area('AAA-1-01', 'Old row', undefined, 'https://one.example/x', 'https://two.example/y')]);
  assert.equal(old.rows[0].extent, 'whole');
  assert.deepEqual(contestedAreas([]), { rows: [], by_unit: {} });
  const n = await notes();
  assert.deepEqual(Object.keys(n.contested.by_unit).sort(), ['AAA-1-01', 'AAA-1-02', 'BBB']);
  assert.deepEqual(n.contested.by_unit['AAA-1-02'], [0, 1]);
  assert.deepEqual(n.contested.rows[0].control.map((l) => l.text), ['one.example', 'two.example', 'three.example']);
  assert.deepEqual(n.contested.rows[2].claim, []);
});

test('links of one cell with the same site name are numbered', async () => {
  const { contestedAreas } = await rules();
  const got = contestedAreas([area('AAA-1-01', 'Label', 'whole', 'https://one.example/a;https://two.example/b;https://www.one.example/c', 'https://one.example/d')]);
  assert.deepEqual(got.rows[0].control.map((l: any) => l.text), ['one.example (1)', 'two.example', 'one.example (2)']);
  // numbers are counted within one cell
  assert.deepEqual(got.rows[0].claim.map((l: any) => l.text), ['one.example']);
});

test('card: the line of a contested unit, whole, part and two rows', async () => {
  const n = await notes();
  const one = card(n, 'AAA-1-01', 1);
  assert.ok(one.includes(esc(fillTemplate(tx.card_contested, { label: 'Label whole' }))));
  assert.ok(!one.includes('Label part'));
  assert.ok(one.includes('href="https://two.example/y"'));
  assert.ok(one.includes('The boundaries do not express a position of the project.'));
  assert.ok(!one.includes('{source_'));
  const two = card(n, 'AAA-1-02', 1);
  assert.ok(two.includes(esc(fillTemplate(tx.card_contested, { label: 'Label whole' }))));
  assert.ok(two.includes(esc(fillTemplate(tx.card_contested_part, { label: 'Label part' }))));
  // not carried to the country or to another unit
  assert.equal(card(n, 'AAA', 0), '');
  assert.equal(card(n, 'AAA-1-03', 1), '');
});

test('card of a country without a first level: contested line first, then the reason; no records are needed', async () => {
  const html = card(await notes(), 'BBB', 0);
  const first = html.indexOf('Label country');
  const second = html.indexOf(esc(fillTemplate(tx.card_no_adm1, { country: 'Country X' })));
  assert.ok(first >= 0 && second > first);
  assert.ok(html.includes('Reason B.') && html.includes(tx.card_no_adm1_source) && html.includes('>First title</bdi>'));
});

test('a country name that ends with a period does not double it', async () => {
  const n = await notes({ contested: { rows: [], by_unit: {} } });
  const html = renderToStaticMarkup(createElement(UnitNotes, { notes: n, unit: { unit_id: 'BBB', name: 'x', level: 0 }, iso3: 'BBB', countryName: 'Example Is.' }));
  assert.ok(html.includes('Example Is.') && !html.includes('Example Is..'));
});

test('a release without the tables: the card says nothing new', async () => {
  const n = await notes({ no_adm1: {}, contested: { rows: [], by_unit: {} } });
  assert.equal(card(n, 'BBB', 0), '');
});

test('the line about a missing level follows the boundaries, not the index', () => {
  const no = { adm1: false, adm2: false };
  const yes = { adm1: true, adm2: true };
  const b = (adm1: boolean, reason = false, adm2 = false): BoundaryFacts => ({ adm1, adm2, reason });
  assert.equal(missingLevelKey(0, no, b(true)), 'card_adm1_not_indexed');
  assert.equal(missingLevelKey(0, yes, b(true)), null);
  assert.equal(missingLevelKey(0, no, b(false, true)), null);
  assert.equal(missingLevelKey(0, no, b(false, false)), 'card_level_missing_adm1');
  assert.equal(missingLevelKey(0, no, null), 'card_level_missing_adm1');
  assert.equal(missingLevelKey(1, no, b(true, false, true)), null);
  assert.equal(missingLevelKey(1, no, b(true)), 'card_level_missing_adm2');
  assert.equal(missingLevelKey(2, no, b(true)), null);
  assert.equal(boundaryFacts(undefined, 'AAA'), null);
  assert.deepEqual(boundaryFacts({ levels: { AAA: [1, 2] }, no_adm1: {}, contested: { rows: [], by_unit: {} }, texts: {} }, 'AAA'), { adm1: true, adm2: true, reason: false });
});

/** one layer of an index; AAA is split at the first level and one unit of it is not yet indexed */
function plate(unit: { unit_id: string; name: string; level: number }, adm1: boolean, boundary: BoundaryFacts): string {
  const set = {
    id: 'set_x', index_id: 'set_x', dataset: 'ds', version: '9.9.9', index_version: '9.9.9', license: null, license_name: 'Test',
    country_url: 'https://example.invalid/{iso3}.csv.gz', adm0_other_url: 'https://example.invalid/other.csv.gz',
    meta: {
      aggregations: { items: { layer_id: 'layer_a', count: 'records' } }, layers: { layer_a: 1 },
      levels_by_country: { AAA: { adm1, adm2: false } }, countries: ['AAA'], index_version: '9.9.9', not_split: ['AAA-1-NEW'],
    },
  } as IndexSource['sets'][number];
  const index = { sets: [set], card: { title: 't', layer_titles: {}, title_fields: ['name'], detail_fields: [], list_max: 5, layer_colors: {}, texts: tx } } as IndexSource;
  const d: SetData = {
    id: 'set_x', header: 'record_id,layer_id', rows: [{ record_id: 'r1', layer_id: 'layer_a' }], cut: { header: 'record_id,layer_id', rows: ['r1,layer_a'], eol: '\n' },
    // a record the source lists elsewhere and whose point lies in the unit of the old division
    other: [{ adm0_basis: 'field', adm0: 'ZZZ', adm0_other: 'AAA', adm1_point: unit.unit_id }],
  };
  return renderToStaticMarkup(createElement(SetBlock, { index, set, d, iso3: 'AAA', unit, countryName: 'Country A', boundary }));
}

test('plate of a unit that is not yet indexed: the short form and the line, no numbers of the old division', () => {
  const facts = { adm1: true, adm2: false, reason: false };
  const html = plate({ unit_id: 'AAA-1-NEW', name: 'New', level: 1 }, true, facts);
  assert.ok(html.includes(esc(fillTemplate(tx.card_not_indexed, { parent: 'Country A' }))));
  assert.ok(html.includes(tx.card_not_indexed_short));
  assert.ok(!html.includes(esc(fillTemplate(tx.card_other_country_here, { n: '1' }))));
  const old = plate({ unit_id: 'AAA-1-OLD', name: 'Old', level: 1 }, true, facts);
  assert.ok(!old.includes(tx.card_not_indexed_short));
  assert.ok(old.includes(esc(fillTemplate(tx.card_other_country_here, { n: '1' }))));
});

test('plate of a country that has units the index did not split', () => {
  const html = plate({ unit_id: 'AAA', name: 'Country A', level: 0 }, false, { adm1: true, adm2: false, reason: false });
  assert.ok(html.includes(esc(fillTemplate(tx.card_adm1_not_indexed, { country: 'Country A' }))));
  assert.ok(!html.includes(esc(fillTemplate(tx.card_level_missing_adm1, { country: 'Country A' }))));
});

test('borders: outlines without a layer of lines; lines with it; outlines again without the basemap', () => {
  assert.deepEqual(borderLayers(0, false, false).map((l) => [l.id, l.from, l.visibility]), [['adm0-lines', 'units', undefined]]);
  assert.equal(borderLayers(1, false, true)[0].minzoom, 3);
  const lines = borderLayers(0, true, false);
  assert.deepEqual(lines.map((l) => [l.id, l.from, l.visibility]), [['adm0-lines', 'lines', 'visible'], ['adm0-lines-disputed', 'lines', 'visible'], ['adm0-outline', 'units', 'none']]);
  assert.ok(lines[1].paint['line-dasharray'] && !lines[0].paint['line-dasharray']);
  assert.deepEqual(borderLayers(1, true, true).map((l) => l.visibility), ['none', 'none', 'visible']);
  const own = new Set(['boundaries', 'layer_a']);
  assert.equal(isBasemapLost({ sourceId: 'basemap' }, own), true);
  assert.equal(isBasemapLost({ sourceId: 'basemap', tile: {} }, own), false);
  assert.equal(isBasemapLost({ sourceId: 'boundaries' }, own), false);
  assert.equal(isBasemapLost({ sourceId: 'layer_a' }, own), false);
  assert.equal(isBasemapLost({}, own), false);
});

const ROOT = join(__dirname, '..');
const TABLES = process.env.ABF_BND_TABLES || join(ROOT, 'boundaries');
const CHANGED = join(TABLES, 'unit_changes_v050.csv');
const INDEX_META = join(ROOT, 'data', 'abf-index', 'v0.2.0', 'index');

test('control number of s2.3: 45 units on index 0.2.0 and boundaries 0.5.0', { skip: !(existsSync(CHANGED) && existsSync(INDEX_META)) }, async () => {
  const { notSplitUnits } = await rules();
  const [head, ...lines] = readFileSync(CHANGED, 'utf8').replace(/^﻿/, '').split(/\r?\n/).filter(Boolean);
  const cols = splitFields(head);
  const rows = lines.map((l) => Object.fromEntries(splitFields(l).map((v, i) => [cols[i], v])));
  for (const set of ['abf-dc', 'abf-energy']) {
    const meta = JSON.parse(readFileSync(join(INDEX_META, set, 'meta.json'), 'utf8'));
    const got: string[] = notSplitUnits([{ version: '0.5.0', rows }], meta.boundary_release, meta.levels_by_country, site.index_card.changed_area_pct);
    const by: Record<string, number> = {};
    for (const u of got) by[u.slice(0, 3)] = (by[u.slice(0, 3)] ?? 0) + 1;
    assert.equal(got.length, 45, set);
    assert.deepEqual(by, { AGO: 8, COG: 11, DNK: 1, GIN: 8, SSD: 8, TLS: 9 });
    for (const u of ['DNK-1-XOS', 'AGO-1-LUA', 'GIN-1-C']) assert.ok(got.includes(u), u);
    for (const u of ['AGO-1-BGU', 'COG-1-2', 'GIN-1-L']) assert.ok(!got.includes(u), u);
  }
});
