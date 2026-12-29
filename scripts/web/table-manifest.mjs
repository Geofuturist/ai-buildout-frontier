// Datasets of kind "table" (SPEC_WEB_DCPOWER r2 2): a manifest with kind "table" has no layers; it lists tables
// (tables[] = {table_id, rows, files: {csv: {path, bytes, sha256}, ...}}), a meta.json of kind "table" and, in
// content/site.json, a table_views entry named after the dataset that says which table the map reads, which column
// colors it, and the texts. Nothing here knows a dataset, table, layer or country name: they all come from the config.
// Pure: the caller hands in the readers, so the checks can be tested without a network.

/** true for a manifest of a dataset of tables (never recognised by the name of the dataset) */
export const isTableManifest = (man) => man.kind === 'table';

/** Texts the card and the legend need; a missing one stops the build in final (the site shows no empty gaps). */
export const REQUIRED_TEXTS = [
  'layer_legend_note', 'card_block_title', 'card_counts', 'card_intro', 'card_not_found', 'card_not_checked', 'card_official_filter',
  'card_group_range', 'card_group_range_forecast', 'card_group_no_year', 'card_group_single',
  'card_group_range_official', 'card_group_range_forecast_official', 'card_group_single_official', 'card_official_none',
  'card_basis_unspecified', 'card_quote_language',
  'card_field_origin', 'card_field_publisher', 'card_field_attributed', 'card_field_period', 'card_field_target_year',
  'card_field_published', 'card_field_document', 'card_field_basis', 'card_field_note',
  'card_copies_seen', 'card_copies_seen_one', 'card_copies_links', 'card_copies_links_partial', 'card_reviewed_note', 'card_show_all', 'card_download_csv', 'card_cite',
  'chart_x_year', 'chart_x_target_year', 'chart_y', 'chart_caption', 'chart_legend_indicator_title', 'chart_legend_current', 'chart_legend_forecast', 'chart_legend_shape_all', 'chart_legend_shape_ai', 'chart_legend_shape_other', 'card_failed',
];

/** Columns of mentions whose values are shown through value_labels: a value without a label is reported. */
export const LABELLED = ['dc_scope', 'quantity', 'power_basis', 'geo_scope', 'verification', 'row_origin', 'dimension', 'publisher_type', 'origin_type'];

/** CSV text -> array of objects keyed by the header. Quoted fields may hold commas, quotes and line breaks. */
export function parseCsv(text) {
  const src = text.charCodeAt(0) === 0xfeff ? text.slice(1) : text;
  const rows = [];
  let row = [];
  let cur = '';
  let q = false;
  for (let i = 0; i < src.length; i++) {
    const c = src[i];
    if (q) {
      if (c === '"') {
        if (src[i + 1] === '"') { cur += '"'; i++; } else q = false;
      } else cur += c;
    } else if (c === '"') q = true;
    else if (c === ',') { row.push(cur); cur = ''; }
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && src[i + 1] === '\n') i++;
      row.push(cur);
      if (row.length > 1 || row[0] !== '') rows.push(row);
      row = [];
      cur = '';
    } else cur += c;
  }
  if (cur !== '' || row.length) { row.push(cur); rows.push(row); }
  const head = rows.shift() || [];
  return { head, rows: rows.map((r) => Object.fromEntries(head.map((h, i) => [h, r[i] ?? '']))) };
}

