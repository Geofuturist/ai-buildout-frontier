// The register block of a dataset of kind table (SPEC_WEB_DCPOWER r2 5): rows of the summary table are the groups, the
// statements are the rows of the statements table. Pure functions: no dataset, table, country or layer names; every
// name of a column that is meant (the key of a group, the quantity) is a column of the published tables, and every
// label and text comes from content/site.json table_views.
import { buildRowsCsv, cutRows, scanRecords, splitFields } from './csv';
import type { TableView } from './data';

export type Row = Record<string, string>;

/** CSV text -> rows keyed by the header (the raw values; quoted fields are unquoted). */
export function parseTable(text: string): Row[] {
  const src = text.charCodeAt(0) === 0xfeff ? text.slice(1) : text;
  const recs = scanRecords(src);
  if (recs.length < 1) return [];
  const head = splitFields(src.slice(recs[0][0], recs[0][1]));
  const out: Row[] = [];
  for (let i = 1; i < recs.length; i++) {
    const v = splitFields(src.slice(recs[i][0], recs[i][1]));
    out.push(Object.fromEntries(head.map((h, j) => [h, v[j] ?? ''])));
  }
  return out;
}

/** Columns that make a group: the summary row and the statements of the group agree on all of them. */
const FAMILY_COLUMNS = ['iso3', 'geo_scope', 'region', 'dc_scope', 'quantity', 'dimension'] as const;

/** The period an additions group is kept apart by; empty for every other kind of group. */
const PERIOD_SPLIT_QUANTITY = 'additions';

/** Key of the family: the territory and indicator, whatever the year. */
export const familyKey = (r: Row): string => FAMILY_COLUMNS.map((c) => r[c] ?? '').join('|');

/** Key of a group: the family and one year (or forecast year; additions: one period). Same for a summary row and a statement. */
export const groupKey = (r: Row): string => `${familyKey(r)}|${r.period_year ?? ''}|${r.target_year ?? ''}|${r.quantity === PERIOD_SPLIT_QUANTITY ? r.ref_period ?? '' : ''}`;

export type GroupKind = 'single' | 'range' | 'forecast' | 'no_year';

export interface Group {
  /** a stable id of the group (used for the open state and the anchors) */
  id: string;
  family: string;
  /** the summary row as published */
  row: Row;
  kind: GroupKind;
  /** {period_year} of the line: the year, or the period of an additions group */
  period: string;
  statements: Row[];
  minIds: string[];
  maxIds: string[];
}

const ids = (s: string | undefined): string[] => String(s ?? '').split(';').map((x) => x.trim()).filter(Boolean);

/** Which line a group gets: one statement is always "single"; no year -> no min-max pair (SPEC 5 p. 4). */
export function kindOf(row: Row): GroupKind {
  if (Number(row.n_mentions) === 1) return 'single';
  if (row.target_year) return 'forecast';
  if (row.period_year) return 'range';
  // additions are kept apart by their period instead of a year
  if (row.quantity === PERIOD_SPLIT_QUANTITY && row.ref_period && row.ref_period !== 'unspecified') return 'range';
  return 'no_year';
}

const periodOf = (row: Row): string => (row.period_year ? row.period_year : row.quantity === PERIOD_SPLIT_QUANTITY && row.ref_period !== 'unspecified' ? row.ref_period : '');

/** Position of a value in the order of a dictionary (the order of the labels of content/site.json); unknown values last. */
const rankIn = (dict: Record<string, string> | undefined, v: string): number => {
  const i = dict ? Object.keys(dict).indexOf(v) : -1;
  return i < 0 ? 9999 : i;
};

