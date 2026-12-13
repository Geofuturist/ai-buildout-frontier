// Checks of a dataset of kind table at build time (scripts/web/table-manifest.mjs; SPEC_WEB_DCPOWER r2 2, 9). Synthetic data:
// a manifest with three tables is made in memory and the readers are handed in, so nothing is read from a network or a disk.
// The strings and the table_views entry are the ones of content/site.json.
//
// Run from the repository root:  node tests/run.cjs tests/table-fetch.test.ts
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';

// the module is plain ESM: loaded with import() so the TypeScript transform leaves it alone
const load = new Function('p', 'return import(p)') as (p: string) => Promise<any>;
const sha = (b: Buffer | string) => createHash('sha256').update(b).digest('hex');
const site = JSON.parse(readFileSync(join(__dirname, '..', 'content', 'site.json'), 'utf8'));
const view0 = Object.values(site.table_views)[0] as any;
const NAME = 'abf-synth';

function csv(head: string[], rows: string[][]): string {
  const q = (v: string) => (/[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v);
  return [head.join(','), ...rows.map((r) => r.map(q).join(','))].join('\n') + '\n';
}
const colsOf = (id: string): string[] => view0.columns[id];
const fill = (id: string, o: Record<string, string>) => colsOf(id).map((c) => o[c] ?? '');

interface Opts { badCategory?: boolean; extraIso?: boolean; noSha?: boolean; tamper?: boolean; badId?: boolean; dropColumn?: string; badLabel?: boolean; doi?: string; n?: number }

/** An in-memory bucket and the manifest of a set of three tables: AAA with statements, BBB checked without a figure, CCC not checked */
function make(o: Opts = {}) {
  const mentions = [
    fill('mentions', { mention_id: 'AAA-001', iso3: 'AAA', geo_scope: 'country', dc_scope: 'all_dc', quantity: 'operating_capacity', power_basis: 'it', dimension: 'power', publisher_type: 'regulator', origin_type: 'regulator', verification: 'confirmed', row_origin: 'collection', value_low_std: '10', value_high_std: '10', unit_std: 'MW' }),
    fill('mentions', { mention_id: 'AAA-002', iso3: 'AAA', geo_scope: 'country', dc_scope: o.badLabel ? 'new_scope' : 'all_dc', quantity: 'operating_capacity', power_basis: 'grid', dimension: 'power', publisher_type: 'news', origin_type: 'news', verification: 'confirmed', row_origin: 'collection', value_low_std: '20', value_high_std: '20', unit_std: 'MW' }),
  ];
  const summary = [fill('country_summary', { iso3: 'AAA', geo_scope: 'country', dc_scope: 'all_dc', quantity: 'operating_capacity', dimension: 'power', n_mentions: '2', value_min: '10', value_max: '20', min_ids: 'AAA-001', max_ids: o.badId ? 'AAA-009' : 'AAA-002', unit_std: 'MW', status: 'found' })];
  const layer = [
    fill('country_layer', { iso3: 'AAA', source_category: o.badCategory ? 'mystery' : view0.categories[0], n_mentions: '2', n_origins: '2', n_official: '1' }),
    fill('country_layer', { iso3: 'BBB', source_category: 'not_found', n_mentions: '0', n_origins: '0', n_official: '0' }),
    fill('country_layer', { iso3: 'CCC', source_category: 'not_checked', n_mentions: '0', n_origins: '0', n_official: '0' }),
    ...(o.extraIso ? [fill('country_layer', { iso3: 'ZZZ', source_category: 'not_checked' })] : []),
  ];
  let head = (id: string) => colsOf(id).filter((c) => c !== o.dropColumn);
  const drop = (id: string, rows: string[][]) => rows.map((r) => r.filter((_, i) => colsOf(id)[i] !== o.dropColumn));
  const text = {
    mentions: csv(head('mentions'), drop('mentions', mentions)),
    country_summary: csv(head('country_summary'), drop('country_summary', summary)),
    country_layer: csv(head('country_layer'), drop('country_layer', layer)),
  } as Record<string, string>;
  const files: Record<string, Buffer> = {};
  const base = `${NAME}/v1.0.0/`;
  const tables = Object.entries(text).map(([id, t]) => {
    const rel = `tables/${id}.csv`;
    files[base + rel] = Buffer.from(o.tamper && id === 'mentions' ? t + '# changed\n' : t);
    return { table_id: id, rows: t.trim().split('\n').length - 1, files: { csv: { path: rel, bytes: Buffer.byteLength(t), ...(o.noSha && id === 'country_layer' ? {} : { sha256: sha(t) }) } } };
  });
  const meta = {
    schema_version: 'abf-meta-1.0', kind: 'table', layer_id: NAME, title: 'Synthetic table', domain: 'dc', description: 'd',
    license: { id: 'X', name: 'X', url: 'https://x', family: 'attribution', attribution_text: 'a' }, rights_note: 'note', sources: [{ source_id: 's', role: 'primary', publisher: 'p', license: { id: 'L', family: 'none_stated' } }],
    coverage: { geography: 'g', iso3: ['AAA'], n_units_frame: layer.length, n_units_covered: 1, n_records: 2, known_gaps: [] },
    release: { doi: o.doi ?? '10.5281/zenodo.1' }, citation: { text: 't', record_pattern: 'r' },
  };
  const metaBytes = Buffer.from(JSON.stringify(meta));
  files[base + 'meta.json'] = metaBytes;
  const man = { schema_version: 'abf-manifest-1.0', kind: 'table', dataset: NAME, version: '1.0.0', doi: '10.5281/zenodo.1', base_path: base, layers: [], meta: { path: 'meta.json', bytes: metaBytes.length, sha256: sha(metaBytes) }, tables };
  return { man, files };
}

async function run(o: Opts = {}, view: any = view0) {
  const { readTableSet, checkAgainstBoundaries } = await load(join(__dirname, '..', 'scripts', 'web', 'table-manifest.mjs'));
  const { man, files } = make(o);
  const problems: string[] = [];
  const fails: string[] = [];
  const deps = {
    getBytes: async (rel: string) => files[rel],
    getJson: async (rel: string) => ({ json: JSON.parse(files[rel].toString()), bytes: files[rel] }),
    sha256: sha,
    strict: (m: string) => problems.push(m),
    fail: (m: string) => fails.push(m),
    fileUrl: (b: string, p: string) => `https://data.example/${b}${p}`,
  };
  const out = await readTableSet(man, NAME, view, deps);
  const iso = ['AAA', 'BBB', 'CCC'];
  checkAgainstBoundaries(NAME, out.rows, iso, deps.strict);
  return { out, problems, fails };
}

test('a valid manifest of three tables: no problem; the map table is read, the others get a url', async () => {
  const { out, problems, fails } = await run();
  assert.deepEqual(problems, []);
  assert.deepEqual(fails, []);
  assert.deepEqual(Object.keys(out.rows).sort(), ['AAA', 'BBB', 'CCC']);
  assert.deepEqual(out.rows.AAA, [view0.categories[0], 2, 2, 1]);
  assert.match(out.files.summary.url, /tables\/country_summary\.csv$/);
  assert.match(out.files.statements.url, /tables\/mentions\.csv$/);
});

test('a table without sha256 in the manifest is a problem (stops in final)', async () => {
  const { problems } = await run({ noSha: true });
  assert.ok(problems.some((p) => /no csv for table country_layer/.test(p)), problems.join('\n'));
});

test('a file that differs from its sha256 is a problem', async () => {
  const { problems } = await run({ tamper: true });
  assert.ok(problems.some((p) => /mentions\.csv sha256 .* differs from manifest/.test(p)), problems.join('\n'));
});

test('an iso3 that is not an ADM0 unit is a problem', async () => {
  const { problems } = await run({ extraIso: true });
  assert.ok(problems.some((p) => /not in the ADM0 boundaries: ZZZ/.test(p)), problems.join('\n'));
});

test('a category outside the dictionary is a problem', async () => {
  const { problems } = await run({ badCategory: true });
  assert.ok(problems.some((p) => /category "mystery", not in the dictionary/.test(p)), problems.join('\n'));
});

test('a missing column the site reads is a problem; so is an id of min_ids / max_ids that is not a mention_id', async () => {
  const a = await run({ dropColumn: 'n_official' });
  assert.ok(a.problems.some((p) => /lacks the columns the site reads: n_official/.test(p)), a.problems.join('\n'));
  const b = await run({ badId: true });
  assert.ok(b.problems.some((p) => /max_ids names AAA-009/.test(p)), b.problems.join('\n'));
});

test('a value without a label in the dictionary of the config is reported', async () => {
  const { problems } = await run({ badLabel: true });
  assert.ok(problems.some((p) => /dc_scope has values without a label.*new_scope/.test(p)), problems.join('\n'));
});

test('the DOI of meta.json must be the one of the manifest', async () => {
  const { fails } = await run({ doi: '10.5281/zenodo.2' });
  assert.ok(fails.some((p) => /release\.doi differs from manifest DOI/.test(p)), fails.join('\n'));
});

test('a config without a text, or with a category that has no color entry, is a problem', async () => {
  const { viewProblems } = await load(join(__dirname, '..', 'scripts', 'web', 'table-manifest.mjs'));
  assert.deepEqual(viewProblems(view0), []);
  const noText = { ...view0, texts: { ...view0.texts, card_failed: '' } };
  assert.ok(viewProblems(noText).includes('texts.card_failed missing'));
  const { [view0.categories[1]]: _gone, ...colors } = view0.colors;
  assert.ok(viewProblems({ ...view0, colors }).some((p: string) => /no entry for category/.test(p)));
  assert.ok(viewProblems(undefined).includes('no table_views entry'));
});
