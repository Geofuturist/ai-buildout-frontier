// Lines of the territory card that come from the boundaries release, not from the index (SPEC_WEB_BND_v0_5_0 §2.2, §2.5).
// The tables are read at build time by scripts/web/unit-notes.mjs; this is what the browser gets and how it is chosen.

export interface NoteLink {
  href: string;
  text: string;
}

export interface ContestedRow {
  extent: 'whole' | 'part';
  label: string;
  control: NoteLink[];
  claim: NoteLink[];
}

export interface UnitNotesData {
  /** levels below the country that a country has in the boundaries ({ AAA: [1, 2] }); null when units.csv was not read */
  levels: Record<string, number[]> | null;
  /** countries with no first level and a published reason */
  no_adm1: Record<string, { reason: string; links: NoteLink[] }>;
  /** areas of disputed control: by_unit holds the indexes of the rows that name the unit */
  contested: { rows: ContestedRow[]; by_unit: Record<string, number[]> };
  texts: Record<string, string>;
}

/** What the boundaries say of one country */
export interface BoundaryFacts {
  adm1: boolean;
  adm2: boolean;
  /** a published reason why there is no first level (shown at the top of the card) */
  reason: boolean;
}

export function boundaryFacts(notes: UnitNotesData | undefined, iso3: string): BoundaryFacts | null {
  if (!notes?.levels) return null;
  const have = notes.levels[iso3] ?? [];
  return { adm1: have.includes(1), adm2: have.includes(2), reason: Boolean(notes.no_adm1[iso3]) };
}

/** rows of contested_areas.csv that name this unit, in the order of the table */
export function contestedOf(notes: UnitNotesData | undefined, unitId: string): ContestedRow[] {
  return (notes?.contested.by_unit[unitId] ?? []).map((i) => notes!.contested.rows[i]);
}

/**
 * The key of the line about a level that is missing, for the notes inside a plate of the index, or null.
 * `index` says which levels the index lays out for the country; `boundary` which levels the country has.
 * Without `boundary` (units.csv not read) the index is all there is.
 */
export function missingLevelKey(
  level: number,
  index: { adm1: boolean; adm2: boolean },
  boundary?: BoundaryFacts | null,
): 'card_adm1_not_indexed' | 'card_level_missing_adm1' | 'card_level_missing_adm2' | null {
  if (level === 0) {
    if (!boundary) return index.adm1 ? null : 'card_level_missing_adm1';
    // the units exist, the index did not split them
    if (boundary.adm1) return index.adm1 ? null : 'card_adm1_not_indexed';
    // no units: the reason at the top of the card says so; without one, the former line stays
    return boundary.reason ? null : 'card_level_missing_adm1';
  }
  if (level === 1) return (boundary ? boundary.adm2 : index.adm2) ? null : 'card_level_missing_adm2';
  return null;
}

/** A template split at its {placeholders}: text pieces and the keys between them, in order */
export function splitTemplate(template: string): ({ text: string } | { key: string })[] {
  return template
    .split(/(\{\w+\})/)
    .filter(Boolean)
    .map((s) => (/^\{\w+\}$/.test(s) ? { key: s.slice(1, -1) } : { text: s }));
}
