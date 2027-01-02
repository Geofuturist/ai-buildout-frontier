// Types for generated/abf-data.json (written by scripts/web/fetch-data.mjs at build time) and the loaders.
// Server-side only (reads the file during the static build).
import fs from 'node:fs';
import path from 'node:path';

export interface FileRef {
  path: string;
  bytes: number;
  sha256: string;
  url: string;
  description?: string;
}

export interface LicenseInfo {
  id: string;
  name: string;
  url: string;
  family: 'public_domain' | 'attribution' | 'share_alike' | 'non_commercial' | 'none_stated';
  attribution_text: string;
}

export interface FieldDef {
  name: string;
  type: string;
  unit?: string;
  nullable?: boolean;
  description?: string;
  null_meaning?: { not_covered?: string | null; covered?: string | null } | string | null;
}

export interface SourceInfo {
  source_id: string;
  role: string;
  publisher: string;
  product: string;
  url: string;
  edition: string;
  current_through: string | null;
  license: LicenseInfo;
}

export interface Meta {
  schema_version: string;
  kind: 'layer' | 'boundaries';
  layer_id: string;
  title: string;
  title_ru?: string;
  description: string;
  level?: string;
  levels?: string[];
  fields: FieldDef[];
  sources: SourceInfo[];
  license: LicenseInfo;
  freshness: { source_current_through: string | null; source_cadence: string; built_at: string; next_check: string | null };
  coverage: { geography: string; iso3?: string | string[] | null; frame?: { iso3: string; level: string; country_name?: string } | null; n_units_frame: number | null; n_units_covered: number | null; n_records: number; known_gaps: string[] };
  release: { dataset: string; version: string; tag: string; doi: string | null; published_at: string };
  verification: {
    levels: Record<string, number>;
    method: string;
    sample_share: Record<string, number>;
    automated_checks: { id: string; description: string }[];
  };
  citation: { text: string; record_pattern: string };
  display?: {
    geometry_type?: string;
    value_field?: string;
    unit?: string;
    breaks?: number[];
    /** breaks are the LOWER bounds of the classes (1, 10, 100, 1000 -> 1-9, 10-99, 100-999, 1000+) */
    breaks_fixed?: boolean;
    zero_class?: boolean;
    /** point layers: the field that sets the size, its thresholds and (for a class field) the classes in order */
    size_field?: string;
    size_breaks?: number[];
    size_classes?: string[];
    legend_title?: string;
    legend_note?: string;
    legend_zero?: string;
    legend_unknown?: string;
    legend_point?: string;
    /** false: the layer is not a map item (not drawn, not in the layers panel); files, /data and citation stay (abf-dc 0.2.0) */
    map?: boolean;
    /** point layers of places: from `count_breaks[0]` records the place is a badge with the number in this field, below it a point by size_field */
    count_field?: string;
    /** lower bounds of the badge classes, increasing (2, 10 -> 2-9 and 10+) */
    count_breaks?: number[];
  /** words the layer is found by in the search (besides its title, source, topic, scope and levels) */
  tags?: string[];
    /** operator type of the place (abf-dc 0.2.0): the field that sets the colour of a point and its classes in the legend order; the last class beyond the palette is grey */
    color_field?: string;
    color_classes?: string[];
    /** group -> the column that counts the records of that group in a place (n_type_<group>): the filter by type */
    filter_fields?: Record<string, string>;
    legend_type_title?: string;
    legend_type_note?: string;
    legend_type_labels?: Record<string, string>;
    legend_type_filter_all?: string;
    legend_layer_note?: string;
    legend_count_classes?: string[];
    list_title?: string;
    list_note?: string;
    /** caption of the fan of records (a schematic layout, not positions) */
    fan_note?: string;
    tile_fields?: string[];
    home_bbox?: [number, number, number, number];
    /** panel topic; absent in older metas (then derived from the domain) */
    topic?: string;
    series?: string;
    /** filters by the value of a field of the object (abf-energy 0.1.0): `equals` one value at a time, `contains` any of the ticked codes */
    filters?: DisplayFilter[];
    /** text under the layer's legend while the map is zoomed out below `below` (smaller objects appear as you zoom in) */
    zoom_hint?: { below: number; text: string };
    /** window of an object made of the fields of the object itself: nothing is counted in the browser */
    popup?: PopupRow[];
    /** template of the window title, "{plant_name}" */
    popup_title?: string;
    /** size class (value of size_field) -> legend label */
    legend_size_labels?: Record<string, string>;
    /** shape of the point icons by the domain of the layer (content/site.json point_shapes, put here by fetch-data) */
    shape?: 'circle' | 'square';
    /** how the status of an object becomes a kind of icon (content/site.json status_styles, put here by fetch-data): by the value of `field`, or by the count columns that stand at 1; `labels`: kind -> legend line */
    status_style?: { field?: string; values?: Record<string, string>; counts?: [string, string][]; labels: Record<string, string>; rowFields?: Record<string, Record<string, string>> };
    /** class value -> colour (content/site.json type_colors, put here by fetch-data); a class without one takes the palette by its place */
    type_colors?: Record<string, string>;
    /** legend line of the frame that marks an approximate position */
    legend_approximate?: string;
    /** one line on the licence of the layer ("CC BY-NC 4.0 — non-commercial use only"): the layer window, Download, /data */
    license_note?: string;
    /** line for the strip under the map while the layer is on */
    map_attribution?: string;
  };
}

