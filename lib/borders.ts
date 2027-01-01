// Border lines of the map (SPEC_WEB_BND_v0_5_0 §2.1). A boundaries release with a layer of lines (shared borders, no
// coast) is drawn from it, so no second coastline runs next to the one of the basemap. Without that layer, and when the
// basemap did not come, borders are the outlines of the unit polygons.
import type { FilterSpecification } from 'maplibre-gl';
import { COLORS } from './style';

export interface BorderLayer {
  id: string;
  /** 'lines' = the source layer of borders, 'units' = the polygons of the level */
  from: 'lines' | 'units';
  minzoom?: number;
  filter?: FilterSpecification;
  /** undefined: no layout is set at all (the layer is always shown) */
  visibility?: 'visible' | 'none';
  paint: { 'line-color': string; 'line-width': number; 'line-dasharray'?: number[] };
}

const STYLE = {
  0: { id: 'adm0', level: 'ADM0', color: COLORS.adm0, width: 1, minzoom: undefined },
  1: { id: 'adm1', level: 'ADM1', color: COLORS.adm1, width: 0.8, minzoom: 3 },
} as const;

/** dashes of a disputed stretch, as on the outline of the areas that belong to no country */
export const DISPUTED_DASH = [2, 2];

/** The map layers of one level of borders, in drawing order. */
export function borderLayers(level: 0 | 1, hasLines: boolean, noBasemap: boolean): BorderLayer[] {
  const s = STYLE[level];
  const paint = { 'line-color': s.color, 'line-width': s.width };
  const zoom = s.minzoom === undefined ? {} : { minzoom: s.minzoom };
  if (!hasLines) return [{ id: `${s.id}-lines`, from: 'units', ...zoom, paint }];
  const shown = noBasemap ? ('none' as const) : ('visible' as const);
  const ofLevel = ['==', ['get', 'level'], s.level];
  return [
    { id: `${s.id}-lines`, from: 'lines', ...zoom, visibility: shown, filter: ['all', ofLevel, ['!=', ['get', 'disputed'], true]] as unknown as FilterSpecification, paint },
    { id: `${s.id}-lines-disputed`, from: 'lines', ...zoom, visibility: shown, filter: ['all', ofLevel, ['==', ['get', 'disputed'], true]] as unknown as FilterSpecification, paint: { ...paint, 'line-dasharray': DISPUTED_DASH } },
    // the outlines stay in place, hidden, so that showing them later does not change the order of the layers
    { id: `${s.id}-outline`, from: 'units', ...zoom, visibility: noBasemap ? 'visible' : 'none', paint },
  ];
}

/**
 * True when the description of a basemap source did not come: an error of a source that is not one of ours (the
 * boundaries or a data layer) and that is not about a single tile.
 */
export function isBasemapLost(error: { sourceId?: string; tile?: unknown }, ownSources: Set<string>): boolean {
  return Boolean(error.sourceId) && !ownSources.has(error.sourceId as string) && !error.tile;
}
