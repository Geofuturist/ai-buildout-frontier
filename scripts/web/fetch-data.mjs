// Build-time data fetch for the site (SPEC_WEB 2.1). Runs as `prebuild`.
//
//   node scripts/web/fetch-data.mjs
//
// Reads the pointer (manifest/latest.json for channel "final", manifest/dev.json for "dev"),
// both dataset manifests and every meta.json, checks them, and writes:
//   generated/abf-data.json   - everything the site reads (the site never reads the pointer at run time)
//   generated/methodology.md  - content/methodology.md with placeholders filled
//
// If anything is missing the build FAILS. There is no silent fallback to older data.
//
// Environment (all optional):
//   ABF_DATA_BASE_URL  default https://data.aibuildoutfrontier.org
//   ABF_CHANNEL        "final" | "dev". Default: final on Vercel Production, dev everywhere else
//   ABF_DATA_LOCAL     folder that mirrors the bucket layout (manifest/..., abf-layers/...) - development only
//   NEXT_PUBLIC_SITE_URL  used for the {domain} placeholder

import { isIndexManifest, readIndexes } from './index-manifest.mjs';
import { isTableManifest, readTableSet, checkAgainstBoundaries } from './table-manifest.mjs';
import { createHash } from 'node:crypto';
import zlib from 'node:zlib';
import fs from 'node:fs';
import path from 'node:path';
import GithubSlugger from 'github-slugger';
import { featureBox } from './bbox.mjs';
import { boundaryLevels, changesVersion, contestedAreas, noFirstLevel, notSplitUnits, unitWordsOf } from './unit-notes.mjs';

const ROOT = process.cwd();
const BASE = (process.env.ABF_DATA_BASE_URL || 'https://data.aibuildoutfrontier.org').replace(/\/+$/, '');
const CHANNEL = process.env.ABF_CHANNEL || (process.env.VERCEL_ENV === 'production' ? 'final' : 'dev');
const LOCAL = process.env.ABF_DATA_LOCAL || '';
const STRICT = CHANNEL === 'final';
const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL || 'https://aibuildoutfrontier.org';
const ARCHIVE_V1_URL =
  'https://github.com/Geofuturist/ai-buildout-frontier/blob/gfi-v1.0/app/methodology/page.tsx';
const DOI_RE = /^10\.5281\/zenodo\.\d+$/;

const warnings = [];

function fail(msg) {
  console.error(`\nFETCH-DATA STOP: ${msg}\n`);
  process.exit(1);
}

/** Problem that stops the build in channel "final" and is only a warning in "dev". */
function strict(msg) {
  if (STRICT) fail(msg);
  warnings.push(msg);
  console.warn(`WARN (dev channel): ${msg}`);
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** Returns the bytes of a file of the data bucket (network or ABF_DATA_LOCAL). */
async function getBytes(rel, { bust = false } = {}) {
  if (LOCAL) {
    const p = path.join(LOCAL, rel);
    if (!fs.existsSync(p)) fail(`local file not found: ${p}`);
    return fs.readFileSync(p);
  }
  const url = `${BASE}/${rel}${bust ? `?t=${Date.now()}` : ''}`;
  let lastErr = '';
  for (let attempt = 1; attempt <= 4; attempt++) {
    try {
      const res = await fetch(url, { headers: { 'cache-control': 'no-cache' } });
      if (res.ok) return Buffer.from(await res.arrayBuffer());
      lastErr = `HTTP ${res.status}`;
      if (res.status === 404) break; // retrying will not help
    } catch (e) {
      lastErr = String(e && e.message ? e.message : e);
    }
    await sleep(1500 * attempt);
  }
  fail(`could not download ${url} (${lastErr})`);
  return Buffer.alloc(0);
}

async function getJson(rel, opts) {
  const bytes = await getBytes(rel, opts);
  try {
    return { json: JSON.parse(bytes.toString('utf8')), bytes };
  } catch {
    fail(`${rel} is not valid JSON`);
  }
  return { json: null, bytes };
}

const sha256 = (b) => createHash('sha256').update(b).digest('hex');
const fileUrl = (basePath, p) => `${BASE}/${basePath}${p}`;
const withUrl = (basePath, f) => ({ path: f.path, bytes: f.bytes, sha256: f.sha256, url: fileUrl(basePath, f.path), description: f.description });

function longDate(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '');
  if (!m) return iso || '';
  const months = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  return `${Number(m[3])} ${months[Number(m[2]) - 1]} ${m[1]}`;
}