export interface DisplayFilterValue {
  value: string;
  label: string;
}

export interface DisplayFilter {
  field: string;
  mode: 'equals' | 'contains';
  default?: string | null;
  title?: string;
  note?: string;
  values: DisplayFilterValue[];
}

export interface PopupWhen {
  field: string;
  nonempty?: boolean;
  gt?: number;
  contains?: string;
  equals?: string | number | boolean;
  ne_field?: string;
}

export type PopupRow = { text: string; when?: PopupWhen } | { link: string; text: string; when?: PopupWhen };

export interface SourceLogo {
  file: string;
  alt: string;
  href: string;
}

export interface LayerEntry {
  dataset: string;
  layer_id: string;
  meta_id: string;
  title: string;
  domain: string;
  level: string;
  bbox: [number, number, number, number] | null;
  files: Record<string, FileRef>;
  extra_files: FileRef[];
  tiles: {
    url: string;
    source_layer: string;
    geometry_type: 'polygon' | 'line' | 'point';
    minzoom: number;
    maxzoom: number;
    fields: string[];
  };
}

export interface DatasetInfo {
  dataset: string;
  /** 'boundaries' when the metadata of the dataset have kind = boundaries, otherwise 'layers' */
  kind: 'boundaries' | 'layers' | 'index' | 'table';
  version: string;
  tag: string;
  doi: string | null;
  published_at: string;
  base_path: string;
  boundary_release: string | null;
  extra_files: FileRef[];
  source_archives: FileRef[];
}

export interface AttributionSource {
  source_id: string;
  role: string;
  publisher: string;
  product: string;
  url: string;
  edition: string;
  current_through: string | null;
  license: LicenseInfo;
  rights_basis_text: string;
  publication_mode: string;
  layers: string[];
}

/** one index of a manifest, as fetch-data reads it (scripts/web/index-manifest.mjs) */
export interface IndexSourceEntry {
  id: string;
  index_id: string;
  dataset: string;
  version: string;
  index_version: string | null;
  license: { id: string | null; name: string | null; url: string | null; family: string | null } | null;
  /** URL with {iso3} */
  country_url: string;
  adm0_other_url: string;
  meta: import('./indexCard').IndexSetMeta;
}

/** The territory index as the territory card reads it: the indexes of the manifests (index_sources) and the card texts; null while the pointer has none */
export interface IndexSource {
  sets: (IndexSourceEntry & { license_name: string })[];
  card: {
    title: string;
    /** the plate that folds the data of the country itself (national layers), and its colour */
    national_title?: string;
    national_color?: string;
    layer_titles: Record<string, string>;
    title_fields: string[];
    detail_fields: string[];
    list_max: number;
    /** colour of the plate of a layer of the index (layer_id -> #rrggbb) */
    layer_colors?: Record<string, string>;
    /** layers of the index that already give the card's records: the older value blocks of these layers are not shown (index layer_id -> layer_ids) */
    replaces?: Record<string, string[]>;
    texts: Record<string, any>;
  };
}

/**
 * A dataset of kind table as the site reads it (scripts/web/table-manifest.mjs; content/site.json table_views). The map
 * colors countries by `countries` (iso3 -> [category, n_mentions, n_origins, n_official]); the other two tables are loaded in
 * the browser from `files`.
 */
