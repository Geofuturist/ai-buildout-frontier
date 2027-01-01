// What the territory card says about a unit beyond its records, computed at build time from the tables of the boundaries
// release (SPEC_WEB_BND_v0_5_0 §2). Pure functions: the caller reads the files, these take parsed rows. No country, dataset
// or place is named here. Every table is optional: when a release lacks it, the site behaves as it did without it.

const http = /^https?:\/\//i;

/** "0.5.0" of unit_changes_v050.csv (one digit per part of the version), or null when the name is not such a file. */
export function changesVersion(name) {
  const m = /^unit_changes_v(\d)(\d)(\d)\.csv$/.exec(name);
  return m ? `${m[1]}.${m[2]}.${m[3]}` : null;
}

/** [major, minor, patch] of "0.3.0" or "abf-boundaries-v0.3.0", or null. */
export function versionParts(s) {
  const m = /(?:^|-v)(\d+)\.(\d+)\.(\d+)$/.exec(s || '');
  return m ? [Number(m[1]), Number(m[2]), Number(m[3])] : null;
}

const newer = (a, b) => {
  for (let i = 0; i < 3; i++) if (a[i] !== b[i]) return a[i] > b[i];
  return false;
};

/**
 * Units an index does not lay out although it lays out the first level of their country (SPEC §2.3): the unit is in the
 * changes of a boundaries version newer than the one the index was built on, and it is new, or its territory changed, or
 * its source changed and the area differs by `threshold` percent or more.
 *
 * Only countries with levels_by_country.adm1 = true are kept: a country the index does not split is handled by its level,
 * and a country that is not in levels_by_country has no records, so "0" is true for it.
 *
 * @param {{version: string, rows: Record<string, string>[]}[]} changes one entry per unit_changes file
 * @param {string|null} boundaryRelease boundary_release of the index
 * @param {Record<string, {adm1: boolean}>} levels levels_by_country of the index
 * @param {number} threshold percent
 * @returns {string[]} unit_ids, sorted
 */
export function notSplitUnits(changes, boundaryRelease, levels, threshold) {
  const built = versionParts(boundaryRelease);
  if (!built) return [];
  const out = new Set();
  for (const { version, rows } of changes) {
    const v = versionParts(version);
    if (!v || !newer(v, built)) continue;
    for (const r of rows) {
      const hit =
        r.change === 'added' ||
        r.change === 'territory_changed' ||
        (r.change === 'source_changed' && r.area_diff_pct !== '' && Number(r.area_diff_pct) >= threshold);
      if (hit && levels[r.unit_id.split('-')[0]]?.adm1 === true) out.add(r.unit_id);
    }
  }
  return [...out].sort();
}

/** Name of the site in a URL, without "www."; the URL itself when it cannot be read. */
export function hostOf(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return url;
  }
}

/** Addresses of one cell ("a;b;c"); anything that is not http(s) is left out. */
export const urlsOf = (cell) => String(cell || '').split(';').map((u) => u.trim()).filter((u) => http.test(u));

/** Links of one cell with the same text are told apart by a number: "site (1), site (2)" (SPEC §2.5). */
const numbered = (links) => {
  const total = {};
  const seen = {};
  for (const l of links) total[l.text] = (total[l.text] || 0) + 1;
  return links.map((l) => (total[l.text] > 1 ? { ...l, text: `${l.text} (${(seen[l.text] = (seen[l.text] || 0) + 1)})` } : l));
};

/**
 * Links of a reason (SPEC §2.2): with one address the whole source_en is its text; with several, each takes its own part
 * of source_en (split at "; ") when the numbers agree, and the site name otherwise.
 */
export function reasonLinks(sourceEn, sourceUrl) {
  const urls = urlsOf(sourceUrl);
  const title = String(sourceEn || '').trim();
  const parts = urls.length === 1 ? [title] : title.split('; ');
  const own = parts.length === urls.length;
  return urls.map((href, i) => ({ href, text: (own && parts[i]) || hostOf(href) }));
}

/** iso3 of the countries that have units of each level, from units.csv: { AAA: [1, 2] } (levels below the country only). */
export function boundaryLevels(units) {
  const out = {};
  for (const r of units) {
    const lvl = r.level === 'ADM1' ? 1 : r.level === 'ADM2' ? 2 : 0;
    if (!lvl) continue;
    const have = (out[r.iso3] = out[r.iso3] || []);
    if (!have.includes(lvl)) have.push(lvl);
  }
  return out;
}

/**
 * Why a country has no first level (adm1_status.csv): only for countries with no ADM1 unit in units.csv and with a reason.
 * @returns {Record<string, {reason: string, links: {href: string, text: string}[]}>}
 */
export function noFirstLevel(status, levels) {
  const out = {};
  for (const r of status) {
    if (!r.iso3 || !r.reason_en || levels[r.iso3]?.includes(1)) continue;
    out[r.iso3] = { reason: r.reason_en, links: reasonLinks(r.source_en, r.source_url) };
  }
  return out;
}

/**
 * Areas of disputed control by unit (contested_areas.csv, SPEC §2.5). A row applies only to the units it names in
 * frame_unit_ids. Without the column extent every row is "whole".
 * @returns {{rows: object[], by_unit: Record<string, number[]>}} a row is kept once; by_unit holds its index
 */
export function contestedAreas(table) {
  const rows = [];
  const byUnit = {};
  const links = (cell) => numbered(urlsOf(cell).map((href) => ({ href, text: hostOf(href) })));
  for (const r of table) {
    const ids = String(r.frame_unit_ids || '').split(';').map((x) => x.trim()).filter(Boolean);
    if (ids.length === 0 || !r.label) continue;
    const i = rows.push({ extent: r.extent === 'part' ? 'part' : 'whole', label: r.label, control: links(r.source_control), claim: links(r.source_claim) }) - 1;
    for (const id of ids) (byUnit[id] = byUnit[id] || []).push(i);
  }
  return { rows, by_unit: byUnit };
}

/** Word of a level by country from boundary_registry.csv: level_name_en, else unit_type_en (SPEC §2.4). */
export function unitWordsOf(registry) {
  const out = {};
  for (const r of registry) {
    const word = r.level_name_en || r.unit_type_en;
    if (!r.iso3 || !r.level || !word) continue;
    (out[r.iso3] = out[r.iso3] || {})[r.level] = word;
  }
  return out;
}