/** Checks the table_views entry of one dataset. Returns the list of problems (empty if fine). */
export function viewProblems(view) {
  const bad = [];
  if (!view || typeof view !== 'object') return ['no table_views entry'];
  for (const k of ['map_table', 'summary_table', 'statements_table', 'category_field']) if (typeof view[k] !== 'string' || !view[k]) bad.push(`${k} must be a name`);
  if (!Array.isArray(view.categories) || view.categories.length === 0 || !view.categories.every((c) => typeof c === 'string')) bad.push('categories must be a list');
  const colors = view.colors && typeof view.colors === 'object' ? view.colors : null;
  if (!colors) bad.push('colors missing');
  else for (const c of view.categories || []) {
    if (!(c in colors)) bad.push(`colors has no entry for category ${c} (null means no fill)`);
    else if (colors[c] !== null && !/^#[0-9a-fA-F]{6}$/.test(colors[c])) bad.push(`colors.${c} must be #rrggbb or null`);
  }
  const empty = view.empty_texts && typeof view.empty_texts === 'object' ? view.empty_texts : null;
  if (!empty) bad.push('empty_texts missing (category -> key of texts)');
  else for (const [c, k] of Object.entries(empty)) {
    if (!(view.categories || []).includes(c)) bad.push(`empty_texts names category ${c}, which is not in categories`);
    if (!(view.texts && typeof view.texts[k] === 'string')) bad.push(`empty_texts.${c} names text ${k}, which texts lacks`);
  }
  const cols = view.columns && typeof view.columns === 'object' ? view.columns : null;
  if (!cols) bad.push('columns missing');
  else for (const t of [view.map_table, view.summary_table, view.statements_table]) if (!Array.isArray(cols[t]) || cols[t].length === 0) bad.push(`columns.${t} must list the columns the site reads`);
  const labels = view.value_labels && typeof view.value_labels === 'object' ? view.value_labels : null;
  if (!labels || !labels[view.category_field]) bad.push(`value_labels.${view.category_field} missing`);
  else for (const c of view.categories || []) if (typeof labels[view.category_field][c] !== 'string') bad.push(`value_labels.${view.category_field} has no label for ${c}`);
  if (!Array.isArray(view.official_types) || view.official_types.length === 0) bad.push('official_types must be a list');
  const texts = view.texts && typeof view.texts === 'object' ? view.texts : null;
  if (!texts) bad.push('texts missing');
  else for (const k of REQUIRED_TEXTS) if (typeof texts[k] !== 'string' || texts[k].trim() === '') bad.push(`texts.${k} missing`);
  if (view.groups_open !== undefined && !(Number.isInteger(view.groups_open) && view.groups_open > 0)) bad.push('groups_open must be a whole number above 0');
  return bad;
}

/**
 * Reads one dataset of tables. Returns { files, meta, view, rows } where `rows` is the map table as
 * { iso3: [category, n_mentions, n_origins, n_official] } and `files` the urls of the tables the browser loads.
 * Every check that stops in final goes through `strict`; a manifest that cannot be read at all goes through `fail`.
 */
export async function readTableSet(man, dsName, view, { getJson, getBytes, sha256, strict, fail, fileUrl }) {
  const out = { files: null, meta: null, rows: {}, tables: {} };
  const bad = viewProblems(view);
  if (bad.length) { for (const b of bad) strict(`content/site.json table_views.${dsName}: ${b}`); if (bad.includes('no table_views entry')) return out; }
  if (!view) return out;
  const isFile = (f) => f && typeof f.path === 'string' && f.path && typeof f.sha256 === 'string';
  if (man.layers.length > 0) fail(`${dsName}: a dataset of kind table must not list layers`);
  if (!isFile(man.meta)) { fail(`${dsName}: a dataset of kind table needs meta {path, bytes, sha256}`); return out; }
  if (!Array.isArray(man.tables) || man.tables.length === 0) { fail(`${dsName}: a dataset of kind table lists no tables`); return out; }

  // meta.json
  const { json: meta, bytes: metaBytes } = await getJson(man.base_path + man.meta.path);
  const mgot = sha256(metaBytes);
  if (mgot !== man.meta.sha256) strict(`${dsName}: meta.json sha256 ${mgot.slice(0, 12)} differs from manifest ${man.meta.sha256.slice(0, 12)}`);
  if (meta.schema_version !== 'abf-meta-1.0') fail(`${dsName}: unexpected meta schema_version ${meta.schema_version}`);
  if (meta.kind !== 'table') fail(`${dsName}: meta.json kind is ${meta.kind}, expected table`);
  if (meta.layer_id !== dsName) fail(`${dsName}: meta.json layer_id ${meta.layer_id} differs from the dataset`);
  if (!meta.license || !Array.isArray(meta.sources) || meta.sources.length === 0) fail(`${dsName}: meta.json lacks license or sources`);
  if (meta.release && meta.release.doi !== man.doi) fail(`${dsName}: meta.json release.doi differs from manifest DOI`);
  if (typeof meta.rights_note !== 'string' || !meta.rights_note.trim()) strict(`${dsName}: meta.json has no rights_note`);
  out.meta = meta;

  // The three tables: sha256 of the csv against the manifest, the columns the site reads, the cross checks
  const need = [view.map_table, view.summary_table, view.statements_table];
  const tables = {};
  for (const id of need) {
    const t = man.tables.find((x) => x.table_id === id);
    if (!t || !isFile(t.files && t.files.csv)) { strict(`${dsName}: the manifest has no csv for table ${id}`); continue; }
    const bytes = await getBytes(man.base_path + t.files.csv.path);
    const got = sha256(bytes);
    if (got !== t.files.csv.sha256) strict(`${dsName}: ${t.files.csv.path} sha256 ${got.slice(0, 12)} differs from manifest ${t.files.csv.sha256.slice(0, 12)}`);
    const { head, rows } = parseCsv(bytes.toString('utf8'));
    const missing = view.columns[id].filter((c) => !head.includes(c));
    if (missing.length) { strict(`${dsName}: table ${id} lacks the columns the site reads: ${missing.join(', ')}`); }
    if (t.rows != null && t.rows !== rows.length) strict(`${dsName}: table ${id} has ${rows.length} rows, the manifest says ${t.rows}`);
    tables[id] = { rows, bytes: t.files.csv.bytes, path: t.files.csv.path };
  }
  out.tables = tables;
  out.files = {};
  for (const [k, id] of [['summary', view.summary_table], ['statements', view.statements_table]]) {
    if (tables[id]) out.files[k] = { url: fileUrl(man.base_path, tables[id].path), bytes: tables[id].bytes };
  }

  const layer = tables[view.map_table];
  if (layer) {
    const seen = new Set();
    const cats = new Set(view.categories);
    const nFrame = meta.coverage && meta.coverage.n_units_frame;
    if (Number.isInteger(nFrame) && nFrame !== layer.rows.length) strict(`${dsName}: ${view.map_table} has ${layer.rows.length} rows, meta.coverage.n_units_frame says ${nFrame}`);
    for (const r of layer.rows) {
      if (seen.has(r.iso3)) strict(`${dsName}: ${view.map_table}: iso3 ${r.iso3} appears twice`);
      seen.add(r.iso3);
      const cat = r[view.category_field];
      if (!cats.has(cat)) { strict(`${dsName}: ${view.map_table}: ${r.iso3} has category "${cat}", not in the dictionary (${[...cats].join(', ')})`); continue; }
      out.rows[r.iso3] = [cat, Number(r.n_mentions) || 0, Number(r.n_origins) || 0, Number(r.n_official) || 0];
    }
    // The countries that have statements agree with the coverage the meta states
    const cov = meta.coverage && Array.isArray(meta.coverage.iso3) ? [...meta.coverage.iso3].sort().join(',') : null;
    const have = Object.entries(out.rows).filter(([, v]) => v[1] > 0).map(([k]) => k).sort().join(',');
    if (cov !== null && cov !== have) strict(`${dsName}: countries with statements in ${view.map_table} (${have}) differ from meta.coverage.iso3 (${cov})`);
  }

  const st = tables[view.statements_table];
  const sm = tables[view.summary_table];
  if (st && sm) {
    const ids = new Set(st.rows.map((r) => r.mention_id));
    if (ids.size !== st.rows.length) strict(`${dsName}: ${view.statements_table} has repeated mention_id`);
    for (const g of sm.rows) for (const col of ['min_ids', 'max_ids']) {
      for (const id of String(g[col]).split(';').filter(Boolean)) if (!ids.has(id)) { strict(`${dsName}: ${view.summary_table} ${g.iso3}: ${col} names ${id}, which is not a mention_id`); }
    }
  }
  if (st) {
    for (const col of LABELLED) {
      const lab = view.value_labels[col];
      if (!lab) continue;
      const unknown = [...new Set(st.rows.map((r) => r[col]).filter((v) => v !== '' && !(v in lab)))];
      if (unknown.length) strict(`${dsName}: ${view.statements_table}.${col} has values without a label in table_views.value_labels: ${unknown.join(', ')}`);
    }
  }
  return out;
}

/** After the boundaries are known: every iso3 of the map table is an ADM0 unit. */
export function checkAgainstBoundaries(dsName, rows, adm0Ids, strict) {
  const ids = new Set(adm0Ids);
  const unknown = Object.keys(rows).filter((c) => !ids.has(c));
  if (unknown.length) strict(`${dsName}: iso3 not in the ADM0 boundaries: ${unknown.join(', ')}`);
  return unknown;
}