export interface TableView {
  dataset: string;
  version: string;
  doi: string | null;
  published_at: string;
  title: string;
  domain: string;
  description: string;
  license: LicenseInfo;
  rights_note: string;
  coverage: { geography: string; iso3?: string | string[] | null; n_units_frame: number | null; n_units_covered: number | null; n_records: number; known_gaps: string[] };
  freshness: { source_current_through: string | null; source_cadence: string; built_at: string; next_check: string | null };
  verification: { levels?: Record<string, number>; method: string; sample_share?: Record<string, number> };
  citation: { text: string; record_pattern: string };
  sources: SourceInfo[];
  fields: Record<string, { file: string; description: string; rows: number }>;
  map_table: string;
  summary_table: string;
  statements_table: string;
  category_field: string;
  categories: string[];
  /** category -> #rrggbb, or null for no fill */
  colors: Record<string, string | null>;
  /** category of a country without statements -> key of `texts` of the one line the card shows while the layer is on */
  empty_texts: Record<string, string>;
  official_types: string[];
  groups_open: number;
  /** colour of the marks of the charts by value of `quantity` */
  quantity_colors: Record<string, string>;
  value_labels: Record<string, Record<string, string>>;
  texts: Record<string, string>;
  countries: Record<string, [string, number, number, number]>;
  /** countries that have statements, sorted */
  statement_countries: string[];
  files: { summary?: { url: string; bytes: number }; statements?: { url: string; bytes: number } };
  tables: { table_id: string; rows: number; files: Record<string, FileRef> }[];
}

export interface AbfData {
  index: IndexSource | null;
  /** datasets of kind table, by dataset name */
  table_views: Record<string, TableView>;
  generated_at: string;
  channel: 'final' | 'dev';
  base_url: string;
  site_url: string;
  /** every dataset of the pointer, in pointer order */
  datasets: Record<string, DatasetInfo>;
  layers: LayerEntry[];
  metas: Record<string, Meta>;
  anchors: Record<string, string>;
  /** layer_id that is on when the map opens (content/site.json), or null */
  default_layer: string | null;
  /** ISO3 the site opens on (content/site.json default_view.country), or null for the world */
  default_country: string | null;
  /** zoom at which the selection level changes to ADM1 / ADM2 (never below the boundary tiles minzoom) */
  level_zoom: { ADM1: number; ADM2: number };
  /** below this zoom a click on the globe chooses the whole world (content/site.json world_zoom) */
  world_zoom: number;
  /** a click on a place with more records than this opens the list only, no fan (content/site.json fan_max) */
  fan_max: number;
  /** logos of sources (content/site.json source_logos): source_id -> file in public/, alt, link */
  source_logos: Record<string, SourceLogo>;
  /** texts of the Status block of the legend (content/site.json status_styles): title, note, lines of a source (layer_ids, optional kind) */
  /** territory indexes found in the manifests of the pointer (`indexes`); the card reads them (empty until an index is published) */
  index_sources: IndexSourceEntry[];
  status_legend: { title: string; note: string; lines: { layers: string[]; kind?: string; text: string }[] };
  /** unit_type_en of boundary_registry.csv by country and level, e.g. { USA: { ADM1: 'state' } } */
  unit_words: Record<string, Record<string, string>>;
  /** lines of the territory card about a unit that do not depend on the index (scripts/web/unit-notes.mjs) */
  unit_notes: import('./unitNotes').UnitNotesData;
  /** lines of the legend card about the map itself (content/site.json site_map_legend) */
  map_legend: { dashed_border: string; national_switch: string; national_hint: string };
  /** every country of the boundaries (name from units.csv) with its box [w, s, e, n] (e may exceed 180), for the search */
  countries: { iso3: string; name: string; bbox: [number, number, number, number] | null }[];
  attribution: { family: LicenseInfo['family']; sources: AttributionSource[] }[];
  warnings: string[];
}

let cache: AbfData | null = null;

export function getData(): AbfData {
  if (!cache) {
    const p = path.join(process.cwd(), 'generated', 'abf-data.json');
    if (!fs.existsSync(p)) throw new Error('generated/abf-data.json is missing: run "npm run fetch-data" (it runs automatically in "npm run build").');
    cache = JSON.parse(fs.readFileSync(p, 'utf8')) as AbfData;
  }
  return cache;
}

export function getMethodology(): string {
  return fs.readFileSync(path.join(process.cwd(), 'generated', 'methodology.md'), 'utf8');
}
