import type { AbfData } from '@/lib/data';

/** What the server page passes to the client map (no attribution, no warnings). */
export type MapData = Pick<AbfData, 'channel' | 'layers' | 'metas' | 'anchors' | 'datasets' | 'default_layer' | 'default_country' | 'level_zoom' | 'world_zoom' | 'fan_max' | 'source_logos' | 'status_legend' | 'index' | 'unit_words' | 'unit_notes' | 'map_legend' | 'countries' | 'table_views'>;

/** A unit chosen on the map: level 0 is the country itself (unit_id = its ISO3 code). */
export interface UnitRef {
  unit_id: string;
  name: string;
  level: number;
}

export type CardState =
  | { type: 'record'; layerId: string; props: Record<string, unknown> }
  /** several objects of one point layer at the same spot (Epoch: up to 3 sites): the card lists them all */
  | { type: 'records'; layerId: string; items: Record<string, unknown>[] }
  | { type: 'layer'; layerId: string }
  /** the card of a dataset of kind table (its name) */
  | { type: 'table'; dataset: string }
  | null;

/** A place with several records that was clicked: its point on the screen (px in the map container), for the fan. */
export interface FanSpot {
  layerId: string;
  props: Record<string, unknown>;
  x: number;
  y: number;
}