/** Groups of one country in the order of the card: whole country, then parts by region; indicator, scope, dimension; facts by year (latest first), forecasts by forecast year, no year last. */
export function buildGroups(summary: Row[], mentions: Row[], iso3: string, view: Pick<TableView, 'value_labels'>): Group[] {
  const labels = view.value_labels;
  const by = new Map<string, Row[]>();
  for (const m of mentions) {
    if (m.iso3 !== iso3) continue;
    const k = groupKey(m);
    const a = by.get(k);
    if (a) a.push(m);
    else by.set(k, [m]);
  }
  const out: Group[] = [];
  for (const row of summary) {
    if (row.iso3 !== iso3) continue;
    const kind = kindOf(row);
    const k = groupKey(row);
    out.push({ id: k, family: familyKey(row), row, kind, period: periodOf(row), statements: by.get(k) ?? [], minIds: ids(row.min_ids), maxIds: ids(row.max_ids) });
  }
  const typeRank = (g: Group) => (g.row.target_year ? 1 : g.row.period_year || g.period ? 0 : 2);
  const yearOf = (g: Group) => Number(g.row.target_year || g.row.period_year || 0);
  out.sort((a, b) => {
    const ra = a.row, rb = b.row;
    const c =
      (ra.geo_scope === 'country' ? 0 : 1) - (rb.geo_scope === 'country' ? 0 : 1) ||
      ra.region.localeCompare(rb.region, 'en') ||
      rankIn(labels.quantity, ra.quantity) - rankIn(labels.quantity, rb.quantity) ||
      rankIn(labels.dc_scope, ra.dc_scope) - rankIn(labels.dc_scope, rb.dc_scope) ||
      rankIn(labels.dimension, ra.dimension) - rankIn(labels.dimension, rb.dimension) ||
      a.family.localeCompare(b.family, 'en') ||
      typeRank(a) - typeRank(b);
    if (c !== 0) return c;
    const ta = typeRank(a);
    if (ta === 0) return yearOf(b) - yearOf(a) || b.period.localeCompare(a.period, 'en');
    if (ta === 1) return yearOf(a) - yearOf(b);
    return 0;
  });
  return out;
}

/** The statements of a group, all or only those of official publishers. */
export function statementsOf(g: Group, officialTypes: string[] | null): Row[] {
  return officialTypes ? g.statements.filter((s) => officialTypes.includes(s.publisher_type)) : g.statements;
}

/** The groups the official-publishers filter shows: those with at least one official statement (n_official as published). */
export function officialGroups(groups: Group[]): Group[] {
  return groups.filter((g) => Number(g.row.n_official) > 0);
}

/** Which line of the official filter a group gets: one official statement is "single"; groups without a year keep their no-year line. */
export function officialKind(g: Group): GroupKind {
  if (Number(g.row.n_official) === 1) return 'single';
  if (g.row.target_year) return 'forecast';
  if (g.row.period_year) return 'range';
  return g.kind === 'range' ? 'range' : 'no_year';
}

/** Splits a text with {names} into pieces: strings and { key } for a name (so a name can be shown as a link). */
export function splitTemplate(t: string): (string | { key: string })[] {
  const out: (string | { key: string })[] = [];
  const re = /\{(\w+)\}/g;
  let last = 0;
  for (let m = re.exec(t); m; m = re.exec(t)) {
    if (m.index > last) out.push(t.slice(last, m.index));
    out.push({ key: m[1] });
    last = m.index + m[0].length;
  }
  if (last < t.length) out.push(t.slice(last));
  return out;
}

/** A published number for the screen: no more than three decimals (no float noise), thousands separated. Not a number: as is. */
export function formatValue(v: string): string {
  const n = Number(v);
  if (v.trim() === '' || !Number.isFinite(n)) return v;
  return n.toLocaleString('en-US', { maximumFractionDigits: 3 });
}

export interface ChartPoint {
  id: string;
  x: number;
  lo: number;
  hi: number;
  official: boolean;
  /** the family (indicator, scope, dimension) of the group; a forecast has a forecast year on the axis */
  family: string;
  forecast: boolean;
  /** data center scope of the group: the shape of the mark */
  scope: string;
  /** indicator of the group: the colour of the mark */
  quantity: string;
}
/** One chart of all the plotted statements of one dimension (one unit) of one geography: facts and forecasts on one axis */
export interface Chart {
  /** geography (region or whole country) + dimension */
  key: string;
  region: string;
  dimension: string;
  unit: string;
  points: ChartPoint[];
  years: number[];
}

