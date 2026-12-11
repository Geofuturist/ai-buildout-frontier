// Territory card, "not yet indexed" (SPEC_BND_boundaries_v0_4_0 s10 item 3, s11 item 2; RES_texts_BND_v0_4_0 s10).
// Synthetic data only: no real layer, country or unit is named. The strings checked are the ones of content/site.json.
//
// Run from the repository root (after npm ci):  node tests/run.cjs tests/not-indexed.test.ts
// run.cjs only registers the project's own TypeScript for .ts/.tsx and the '@/' alias; nothing is downloaded.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { SetBlock } from '../components/map/UnitIndex';
import type { SetData } from '../components/map/UnitIndex';
import type { IndexSource } from '../lib/data';
import { fillTemplate, indexState } from '../lib/indexCard';

const site = JSON.parse(readFileSync(join(__dirname, '..', 'content', 'site.json'), 'utf8'));
const realTexts = site.index_card.texts as Record<string, any>;

const ZERO = 'ZERO-LINE-OF-LAYER-A';
const texts = { ...realTexts, card_zero: { layer_a: ZERO, layer_b: ZERO } };

/** Two synthetic layers; the country AAA is laid out by the index at the levels given */
function makeIndex(levels: { adm1: boolean; adm2: boolean } | undefined): { index: IndexSource; set: IndexSource['sets'][number] } {
  const set = {
    id: 'set_x',
    index_id: 'set_x',
    dataset: 'ds',
    version: '9.9.9',
    index_version: '9.9.9',
    license: null,
    license_name: 'Test license',
    country_url: 'https://example.invalid/{iso3}.csv.gz',
    adm0_other_url: 'https://example.invalid/adm0_other.csv.gz',
    meta: {
      aggregations: { items: { layer_id: 'layer_a', count: 'records' } },
      layers: { layer_a: 1, layer_b: 1 },
      levels_by_country: levels ? { AAA: levels } : {},
      countries: ['AAA'],
      index_version: '9.9.9',
    },
  } as IndexSource['sets'][number];
  const index: IndexSource = {
    sets: [set],
    card: {
      title: 'Independent data',
      layer_titles: { layer_a: 'Layer A', layer_b: 'Layer B' },
      title_fields: ['name'],
      detail_fields: [],
      list_max: 50,
      layer_colors: { layer_a: '#123456', layer_b: '#654321' },
      texts,
    },
  };
  return { index, set };
}

const NONE: SetData = { id: 'set_x', header: '', rows: [], cut: { header: '', rows: [], eol: '\n' }, other: [] };

/** a unit that has one record in layer A */
function withRecord(unitCol: 'adm1' | 'adm2'): SetData {
  const header = `record_id,layer_id,name,adm0,${unitCol}`;
  const raw = ['r1,layer_a,Site 1,AAA,AAA-1-01'];
  return { id: 'set_x', header, rows: [{ record_id: 'r1', layer_id: 'layer_a', name: 'Site 1', adm0: 'AAA', [unitCol]: 'AAA-1-01' }], cut: { header, rows: raw, eol: '\n' }, other: [] };
}

function render(levels: { adm1: boolean; adm2: boolean } | undefined, unit: { unit_id: string; name: string; level: number }, d: SetData, parentName?: string): string {
  const { index, set } = makeIndex(levels);
  return renderToStaticMarkup(createElement(SetBlock, { index, set, d, iso3: 'AAA', unit, countryName: 'Country A', parentName }));
}

const NOT_INDEXED_SHORT = realTexts.card_not_indexed_short as string;
const unit1 = { unit_id: 'AAA-1-01', name: 'Unit One', level: 1 };
const unit2 = { unit_id: 'AAA-2-0001', name: 'Unit Two', level: 2 };

test('indexState: only an explicit false below the country is "not indexed"', () => {
  assert.deepEqual(indexState({ adm1: false, adm2: false }, 1), { indexed: false, parent: 0 });
  assert.deepEqual(indexState({ adm1: true, adm2: false }, 1), { indexed: true });
  assert.deepEqual(indexState({ adm1: true, adm2: true }, 1), { indexed: true });
  assert.deepEqual(indexState({ adm1: true, adm2: false }, 2), { indexed: false, parent: 1 });
  assert.deepEqual(indexState({ adm1: false, adm2: false }, 2), { indexed: false, parent: 0 });
  assert.deepEqual(indexState({ adm1: true, adm2: true }, 2), { indexed: true });
  // the country is always laid out; a country the index does not list has no records at all
  assert.deepEqual(indexState({ adm1: false, adm2: false }, 0), { indexed: true });
  assert.deepEqual(indexState(undefined, 1), { indexed: true });
  assert.deepEqual(indexState(undefined, 2), { indexed: true });
});

test('level not laid out (false): card_not_indexed and the short form, no "0", no card_zero', () => {
  const html = render({ adm1: false, adm2: false }, unit1, NONE);
  const line = fillTemplate(realTexts.card_not_indexed, { parent: 'Country A' });
  assert.ok(line.includes('Country A') && !line.includes('{parent}'));
  assert.ok(html.includes(line), 'full line with the country as {parent}');
  assert.equal(html.split(NOT_INDEXED_SHORT).length - 1, 2, 'short form where the number stands, once per layer');
  assert.ok(!html.includes(ZERO), 'no card_zero');
  assert.ok(!/>0</.test(html), 'no "0" where the number stands');
});

test('level laid out (true) and no rows: still "0" and card_zero', () => {
  const html = render({ adm1: true, adm2: false }, unit1, NONE);
  assert.ok(/>0</.test(html), '"0" where the number stands');
  assert.equal(html.split(ZERO).length - 1, 2, 'card_zero of both layers');
  assert.ok(!html.includes(NOT_INDEXED_SHORT));
  assert.ok(!html.includes('Not yet in the territory index'));
});

test('level laid out and rows present: the count and the records, no "not indexed"', () => {
  const html = render({ adm1: true, adm2: false }, unit1, withRecord('adm1'));
  assert.ok(/>1</.test(html), 'count 1');
  assert.ok(html.includes('Site 1'));
  assert.ok(!html.includes(NOT_INDEXED_SHORT));
});

test('the country itself is never "not indexed", whatever its levels', () => {
  const html = render({ adm1: false, adm2: false }, { unit_id: 'AAA', name: 'Country A', level: 0 }, NONE);
  assert.ok(/>0</.test(html));
  assert.ok(html.includes(ZERO));
  assert.ok(!html.includes(NOT_INDEXED_SHORT));
});

test('country missing from levels_by_country: unchanged ("0" and card_zero)', () => {
  const html = render(undefined, unit1, NONE);
  assert.ok(/>0</.test(html));
  assert.ok(html.includes(ZERO));
  assert.ok(!html.includes(NOT_INDEXED_SHORT));
});

test('second level not laid out under a laid-out first level: {parent} is the first-level unit', () => {
  const html = render({ adm1: true, adm2: false }, unit2, NONE, 'Unit One');
  assert.ok(html.includes(fillTemplate(realTexts.card_not_indexed, { parent: 'Unit One' })));
  assert.ok(!html.includes(ZERO));
  // neither level laid out: {parent} is the country
  const html2 = render({ adm1: false, adm2: false }, unit2, NONE, 'Unit One');
  assert.ok(html2.includes(fillTemplate(realTexts.card_not_indexed, { parent: 'Country A' })));
});
