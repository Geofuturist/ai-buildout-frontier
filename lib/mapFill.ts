// What colors the map, and the "National data" switch of the left panel (SPEC_WEB_national_switch_v1 2). There is at
// most one fill on the map, and the switch never disagrees with it: every change of either goes through nextFill().
// Pure: no layer ids, no country codes.
import { WORLD } from './layers';

/** A fill of a layer: the indicator that is on, and its country (or WORLD). */
export interface Fill {
  key: string;
  iso3: string;
}

export interface MapFill {
  /** the switch: a country that has its own data is colored with it when it is chosen */
  national: boolean;
  /** the fill of a layer that is on, or null */
  fill: Fill | null;
  /** the dataset of kind table whose colors are on, or null */
  table: string | null;
}

export type FillChange =
  /** A country was chosen. `own`: its own fill that turns on by default (null: it has none). `asked`: a fill the caller
   * wants (the layer of the card that was switched on) or carries over (the one that is on, when points are switched) */
  | { type: 'country'; own: Fill | null; asked?: Fill | null; iso3: string }
  /** the fill of a world layer was switched on */
  | { type: 'layer'; fill: Fill }
  /** the fill of a layer was switched off */
  | { type: 'layerOff' }
  /** the colors of a dataset of kind table were switched on (its name) or off (null) */
  | { type: 'table'; dataset: string | null }
  /** the switch itself. `own`: the own fill of the chosen country, null when none is chosen or it has none */
  | { type: 'switch'; on: boolean; own: Fill | null };

/** As the site opens: the switch is off and nothing is colored. */
export const NO_FILL: MapFill = { national: false, fill: null, table: null };

const isNational = (f: Fill | null) => f !== null && f.iso3 !== WORLD;

export function nextFill(s: MapFill, c: FillChange): MapFill {
  switch (c.type) {
    case 'country': {
      if (c.asked) return { national: isNational(c.asked), fill: c.asked, table: null };
      // the switch is off (so is it under a table), or the country has no data of its own: the map stays as it is
      if (!s.national || !c.own) return s;
      if (s.fill && (s.fill.iso3 === WORLD || s.fill.iso3 === c.iso3)) return s;
      return { national: true, fill: c.own, table: null };
    }
    case 'layer':
      return { national: isNational(c.fill), fill: c.fill, table: null };
    case 'layerOff':
      return { ...s, national: false, fill: null };
    case 'table':
      return c.dataset === null ? { ...s, table: null } : { national: false, fill: null, table: c.dataset };
    case 'switch':
      if (c.on) return { national: true, fill: c.own, table: null };
      return { ...s, national: false, fill: isNational(s.fill) ? null : s.fill };
  }
}
