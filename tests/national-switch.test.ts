// The "National data" switch (SPEC_WEB_national_switch_v1 2): node tests/run.cjs tests/national-switch.test.ts
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { NO_FILL, nextFill } from '../lib/mapFill';
import type { Fill, MapFill } from '../lib/mapFill';
import { WORLD } from '../lib/layers';

// two countries with their own data (A, B), one without (C), and a fill of the whole world
const A: Fill = { key: 'a', iso3: 'AAA' };
const B: Fill = { key: 'b', iso3: 'BBB' };
const B2: Fill = { key: 'b2', iso3: 'BBB' };
const W: Fill = { key: 'w', iso3: WORLD };
const OFF: MapFill = NO_FILL;
const ON: MapFill = { national: true, fill: null, table: null };
const onA: MapFill = { national: true, fill: A, table: null };
const world: MapFill = { national: false, fill: W, table: null };
const table: MapFill = { national: false, fill: null, table: 't' };
const choose = (iso3: string, own: Fill | null, asked?: Fill | null) => ({ type: 'country', iso3, own, asked }) as const;

/** The switch and the map never disagree: one fill at most, and a fill of a country only with the switch on. */
function agree(s: MapFill) {
  assert.ok(!(s.fill && s.table), 'two fills');
  if (s.fill && s.fill.iso3 !== WORLD) assert.equal(s.national, true, 'a national fill with the switch off');
  if (s.fill?.iso3 === WORLD || s.table) assert.equal(s.national, false, 'the switch on under a world fill or a table');
}

test('the site opens with the switch off and no fill', () => {
  assert.deepEqual(OFF, { national: false, fill: null, table: null });
});

test('off: choosing a country with its own data fills nothing', () => {
  assert.equal(nextFill(OFF, choose('AAA', A)), OFF);
  assert.equal(nextFill(world, choose('AAA', A)), world);
  assert.equal(nextFill(table, choose('AAA', A)), table);
});

test('on: choosing a country with its own data turns its fill on', () => {
  assert.deepEqual(nextFill(ON, choose('AAA', A)), onA);
  assert.deepEqual(nextFill(onA, choose('BBB', B)), { national: true, fill: B, table: null });
});

test('on: another fill of the same country stays', () => {
  const s: MapFill = { national: true, fill: B2, table: null };
  assert.equal(nextFill(s, choose('BBB', B)), s);
});

test('a country without its own data leaves the fill as it is', () => {
  for (const s of [OFF, ON, onA, world, table]) assert.equal(nextFill(s, choose('CCC', null)), s);
});

test('switched on while such a country is chosen: its fill turns on at once', () => {
  assert.deepEqual(nextFill(OFF, { type: 'switch', on: true, own: A }), onA);
});

test('switched on with no country, or a country without data: on, and it waits for a country', () => {
  assert.deepEqual(nextFill(OFF, { type: 'switch', on: true, own: null }), ON);
});

test('switched on over a world fill or a table: they go off', () => {
  assert.deepEqual(nextFill(world, { type: 'switch', on: true, own: null }), ON);
  assert.deepEqual(nextFill(table, { type: 'switch', on: true, own: A }), onA);
});

test('switched off: the national fill goes off', () => {
  assert.deepEqual(nextFill(onA, { type: 'switch', on: false, own: A }), OFF);
  assert.deepEqual(nextFill(ON, { type: 'switch', on: false, own: null }), OFF);
});

test('"By areas" in the country card: the fill and the switch go on together', () => {
  for (const s of [OFF, world, table]) assert.deepEqual(nextFill(s, choose('AAA', A, A)), onA);
});

test('"By areas" switched off: the fill and the switch go off together', () => {
  assert.deepEqual(nextFill(onA, { type: 'layerOff' }), OFF);
  assert.deepEqual(nextFill(world, { type: 'layerOff' }), OFF);
});

test('a world fill or a table turns the switch off', () => {
  assert.deepEqual(nextFill(onA, { type: 'layer', fill: W }), world);
  assert.deepEqual(nextFill(onA, { type: 'table', dataset: 't' }), table);
  assert.deepEqual(nextFill(ON, { type: 'table', dataset: 't' }), table);
  assert.deepEqual(nextFill(table, { type: 'table', dataset: null }), OFF);
});

// The five callers of selectCountry differ only in what they ask for.
test('map click, search and default_country ask for nothing: the switch decides', () => {
  assert.equal(nextFill(OFF, choose('AAA', A)).fill, null);
  assert.equal(nextFill(ON, choose('AAA', A)).fill, A);
});

test('country points carry the fill that is on over; with none, the switch decides', () => {
  assert.equal(nextFill(OFF, choose('BBB', B, null)), OFF);
  assert.deepEqual(nextFill(ON, choose('BBB', B, null)).fill, B);
  assert.deepEqual(nextFill(onA, choose('BBB', B, onA.fill)), onA);
  assert.deepEqual(nextFill(world, choose('BBB', B, world.fill)), world);
  assert.equal(nextFill(table, choose('BBB', B, table.fill)), table);
});

test('the switch and the map agree after any run of changes', () => {
  const changes = [
    choose('AAA', A), choose('BBB', B), choose('CCC', null), choose('AAA', A, A), choose('BBB', B, null), choose('BBB', B, W),
    { type: 'layer', fill: W }, { type: 'layerOff' }, { type: 'table', dataset: 't' }, { type: 'table', dataset: null },
    { type: 'switch', on: true, own: A }, { type: 'switch', on: true, own: null }, { type: 'switch', on: false, own: A },
  ] as const;
  const seen = new Map<string, MapFill>([[JSON.stringify(OFF), OFF]]);
  for (const s of seen.values()) {
    for (const c of changes) {
      const n = nextFill(s, c);
      agree(n);
      const k = JSON.stringify(n);
      if (!seen.has(k)) seen.set(k, n);
    }
  }
  assert.ok(seen.size > 5);
});

test('the map has one state for its fill, changed in one place', () => {
  const src = fs.readFileSync(path.join(process.cwd(), 'components/map/MapApp.tsx'), 'utf8');
  assert.equal(src.split('setPaint(').length - 1, 1);
  assert.equal(/setIndicatorKey|setTableOn/.test(src), false);
});