async function main() {
  console.log(`fetch-data: channel=${CHANNEL} ${LOCAL ? `local=${LOCAL}` : `base=${BASE}`}`);

  // 1. Pointer
  const pointerPath = STRICT ? 'manifest/latest.json' : 'manifest/dev.json';
  const { json: pointer } = await getJson(pointerPath, { bust: true });
  if (pointer.schema_version !== 'abf-latest-1.0') fail(`${pointerPath}: unexpected schema_version ${pointer.schema_version}`);
  // Every dataset of the pointer is read; no dataset name is known in advance (ADR 4.4)
  const dsNames = Object.keys(pointer.datasets || {});
  if (dsNames.length === 0) fail(`${pointerPath} lists no datasets`);
  for (const n of dsNames) if (!/^abf-[a-z0-9]+$/.test(n)) fail(`${pointerPath}: unexpected dataset name "${n}"`);

  const datasets = {};
  const indexSets = [];
  const layers = [];
  const metas = {};
  // Datasets of kind table: their reading is configured in content/site.json table_views (named after the dataset)
  let siteEarly = {};
  try {
    const sp = path.join(ROOT, 'content', 'site.json');
    if (fs.existsSync(sp)) siteEarly = JSON.parse(fs.readFileSync(sp, 'utf8'));
  } catch {
    fail('content/site.json is not valid JSON');
  }
  const tableViews = {};
  const tableMetas = {};
  const tableRows = {};

  // 2. Manifests and metas
  for (const dsName of dsNames) {
    const ptr = pointer.datasets[dsName];
    const { json: man } = await getJson(ptr.manifest);
    if (man.schema_version !== 'abf-manifest-1.0') fail(`${ptr.manifest}: unexpected schema_version`);
    if (man.dataset !== dsName) fail(`${ptr.manifest}: dataset is ${man.dataset}, expected ${dsName}`);
    if (man.version !== ptr.version) fail(`${ptr.manifest}: version ${man.version} differs from pointer ${ptr.version}`);
    // A dataset of kind "index" has no layers (SPEC_INDEX_territory r6 7); every other dataset needs at least one
    if (!man.base_path || !Array.isArray(man.layers) || (man.layers.length === 0 && !isIndexManifest(man) && !isTableManifest(man))) fail(`${ptr.manifest}: base_path or layers missing`);
    if (isIndexManifest(man) && man.layers.length > 0) fail(`${ptr.manifest}: a dataset of kind index must not list layers`);
    if (isIndexManifest(man) && !man.indexes) fail(`${ptr.manifest}: a dataset of kind index has no indexes`);
    if (man.doi == null) strict(`${dsName} ${man.version}: DOI is null`);
    else if (!DOI_RE.test(man.doi)) fail(`${dsName}: DOI "${man.doi}" does not look like 10.5281/zenodo.N`);

    datasets[dsName] = {
      dataset: man.dataset,
      version: man.version,
      tag: man.tag,
      doi: man.doi ?? null,
      published_at: man.published_at,
      base_path: man.base_path,
      boundary_release: man.boundary_release ?? null,
      extra_files: (man.extra_files || []).map((f) => withUrl(man.base_path, f)),
      source_archives: (man.source_archives || []).map((f) => withUrl(man.base_path, f)),
    };

    for (const ix of await readIndexes(man, dsName, { getJson, sha256, strict, fail, fileUrl })) indexSets.push(ix);
    datasets[dsName].has_indexes = !!man.indexes;

    if (isTableManifest(man)) {
      datasets[dsName].kind = 'table';
      const view = siteEarly.table_views && siteEarly.table_views[dsName];
      const t = await readTableSet(man, dsName, view, { getJson, getBytes, sha256, strict, fail, fileUrl });
      if (t.meta && t.files) {
        tableMetas[dsName] = t.meta;
        tableRows[dsName] = t.rows;
        tableViews[dsName] = {
          dataset: dsName,
          version: man.version,
          doi: man.doi ?? null,
          published_at: man.published_at,
          title: t.meta.title,
          domain: t.meta.domain,
          description: t.meta.description,
          license: t.meta.license,
          rights_note: t.meta.rights_note,
          coverage: t.meta.coverage,
          freshness: t.meta.freshness,
          verification: t.meta.verification,
          citation: t.meta.citation,
          sources: t.meta.sources,
          fields: Object.fromEntries((t.meta.tables || []).map((x) => [x.table_id, { file: x.file, description: x.description, rows: x.rows }])),
          map_table: view.map_table,
          summary_table: view.summary_table,
          statements_table: view.statements_table,
          category_field: view.category_field,
          categories: view.categories,
          colors: view.colors,
          empty_texts: view.empty_texts,
          official_types: view.official_types,
          groups_open: view.groups_open ?? 20,
          quantity_colors: view.quantity_colors ?? {},
          value_labels: view.value_labels,
          texts: view.texts,
          countries: t.rows,
          statement_countries: Object.entries(t.rows).filter(([, v]) => v[1] > 0).map(([k]) => k).sort(),
          files: t.files,
          tables: (man.tables || []).map((x) => ({ table_id: x.table_id, rows: x.rows, files: Object.fromEntries(Object.entries(x.files || {}).map(([fmt, f]) => [fmt, withUrl(man.base_path, f)])) })),
        };
      }
      continue;
    }

    const metaCache = new Map();
    for (const l of man.layers) {
      // meta.json (several boundary entries share one)
      const metaRel = man.base_path + l.meta.path;
      let meta = metaCache.get(metaRel);
      if (!meta) {
        const { json, bytes } = await getJson(metaRel);
        const got = sha256(bytes);
        if (got !== l.meta.sha256) strict(`${metaRel}: sha256 ${got.slice(0, 12)} differs from manifest ${l.meta.sha256.slice(0, 12)}`);
        meta = json;
        metaCache.set(metaRel, meta);
        if (meta.schema_version !== 'abf-meta-1.0') fail(`${metaRel}: unexpected schema_version`);
        if (!meta.layer_id || !meta.license || !Array.isArray(meta.sources) || meta.sources.length === 0) fail(`${metaRel}: layer_id, license or sources missing`);
        if (meta.kind === 'layer' && meta.layer_id !== l.layer_id) fail(`${metaRel}: layer_id ${meta.layer_id} differs from manifest ${l.layer_id}`);
        if (meta.release && meta.release.doi !== man.doi) fail(`${metaRel}: release.doi differs from manifest DOI`);
        if (metas[meta.layer_id]) fail(`duplicate meta layer_id ${meta.layer_id}`);
        metas[meta.layer_id] = meta;
      }
      const files = {};
      for (const [fmt, f] of Object.entries(l.files || {})) files[fmt] = withUrl(man.base_path, f);
      if (!files.parquet || !files['geojson.gz']) fail(`${l.layer_id}: parquet or geojson.gz missing in manifest`);
      if (meta.kind === 'layer' && !files.csv) fail(`${l.layer_id}: csv missing in manifest`);
      if (!l.tiles || !l.tiles.file) fail(`${l.layer_id}: no tiles entry`);
      // Fields the map reads from the tiles: count, colour and filter columns of a layer of places (abf-dc 0.2.0)
      {
        const d = meta.display || {};
        const need = [d.count_field, d.color_field, ...Object.values(d.filter_fields || {})].filter(Boolean);
        const have = new Set(l.tiles.fields || []);
        const missing = need.filter((f) => !have.has(f));
        if (missing.length) strict(`${l.layer_id}: tiles lack the fields the map uses: ${missing.join(', ')}`);
        if (d.filter_fields && d.color_classes) {
          const bad = d.color_classes.filter((c) => !d.filter_fields[c]);
          if (bad.length) strict(`${l.layer_id}: color_classes without a filter column: ${bad.join(', ')}`);
        }
      }
      layers.push({
        dataset: dsName,
        layer_id: l.layer_id,
        meta_id: meta.layer_id,
        title: l.title,
        domain: l.domain,
        level: l.level,
        bbox: l.bbox ?? null,
        files,
        extra_files: (l.extra_files || []).map((f) => withUrl(man.base_path, f)),
        tiles: {
          url: fileUrl(man.base_path, l.tiles.file),
          source_layer: l.tiles.source_layer,
          geometry_type: l.tiles.geometry_type,
          minzoom: l.tiles.minzoom,
          maxzoom: l.tiles.maxzoom,
          fields: l.tiles.fields,
        },
      });
    }
    if (isIndexManifest(man)) { datasets[dsName].kind = 'index'; continue; }
    // A dataset is "boundaries" when its metadata say kind = boundaries (never by name)
    const kinds = new Set([...metaCache.values()].map((m) => m.kind));
    if (kinds.size !== 1) fail(`${dsName}: mixes metadata kinds (${[...kinds].join(', ')})`);
    datasets[dsName].kind = kinds.has('boundaries') ? 'boundaries' : 'layers';
  }

  const boundaryNames = dsNames.filter((n) => datasets[n].kind === 'boundaries');
  if (boundaryNames.length !== 1) fail(`expected exactly one boundaries dataset, found ${boundaryNames.length}`);
  const bnd = datasets[boundaryNames[0]];
  const layerNames = dsNames.filter((n) => datasets[n].kind === 'layers');
  if (layerNames.length === 0) fail('no dataset of layers in the pointer');

  // boundary_release (SPEC_META 6 p.25): a dataset may refer to a boundaries version that is not newer than the
  // current one (boundaries are only ever extended). Checking that every unit_id exists in the boundaries is a
  // publishing gate (G4); the site has no access to the ids at build time.
  const semver = (v) => v.split('.').map(Number);
  const newer = (a, b) => { const x = semver(a), y = semver(b); for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] > y[i]; return false; };
  const tableNames = dsNames.filter((n) => datasets[n].kind === 'table');
  for (const n of [...layerNames, ...tableNames]) {
    const m = new RegExp(`^${bnd.dataset}-v(\\d+\\.\\d+\\.\\d+)$`).exec(datasets[n].boundary_release || '');
    if (!m) strict(`${n}: boundary_release "${datasets[n].boundary_release}" is not a ${bnd.dataset} version`);
    else if (newer(m[1], bnd.version)) strict(`${n} refers to boundaries v${m[1]}, newer than the current v${bnd.version}`);
  }

  // content/site.json: default_layer (the indicator that is on when a country is chosen), default_view.country
  // (a country the site opens on, or null for the world) and level_zoom (zoom thresholds of ADM1 / ADM2, SPEC_WEB_territory 4).
  // Pointer order is alphabetical, so "the first layer" would depend on dataset names.
  let defaultLayer = null;
  let defaultCountry = null;
  let site = {};
  const sitePath = path.join(ROOT, 'content', 'site.json');
  if (fs.existsSync(sitePath)) {
    try {
      site = JSON.parse(fs.readFileSync(sitePath, 'utf8'));
    } catch {
      fail('content/site.json is not valid JSON');
    }
    if (site.default_layer) {
      if (layers.some((l) => l.layer_id === site.default_layer && datasets[l.dataset].kind === 'layers')) defaultLayer = site.default_layer;
      else strict(`content/site.json: default_layer "${site.default_layer}" is not a layer of the pointer; the first fill layer is used`);
    }
    const dc = site.default_view && site.default_view.country;
    if (dc) {
      if (/^[A-Z]{3}$/.test(dc)) defaultCountry = dc;
      else strict(`content/site.json: default_view.country "${dc}" is not an ISO3 code; the site opens on the world`);
    }
  }

  // Zoom thresholds: never below the minzoom of the boundary tiles of that level (below it the tiles hold no units).
  const levelZoom = {};
  for (const lvl of ['ADM1', 'ADM2']) {
    const tiles = layers.find((l) => l.dataset === bnd.dataset && l.level === lvl);
    const minz = tiles ? tiles.tiles.minzoom : 0;
    const wanted = site.level_zoom && typeof site.level_zoom[lvl] === 'number' ? site.level_zoom[lvl] : lvl === 'ADM1' ? 3.0 : 5.5;
    if (wanted < minz) {
      const msg = `content/site.json: level_zoom.${lvl} = ${wanted} is below the boundary tiles minzoom ${minz}; raised to ${minz}`;
      warnings.push(msg);
      console.warn(`WARN: ${msg}`);
    }
    levelZoom[lvl] = Math.max(wanted, minz);
  }

  // Two more numbers of content/site.json: the zoom below which a click chooses the whole world, and the most records
  // a place may have to open as a fan (SPEC_WEB_territory 15; SPEC_DC_world_v0_2_0 9)
  const num = (v, dflt, name) => {
    if (v === undefined) return dflt;
    if (typeof v !== 'number' || !Number.isFinite(v) || v < 0) {
      strict(`content/site.json: ${name} must be a non-negative number; ${dflt} is used`);
      return dflt;
    }
    return v;
  };
  // Temporary: layers kept off the map from the content side, until their meta.json says display.map = false. The
  // override is applied to the data the site gets, never to the published files. An entry the meta already hides is
  // reported, so the line can be deleted.
  for (const id of Array.isArray(site.hidden_layers) ? site.hidden_layers : []) {
    const m = metas[id];
    if (!m) { strict(`content/site.json: hidden_layers has "${id}", which is not a layer of the pointer`); continue; }
    if (m.display && m.display.map === false) { console.warn(`NOTE: content/site.json hidden_layers "${id}" is already display.map = false in its meta; the line can go`); continue; }
    m.display = { ...(m.display || {}), map: false };
  }
  // Logos some source terms ask for (content/site.json source_logos): source_id -> { file in public/, alt, href }. The
  // file is a resource of the site, not a data file. An entry whose file is missing is dropped (final mode stops).
  const sourceLogos = {};
  const knownSources = new Set(Object.values(metas).flatMap((m) => m.sources.map((x) => x.source_id)));
  for (const [sid, v] of Object.entries(site.source_logos && typeof site.source_logos === 'object' ? site.source_logos : {})) {
    if (!v || typeof v.file !== 'string' || typeof v.alt !== 'string' || typeof v.href !== 'string' || !/^https:\/\//.test(v.href)) {
      strict(`content/site.json: source_logos.${sid} needs file, alt and an https href`);
      continue;
    }
    if (!/^[\w.-]+$/.test(v.file) || !fs.existsSync(path.join(ROOT, 'public', v.file))) {
      strict(`content/site.json: source_logos.${sid}: public/${v.file} does not exist`);
      continue;
    }
    if (!knownSources.has(sid)) console.warn(`NOTE: content/site.json source_logos.${sid} is not a source of any layer of the pointer (yet)`);
    sourceLogos[sid] = { file: v.file, alt: v.alt, href: v.href };
  }
  // Colours by the value of a type (content/site.json type_colors: value -> #rrggbb), for the layers that colour by type.
  // Applied to the data the site gets, never to the published files; a value no layer has is reported.
  const typeColors = site.type_colors && typeof site.type_colors === 'object' ? site.type_colors : {};
  for (const [v, c] of Object.entries(typeColors)) {
    if (typeof c !== 'string' || !/^#[0-9a-fA-F]{6}$/.test(c)) { strict(`content/site.json: type_colors."${v}" must be #rrggbb`); delete typeColors[v]; }
  }
  const usedTypes = new Set();
  for (const m of Object.values(metas)) {
    const d = m.display;
    if (!d || !d.color_field || !Array.isArray(d.color_classes)) continue;
    const own = Object.fromEntries(d.color_classes.filter((c) => typeColors[c]).map((c) => [c, typeColors[c]]));
    d.color_classes.forEach((c) => { if (typeColors[c]) usedTypes.add(c); });
    if (Object.keys(own).length) d.type_colors = own;
  }
  for (const v of Object.keys(typeColors)) if (!usedTypes.has(v)) console.warn(`NOTE: content/site.json type_colors."${v}" is not a class of any layer (yet)`);
  // Point icons (SPEC_WEB_territory r11 par. 18): the shape by the domain of the layer (content/site.json point_shapes) and
  // how the status of an object becomes a kind of icon (status_styles). Put into display of the layers that are drawn as
  // icons (point layers with a size or a colour class); the published files stay as they are.
  const shapes = site.point_shapes && typeof site.point_shapes === 'object' ? site.point_shapes : {};
  const KINDS = ['fill', 'pale', 'hatch', 'outline', 'q', 'x'];
  const styles = site.status_styles && typeof site.status_styles === 'object' ? site.status_styles : null;
  const labels = styles && styles.labels && typeof styles.labels === 'object' ? styles.labels : {};
  for (const [dom, sh] of Object.entries(shapes)) if (sh !== 'circle' && sh !== 'square') { strict(`content/site.json: point_shapes.${dom} must be circle or square`); delete shapes[dom]; }
  if (styles) {
    for (const [f, map] of Object.entries(styles.fields || {})) for (const [v, k] of Object.entries(map)) if (!KINDS.includes(k)) strict(`content/site.json: status_styles.fields.${f}.${v}: "${k}" is not a kind (${KINDS.join(', ')})`);
    for (const [f, k] of styles.counts || []) if (!KINDS.includes(k)) strict(`content/site.json: status_styles.counts.${f}: "${k}" is not a kind`);
  }
  // Territory index (SPEC_INDEX_territory r10 7): the indexes found in the manifests of the pointer, with the texts of the
  // card (content/site.json index_card). While the pointer has no index, the card block is not shown.
  let indexSource = null;
  if (indexSets.length && site.index_card) {
    const c = site.index_card;
    indexSource = {
      sets: indexSets.map((x) => ({ ...x, license_name: (x.license && x.license.name) || '' })),
      card: { title: c.title, national_title: c.national_title || 'National data', national_color: c.national_color || '#0f6e6e', layer_titles: c.layer_titles, title_fields: c.title_fields, detail_fields: c.detail_fields, list_max: c.list_max, layer_colors: c.layer_colors || {}, replaces: c.replaces || {}, texts: c.texts },
    };
  }

  // Texts of the Status block of the legend (status_styles.title, note, lines; RES_texts_site_legend)
  const statusLegend = { title: 'Status', note: '', lines: [] };
  if (styles) {
    if (typeof styles.title === 'string') statusLegend.title = styles.title;
    if (typeof styles.note === 'string') statusLegend.note = styles.note;
    for (const ln of Array.isArray(styles.lines) ? styles.lines : []) {
      const ok = ln && typeof ln.text === 'string' && Array.isArray(ln.layers) && ln.layers.every((x) => typeof x === 'string') && (ln.kind === undefined || KINDS.includes(ln.kind));
      if (!ok) { strict('content/site.json: status_styles.lines needs text, layers (layer_ids) and, if given, a kind'); continue; }
      statusLegend.lines.push({ layers: ln.layers, ...(ln.kind ? { kind: ln.kind } : {}), text: ln.text });
    }
  }
  for (const l of layers) {
    const m = metas[l.meta_id];
    const d = m && m.display;
    if (!d || d.geometry_type !== 'point' || d.map === false || !(d.size_field || d.color_field) || !shapes[l.domain]) continue;
    d.shape = shapes[l.domain];
    if (!styles) continue;
    const have = new Set([...(d.tile_fields || []), ...((l.tiles && l.tiles.fields) || [])]);
    const byField = Object.entries(styles.fields || {}).find(([f]) => have.has(f));
    const counts = (styles.counts || []).filter(([f]) => have.has(f));
    if (byField) d.status_style = { field: byField[0], values: byField[1], labels };
    else if (counts.length > 0) d.status_style = { counts, labels, rowFields: styles.fields || {} };
  }
  for (const n of Object.keys(site.table_views && typeof site.table_views === 'object' ? site.table_views : {})) {
    if (!tableViews[n]) console.warn(`NOTE: content/site.json table_views."${n}" is not a dataset of kind table in the pointer (yet)`);
  }
  const worldZoom = num(site.world_zoom, 1.2, 'world_zoom');
  const fanMax = num(site.fan_max, 30, 'fan_max');

  // Territory (SPEC_WEB_territory 5, 10): units of the countries that have layers, from units.csv of the boundaries
  // dataset (never from geometry), and the unit words of boundary_registry.csv. units.csv goes to a lazily loaded
  // file (territory.json); the registry words and thresholds travel with abf-data.json.
  const csvRows = (text) => {
    const out = [];
    let row = [], cur = '', q = false;
    const src = text.charCodeAt(0) === 0xfeff ? text.slice(1) : text;
    for (let i = 0; i < src.length; i++) {
      const c = src[i];
      if (q) { if (c === '"') { if (src[i + 1] === '"') { cur += '"'; i++; } else q = false; } else cur += c; }
      else if (c === '"') q = true;
      else if (c === ',') { row.push(cur); cur = ''; }
      else if (c === '\n' || c === '\r') { if (c === '\r' && src[i + 1] === '\n') i++; row.push(cur); if (row.length > 1 || row[0] !== '') out.push(row); row = []; cur = ''; }
      else cur += c;
    }
    if (cur !== '' || row.length) { row.push(cur); out.push(row); }
    const head = out.shift() || [];
    return out.map((r) => Object.fromEntries(head.map((h, i) => [h, r[i] ?? ''])));
  };
  const bndFile = async (name) => {
    const f = bnd.extra_files.find((x) => x.path === name);
    if (!f) { strict(`${bnd.dataset}: extra file ${name} is not in the manifest`); return null; }
    const bytes = await getBytes(bnd.base_path + f.path);
    const got = sha256(bytes);
    if (got !== f.sha256) strict(`${f.path}: sha256 ${got.slice(0, 12)} differs from manifest ${f.sha256.slice(0, 12)}`);
    return bytes.toString('utf8');
  };
  const unitsText = await bndFile('units.csv');
  const registryText = await bndFile('boundary_registry.csv');
  // Tables that only some releases have (SPEC_WEB_BND_v0_5_0 1): without one the site behaves as before, in strict too
  const optionalRows = async (name) => (bnd.extra_files.some((x) => x.path === name) ? csvRows((await bndFile(name)) || '') : []);
  const unitRows = unitsText ? csvRows(unitsText) : [];
  // Levels below the country that each country has in the boundaries (all countries, not only those of territory.json)
  const levelsInBoundaries = unitsText ? boundaryLevels(unitRows) : null;
  const statusRows = await optionalRows('adm1_status.csv');
  const contested = contestedAreas(await optionalRows('contested_areas.csv'));
  // Units an index does not lay out yet: new or changed in a boundaries version newer than the one it was built on
  const changes = [];
  for (const f of bnd.extra_files) {
    const version = changesVersion(f.path);
    if (version) changes.push({ version, rows: await optionalRows(f.path) });
  }
  const changedPct = num(site.index_card && site.index_card.changed_area_pct, 10, 'index_card.changed_area_pct');
  for (const ix of indexSets) {
    if (changes.length && !ix.meta.boundary_release) console.warn(`NOTE: ${ix.id}: the index has no boundary_release; changed units are not marked`);
    ix.meta.not_split = notSplitUnits(changes, ix.meta.boundary_release, ix.meta.levels_by_country, changedPct);
  }
  const countryCodes = new Set();
  for (const m of Object.values(metas)) {
    if (m.kind !== 'layer') continue;
    const c = (Array.isArray(m.coverage.iso3) ? m.coverage.iso3[0] : m.coverage.iso3) || (m.coverage.frame && m.coverage.frame.iso3);
    if (c) countryCodes.add(c);
  }
  // Names of units for the card of every country that has records in a territory index (SPEC_INDEX r6 8): the codes of
  // countries with an index file are added, so a country without a layer of areas has place names in the card too.
  for (const ix of indexSets) for (const c of ix.meta.countries) countryCodes.add(c);
  // Every country with a first level: its units can be chosen on the map whether or not it has layers or records (2.6)
  for (const [c, lv] of Object.entries(levelsInBoundaries || {})) if (lv.includes(1)) countryCodes.add(c);
  const territory = { units: {} };
  if (unitsText) {
    const LEVEL = { ADM0: 0, ADM1: 1, ADM2: 2 };
    for (const r of csvRows(unitsText)) {
      if (!countryCodes.has(r.iso3) || !(r.level in LEVEL)) continue;
      // unit_id -> [level, name, parent_id]
      territory.units[r.unit_id] = [LEVEL[r.level], r.name, r.parent_id];
    }
    if (Object.keys(territory.units).length === 0) strict('units.csv holds no units of the countries that have layers');
  }
  if (unitsText) {
    const adm0Ids = csvRows(unitsText).filter((r) => r.level === 'ADM0').map((r) => r.unit_id);
    for (const [n, rows] of Object.entries(tableRows)) checkAgainstBoundaries(n, rows, adm0Ids, strict);
  }
  const unitWords = registryText ? unitWordsOf(csvRows(registryText)) : {};
  // Lines of the card about a unit that do not depend on the index (texts of content/site.json index_card)
  const cardTexts = (site.index_card && site.index_card.texts) || {};
  const unitNotes = {
    levels: levelsInBoundaries,
    no_adm1: noFirstLevel(statusRows, levelsInBoundaries || {}),
    contested,
    texts: Object.fromEntries(['card_no_adm1', 'card_no_adm1_source', 'card_contested', 'card_contested_part', 'card_contested_sources'].map((k) => [k, cardTexts[k] || ''])),
  };

  // Countries for the search by name: every ADM0 unit of units.csv (name) with a box from the ADM0 geometry
  // (boundaries geojson.gz, read here once; antimeridian handled in bbox.mjs).
  const countries = [];
  if (unitsText) {
    const adm0 = layers.find((l) => l.dataset === bnd.dataset && l.tiles.source_layer === 'adm0');
    const boxes = {};
    const gj = adm0 && adm0.files['geojson.gz'];
    if (gj) {
      try {
        const bytes = await getBytes(bnd.base_path + gj.path);
        const fc = JSON.parse(zlib.gunzipSync(bytes).toString('utf8'));
        for (const f of fc.features || []) {
          const id = f.properties && (f.properties.unit_id || f.properties.iso3);
          const b = id ? featureBox(f.geometry) : null;
          if (b) boxes[id] = b;
        }
      } catch (e) {
        strict(`country boxes: could not read the ADM0 geometry (${e && e.message ? e.message : e})`);
      }
    } else strict('country boxes: the ADM0 layer has no geojson.gz in the manifest');
    for (const r of csvRows(unitsText)) {
      if (r.level !== 'ADM0') continue;
      countries.push({ iso3: r.unit_id, name: r.name, bbox: boxes[r.unit_id] || null });
    }
    countries.sort((a, b) => a.name.localeCompare(b.name, 'en'));
    const missing = countries.filter((c) => !c.bbox).length;
    if (missing) {
      const msg = `${missing} of ${countries.length} countries have no box (the search selects them without flying)`;
      warnings.push(msg);
      console.warn(`WARN: ${msg}`);
    }
  }

  // 3. Methodology placeholders and anchors
  const layerTitles = layers.filter((l) => datasets[l.dataset].kind === 'layers').map((l) => ({ id: l.layer_id, title: l.title }));
  const mdSrc = fs.readFileSync(path.join(ROOT, 'content', 'methodology.md'), 'utf8');
  const doiLink = (d) => (d.doi ? `[${d.doi}](https://doi.org/${d.doi})` : 'not assigned yet');
  const primary = (id) => {
    const m = metas[id];
    return m ? (m.sources.find((s) => s.role === 'primary') || m.sources[0]) : null;
  };
  let unfilled = 0;
  const md = mdSrc.replace(
    /\{(DOI_layers|DOI_boundaries|version_layers|version_boundaries|release_date(?::abf-[a-z0-9]+)?|domain|archive_v1_url|(?:DOI|version):abf-[a-z0-9]+|(?:edition|current_through):[a-z0-9_]+)\}/g,
    (token, name) => {
      // Old names are synonyms: {DOI_layers} = {DOI:abf-layers}, {DOI_boundaries} = {DOI:<boundaries dataset>}, ...
      const named = (id) => {
        const d = datasets[id];
        if (!d) { unfilled++; strict(`methodology: ${token} - no dataset ${id} in the pointer`); }
        return d;
      };
      const syn = { DOI_layers: ['DOI', 'abf-layers'], version_layers: ['version', 'abf-layers'], release_date: ['release_date', 'abf-layers'],
                    DOI_boundaries: ['DOI', bnd.dataset], version_boundaries: ['version', bnd.dataset] };
      let kind, id;
      if (syn[name]) [kind, id] = syn[name];
      else if (/^(DOI|version|release_date):/.test(name)) [kind, id] = name.split(':');
      if (kind) {
        const d = named(id);
        if (!d) return token;
        if (kind === 'DOI') return doiLink(d);
        if (kind === 'version') return d.version;
        return longDate(d.published_at);
      }
      switch (name) {
        case 'domain': return new URL(SITE_URL).host;
        case 'archive_v1_url': return ARCHIVE_V1_URL;
        default: {
          const [k2, lid] = name.split(':');
          const m = metas[lid];
          if (!m) { unfilled++; strict(`methodology: ${token} - no layer ${lid}`); return token; }
          if (k2 === 'edition') return primary(lid).edition;
          return m.freshness.source_current_through;
        }
      }
    },
  );
  if (unfilled) console.warn(`methodology: ${unfilled} placeholder(s) left unfilled`);

  // Anchors: slug(title) must be a heading of the methodology (same algorithm as rehype-slug)
  const slugger = new GithubSlugger();
  const headingSlugs = new Map();
  let inFence = false;
  for (const line of md.split('\n')) {
    if (/^```/.test(line)) inFence = !inFence;
    if (inFence) continue;
    const h = /^#{1,6}\s+(.+?)\s*#*$/.exec(line);
    if (!h) continue;
    const text = h[1].replace(/[*_`]/g, '').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1');
    headingSlugs.set(slugger.slug(text), text);
  }
  const anchors = {};
  for (const lt of layerTitles) {
    const s = new GithubSlugger().slug(lt.title);
    anchors[lt.id] = s;
    if (!headingSlugs.has(s)) strict(`methodology has no heading for layer "${lt.title}" (expected anchor #${s})`);
  }

  // 4. Attribution (from sources[] of every meta.json), grouped by license family
  const bySource = new Map();
  for (const m of [...Object.values(metas), ...Object.values(tableMetas)]) {
    for (const s of m.sources) {
      const prev = bySource.get(s.source_id);
      if (prev) {
        if (prev.license.id !== s.license.id) fail(`source ${s.source_id} has two different licenses (${prev.license.id} / ${s.license.id})`);
        if (!prev.layers.includes(m.title)) prev.layers.push(m.title);
      } else {
        bySource.set(s.source_id, {
          source_id: s.source_id,
          role: s.role,
          publisher: s.publisher,
          product: s.product,
          url: s.url,
          edition: s.edition,
          current_through: s.current_through,
          license: s.license,
          rights_basis_text: s.rights_basis ? s.rights_basis.text : '',
          publication_mode: s.publication_mode,
          layers: [m.title],
        });
      }
    }
  }
  // none_stated: a source whose documents carry no license (derived facts with a link to each document)
  const families = ['public_domain', 'attribution', 'share_alike', 'non_commercial', 'none_stated'];
  const groups = families
    .map((family) => ({
      family,
      sources: [...bySource.values()].filter((s) => s.license.family === family).sort((a, b) => a.publisher.localeCompare(b.publisher)),
    }))
    .filter((g) => g.sources.length > 0);
  const other = [...bySource.values()].filter((s) => !families.includes(s.license.family));
  if (other.length) fail(`sources with license family outside ${families.join('/')}: ${other.map((s) => s.source_id).join(', ')}`);
  const shown = groups.reduce((n, g) => n + g.sources.length, 0);
  const uniqueIds = new Set([...Object.values(metas), ...Object.values(tableMetas)].flatMap((m) => m.sources.map((s) => s.source_id))).size;
  if (shown !== uniqueIds) fail(`attribution page would show ${shown} sources, metadata has ${uniqueIds}`);

  // 5. Write
  const out = {
    generated_at: new Date().toISOString(),
    channel: CHANNEL,
    base_url: BASE,
    site_url: SITE_URL,
    pointer_updated_at: pointer.updated_at,
    datasets,
    layers,
    metas,
    anchors,
    default_layer: defaultLayer,
    default_country: defaultCountry,
    level_zoom: levelZoom,
    world_zoom: worldZoom,
    fan_max: fanMax,
    source_logos: sourceLogos,
    status_legend: statusLegend,
    index: indexSource,
    index_sources: indexSets,
    table_views: tableViews,
    unit_words: unitWords,
    unit_notes: unitNotes,
    map_legend: {
      dashed_border: (site.site_map_legend && site.site_map_legend.dashed_border) || '',
      national_switch: (site.site_map_legend && site.site_map_legend.national_switch) || 'National data',
      national_hint: (site.site_map_legend && site.site_map_legend.national_hint) || '',
    },
    countries,
    attribution: groups,
    warnings,
  };
  fs.mkdirSync(path.join(ROOT, 'generated'), { recursive: true });
  fs.writeFileSync(path.join(ROOT, 'generated', 'abf-data.json'), JSON.stringify(out));
  fs.writeFileSync(path.join(ROOT, 'generated', 'methodology.md'), md);
  fs.writeFileSync(path.join(ROOT, 'generated', 'territory.json'), JSON.stringify(territory));
  console.log(
    `fetch-data: ok. ${dsNames.map((n) => `${n} v${datasets[n].version} (${layers.filter((l) => l.dataset === n).length} entries)`).join(', ')}; ` +
      `${shown} sources, ${warnings.length} warning(s)`,
  );
}

main().catch((e) => fail(String(e && e.stack ? e.stack : e)));