/** Statements with a year (a year of the figure or a forecast year) and a number; a chart needs two different years. */
export function chartsOf(groups: Group[], officialTypes: string[]): Chart[] {
  const by = new Map<string, Chart>();
  for (const g of groups) {
    const region = g.row.geo_scope === 'subnational' ? g.row.region : '';
    for (const s of g.statements) {
      const forecast = Boolean(s.target_year);
      const x = Number(forecast ? s.target_year : s.period_year);
      if (!Number.isFinite(x) || (!forecast && !s.period_year)) continue;
      const lo = Number(s.value_low_std);
      const hi = Number(s.value_high_std);
      if (!Number.isFinite(lo) || !Number.isFinite(hi)) continue;
      const key = `${region}|${g.row.dimension}|${s.unit_std}`;
      let c = by.get(key);
      if (!c) {
        c = { key, region, dimension: g.row.dimension, unit: s.unit_std, points: [], years: [] };
        by.set(key, c);
      }
      c.points.push({ id: s.mention_id, x, lo: Math.min(lo, hi), hi: Math.max(lo, hi), official: officialTypes.includes(s.publisher_type), family: g.family, forecast, scope: g.row.dc_scope, quantity: g.row.quantity });
    }
  }
  const out: Chart[] = [];
  for (const c of by.values()) {
    const years = [...new Set(c.points.map((p) => p.x))].sort((a, b) => a - b);
    if (years.length < 2) continue;
    out.push({ ...c, years, points: c.points.sort((a, b) => a.x - b.x || a.lo - b.lo) });
  }
  return out;
}

/** The ids named in min_ids / max_ids of the summary rows that are not a mention_id of the statements (should be none). */
export function missingEdgeIds(summary: Row[], mentions: Row[]): string[] {
  const have = new Set(mentions.map((m) => m.mention_id));
  const out = new Set<string>();
  for (const g of summary) for (const id of [...ids(g.min_ids), ...ids(g.max_ids)]) if (!have.has(id)) out.add(id);
  return [...out];
}

export type BlockState = { kind: 'statements' } | { kind: 'line'; text: string } | null;

/**
 * What the card of a country shows: the block with the statements when the country has any (whether the layer is on or
 * not); otherwise, only while the layer is on, one line whose text the config names for the category of the country
 * (table_views empty_texts: category -> key of texts).
 */
export function blockState(view: Pick<TableView, 'countries' | 'empty_texts' | 'texts'>, iso3: string, layerOn: boolean): BlockState {
  const c = view.countries[iso3];
  if (!c) return null;
  if (c[1] > 0) return { kind: 'statements' };
  const key = view.empty_texts[c[0]];
  if (!layerOn || !key || !view.texts[key]) return null;
  return { kind: 'line', text: view.texts[key] };
}

/** The file "Download these statements": the header and the raw rows of one country (values never re-formatted), under a citation line. Null if the table has no iso3 column. */
export function countryCsv(text: string, iso3: string, cite: string, sources: string[]): string | null {
  const cut = cutRows(text, 'iso3', (k) => k === iso3);
  return cut ? buildRowsCsv(cut, cite, sources) : null;
}

/** A citation pattern of the meta: {version}, {doi_url} and {record_key} are filled; without a DOI the {doi_url} place is dropped. */
export function citeText(pattern: string, v: { version: string; doi: string | null; record_key?: string }): string {
  const url = v.doi ? `https://doi.org/${v.doi}` : '';
  return pattern.replace(/\{version\}/g, v.version).replace(/\{doi_url\}/g, url).replace(/\{record_key\}/g, v.record_key ?? '').replace(/\s+/g, ' ').trim();
}

/** Languages written from right to left (ISO 639-1) */
const RTL_LANGUAGES = new Set(['ar', 'fa', 'he', 'ur']);

/** The direction of a quoted phrase, by the language of the document; undefined keeps the direction of the page */
export function textDir(language: string | undefined): 'rtl' | undefined {
  return RTL_LANGUAGES.has((language || '').split('-')[0].toLowerCase()) ? 'rtl' : undefined;
}

export type CopyLink = { href: string; text: string };

/**
 * The other documents that report a statement: addresses separated by ";". Only http and https are links; the text of a
 * link is its domain, numbered from the second time the same domain appears.
 */
export function copyLinks(urls: string | undefined): CopyLink[] {
  const seen = new Map<string, number>();
  const out: CopyLink[] = [];
  for (const raw of (urls || '').split(';')) {
    const href = raw.trim();
    if (!/^https?:\/\//i.test(href)) continue;
    let host = '';
    try {
      host = new URL(href).hostname.replace(/^www\./, '');
    } catch {
      continue;
    }
    const k = (seen.get(host) ?? 0) + 1;
    seen.set(host, k);
    out.push({ href, text: k === 1 ? host : `${host} (${k})` });
  }
  return out;
}
