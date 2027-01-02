'use client';

import type { LayerFilters } from '@/lib/filters';
import 'maplibre-gl/dist/maplibre-gl.css';
import { Fragment, forwardRef, useCallback, useEffect, useImperativeHandle, useMemo, useRef, useState } from 'react';
import MapGL, { Layer, NavigationControl, Source } from 'react-map-gl/maplibre';
import type { MapLayerMouseEvent, MapRef } from 'react-map-gl/maplibre';
import type { MapGeoJSONFeature } from 'maplibre-gl';
import type { ExpressionSpecification } from 'maplibre-gl';
import { registerPmtiles } from './pmtiles';
import type { CardState, FanSpot, MapData, UnitRef } from './types';
import { levelNumber } from '@/lib/indicators';
import { onMap } from '@/lib/panel';
import { objectsAtSpot } from '@/lib/spots';
import { COLORS } from '@/lib/style';
import { borderLayers, isBasemapLost } from '@/lib/borders';
import { MODULES, MODULE_BY_TYPE } from './modules';
import { selectBoundaryLayers, selectDataLayers } from './select';

registerPmtiles();

const BEFORE = 'labels-start';
/** Fills of the frame go under the water of the basemap (border lines stay above it): the Natural Earth coast does not match the coast of the basemap, and a fill over the sea shows as a strip along the shore */
const UNDER_WATER = 'water';
const HIT = ['adm0-hit', 'adm1-hit', 'adm2-hit'];
/** strength of the grey fill under the pointer: one for every background */
const HOVER_OPACITY = 0.15;
const STYLE_URL = process.env.NEXT_PUBLIC_BASEMAP_STYLE || '/styles/abf-base.json';

export interface MapHandle {
  fitBounds: (bbox: [number, number, number, number]) => void;
  fitWorld: () => void;
  /** Fits the view to a unit using the boundary tiles that are loaded; false if none of its geometry is loaded. */
  fitUnit: (unitId: string, level: number) => boolean;
}

interface Props {
  data: MapData;
  /** the fill layer that is drawn (only one, of the chosen country), or 'none' */
  activeId: string;
  /** a data fill with its legend is drawn under the chosen unit: the translucent selection fill is left out so it does not change the colours */
  fillUnderSelection: boolean;
  overlays: Record<string, boolean>;
  /** the point or line record shown in the card, if any */
  selected: { layerId: string; key: string } | null;
  /** the chosen country and the level a click selects (0 country, 1 ADM1, 2 ADM2) */
  country: string | null;
  selectLevel: number;
  selectedUnit: UnitRef | null;
  /** level (0, 1, 2) at which plain polygons of the chosen country are drawn, when the indicator has no data there */
  neutralLevel: number | null;
  /** unit_ids drawn as plain polygons at neutralLevel */
  neutralIds: string[];
  /** countries with data: tinted on the start globe (no country chosen) */
  dataCountries: string[];
  /** a dataset of kind table colors countries: iso3 -> #rrggbb (countries without a color are not listed); null when it is off */
  tableFill: Record<string, string> | null;
  onSelect: (card: CardState) => void;
  onCountry: (iso3: string) => void;
  /** a click on the globe far out */
  onWorld: () => void;
  /** a click on a place with several records: where it is on the screen, for the fan; null when no fan is wanted */
  onFan: (f: FanSpot | null) => void;
  /** the whole world is chosen: every country gets the tint of a chosen unit */
  worldOn: boolean;
  /** the group chosen in the filter by type, or null */
  typeFilter: string | null;
  layerFilters: LayerFilters;
  onUnit: (u: UnitRef) => void;
  onZoom: (zoom: number) => void;
  onReady?: () => void;
  onFailed: (layerId: string) => void;
}

/** Opacity that is `on` where the feature state `key` is set and 0 elsewhere (constant expression: never reloads tiles). */
const FS_OPACITY = (key: string, on: number) => ['case', ['boolean', ['feature-state', key], false], on, 0] as ExpressionSpecification;

const MapCanvas = forwardRef<MapHandle, Props>(function MapCanvas({ data, activeId, fillUnderSelection, overlays, selected, country, selectLevel, selectedUnit, neutralLevel, neutralIds, dataCountries, tableFill, onSelect, onCountry, onUnit, onWorld, onFan, worldOn, typeFilter, layerFilters, onZoom, onReady, onFailed }, ref) {
  const mapRef = useRef<MapRef>(null);
  const [cursor, setCursor] = useState<string>('');

  const bnd = useMemo(() => {
    const all = selectBoundaryLayers(data);
    const by = (sl: string) => all.find((l) => l.tiles.source_layer === sl);
    return { adm0: by('adm0'), adm1: by('adm1'), adm2: by('adm2'), disputed: by('disputed_unassigned'), borders: by('land_borders') };
  }, [data]);

  // display.map = false: not a map item (its files stay in the downloads and on /data)
  const dataLayers = useMemo(() => selectDataLayers(data).filter((l) => onMap(data.metas[l.meta_id])), [data]);

  // layer_ids that are switched on: the active exclusive layer plus the ticked overlays
  const visible = useMemo(() => {
    const v = new Set<string>();
    for (const l of dataLayers) {
      if (MODULE_BY_TYPE[l.tiles.geometry_type].exclusive ? l.layer_id === activeId : overlays[l.layer_id]) v.add(l.layer_id);
    }
    return v;
  }, [dataLayers, activeId, overlays]);

  useImperativeHandle(ref, () => ({
    fitBounds: (b) => mapRef.current?.fitBounds([[b[0], b[1]], [b[2], b[3]]], { padding: 24, duration: 1200, maxZoom: 9 }),
    fitWorld: () => mapRef.current?.easeTo({ center: [-40, 30], zoom: 1.5, duration: 1200 }),
    fitUnit: (unitId, level) => {
      const sl = [bnd.adm0, bnd.adm1, bnd.adm2][level]?.tiles.source_layer;
      const map = mapRef.current?.getMap();
      if (!map || !sl) return false;
      const feats = map.querySourceFeatures('boundaries', { sourceLayer: sl, filter: ['==', ['get', 'unit_id'], unitId] });
      const pts: [number, number][] = [];
      const walk = (c: unknown) => {
        if (Array.isArray(c) && typeof c[0] === 'number') pts.push([(c as number[])[0], (c as number[])[1]]);
        else if (Array.isArray(c)) c.forEach(walk);
      };
      for (const f of feats) walk((f.geometry as { coordinates?: unknown }).coordinates);
      if (pts.length === 0) return false;
      // A unit with parts on both sides of the 180th meridian (e.g. islands beyond it) would be fitted as if it spanned the
      // whole world. The side with fewer vertices is moved by 360 degrees so the box is the real one (MapLibre accepts
      // longitudes beyond 180 in both directions).
      let lo = Infinity;
      let hi = -Infinity;
      let east = 0;
      for (const [px] of pts) {
        lo = Math.min(lo, px);
        hi = Math.max(hi, px);
        if (px > 0) east++;
      }
      const wrap = hi - lo > 180;
      const moveEast = wrap && east < pts.length - east;
      let b: number[] | null = null;
      for (const [px, y] of pts) {
        const x = wrap ? (moveEast ? (px > 0 ? px - 360 : px) : px < 0 ? px + 360 : px) : px;
        b = b ? [Math.min(b[0], x), Math.min(b[1], y), Math.max(b[2], x), Math.max(b[3], y)] : [x, y, x, y];
      }
      if (!b) return false;
      const bb = b as number[];
      mapRef.current?.fitBounds([[bb[0], bb[1]], [bb[2], bb[3]]], { padding: 40, duration: 1200 });
      return true;
    },
  }));

  // Clickable: overlay objects (points, lines) of the switched-on layers, then the invisible boundary fills of the
  // levels that exist. Polygon fills are not clickable themselves: a click chooses a unit of the selection level.
  const interactiveLayerIds = useMemo(
    () => [
      ...dataLayers.filter((l) => visible.has(l.layer_id) && !MODULE_BY_TYPE[l.tiles.geometry_type].exclusive).flatMap((l) => MODULE_BY_TYPE[l.tiles.geometry_type].hitLayerIds(l.layer_id)),
      ...(bnd.adm2 ? [HIT[2]] : []),
      ...(bnd.adm1 ? [HIT[1]] : []),
      ...(bnd.adm0 ? [HIT[0]] : []),
    ],
    [dataLayers, visible, bnd.adm0, bnd.adm1, bnd.adm2],
  );

  // What is under the pointer: an object of a switched-on overlay, a country, or a unit of the selection level
  // `peers`: every object of the same layer at the same spot, the clicked one included (a list is shown for 2 or more)
  type Target = { kind: 'record'; f: MapGeoJSONFeature; peers: MapGeoJSONFeature[] } | { kind: 'country'; iso3: string; unit: UnitRef } | { kind: 'unit'; unit: UnitRef } | null;
  const targetOf = useCallback(
    (all: MapGeoJSONFeature[]): Target => {
      const objects = all.filter((x) => x.source !== 'boundaries');
      const over = objects[0];
      if (over) {
        // Places (count_field) are one object per click. Other point layers: the objects at one spot are listed
        // (Epoch: up to 3 sites in one point). It is a list of tile objects, not a count.
        const meta = data.metas[data.layers.find((l) => l.layer_id === over.source)?.meta_id ?? ''];
        // Not a place: every object of the layer at this spot (one entry per record)
        const peers = meta?.display?.count_field ? [over] : objectsAtSpot(objects, over, MODULE_BY_TYPE.point.keyField);
        return { kind: 'record', f: over, peers };
      }
      const hits = all.filter((x) => x.source === 'boundaries' && typeof x.properties?.unit_id === 'string');
      if (hits.length === 0) return null; // the sea, a disputed area: nothing
      const iso3 = String(hits[0].properties?.iso3 ?? '');
      if (!iso3) return null;
      const ref = (f: MapGeoJSONFeature): UnitRef => ({ unit_id: String(f.properties?.unit_id), name: String(f.properties?.name ?? ''), level: levelNumber(String(f.properties?.level)) });
      const adm0 = hits.find((x) => x.properties?.iso3 === iso3 && levelNumber(String(x.properties?.level)) === 0) ?? hits[0];
      // A click in another country chooses that country; inside the chosen country it chooses a unit of the selection level
      if (iso3 !== country) return { kind: 'country', iso3, unit: ref(adm0) };
      const inCountry = hits.filter((x) => x.properties?.iso3 === iso3);
      const ok = inCountry.filter((x) => levelNumber(String(x.properties?.level)) <= selectLevel);
      const pick = ok.sort((a, b) => levelNumber(String(b.properties?.level)) - levelNumber(String(a.properties?.level)))[0] ?? inCountry[0];
      return { kind: 'unit', unit: ref(pick) };
    },
    [country, selectLevel, data.layers, data.metas],
  );

  const [hover, setHover] = useState<UnitRef | null>(null);

  // Feature ids of the boundaries are the unit_ids (promoteId), so the look of a unit is set by feature state:
  // immediate, no tile reload.
  const promoteId = useMemo(() => {
    const o: Record<string, string> = {};
    for (const b of [bnd.adm0, bnd.adm1, bnd.adm2]) if (b) o[b.tiles.source_layer] = 'unit_id';
    return o;
  }, [bnd]);
  const [ready, setReady] = useState(false);
  const applied = useRef(new Map<string, { sl: string; id: string; key: string; value: number | boolean | string }>());
  const desired = useMemo(() => {
    const out: { level: number; id: string; key: string; value: number | boolean | string }[] = [];
    // Countries with own layers stay marked whatever is chosen, so that the legend key always applies
    for (const id of dataCountries) out.push({ level: 0, id, key: 'datac', value: true });
    if (tableFill) for (const [id, color] of Object.entries(tableFill)) out.push({ level: 0, id, key: 'tfill', value: color });
    if (neutralLevel !== null) for (const id of neutralIds) out.push({ level: neutralLevel, id, key: 'neutral', value: true });
    if (selectedUnit) {
      out.push({ level: selectedUnit.level, id: selectedUnit.unit_id, key: 'sel', value: true });
      // translucent fill on a plain map; none over a data fill, whose colours (and legend) it would change
      out.push({ level: selectedUnit.level, id: selectedUnit.unit_id, key: 'tint', value: fillUnderSelection ? 0 : 0.34 });
    }
    // not over the chosen unit where it has the teal tint: the grey would only darken it. Over a data fill it has no tint,
    // and without the grey the pointer would get no answer there
    const onChosen = !fillUnderSelection && hover && selectedUnit && hover.level === selectedUnit.level && hover.unit_id === selectedUnit.unit_id;
    if (hover && !onChosen) out.push({ level: hover.level, id: hover.unit_id, key: 'hov', value: true });
    return out;
  }, [dataCountries, tableFill, neutralLevel, neutralIds, selectedUnit, hover, fillUnderSelection]);
  useEffect(() => {
    const map = mapRef.current?.getMap();
    if (!ready || !map || !map.getSource('boundaries')) return;
    const layerOf = (lvl: number) => [bnd.adm0, bnd.adm1, bnd.adm2][lvl]?.tiles.source_layer;
    const want = new Map<string, { sl: string; id: string; key: string; value: number | boolean | string }>();
    for (const d of desired) {
      const sl = layerOf(d.level);
      if (sl) want.set(`${sl}|${d.id}|${d.key}`, { sl, id: d.id, key: d.key, value: d.value });
    }
    for (const [k, a] of applied.current) {
      if (!want.has(k)) {
        map.removeFeatureState({ source: 'boundaries', sourceLayer: a.sl, id: a.id }, a.key);
        applied.current.delete(k);
      }
    }
    for (const [k, w] of want) {
      const a = applied.current.get(k);
      if (!a || a.value !== w.value) {
        map.setFeatureState({ source: 'boundaries', sourceLayer: w.sl, id: w.id }, { [w.key]: w.value });
        applied.current.set(k, w);
      }
    }
  }, [desired, ready, bnd]);
  const onMove = useCallback(
    (e: MapLayerMouseEvent) => {
      const t = targetOf(e.features ?? []);
      setCursor(t ? 'pointer' : '');
      const u = t && t.kind !== 'record' ? t.unit : null;
      setHover((prev) => (prev?.unit_id === u?.unit_id && prev?.level === u?.level ? prev : u));
    },
    [targetOf],
  );

  const onClick = useCallback(
    (e: MapLayerMouseEvent) => {
      const t = targetOf(e.features ?? []);
      onFan(null);
      // Far out the globe is one body: a click on it chooses the whole world
      if ((!t || t.kind !== 'record') && (mapRef.current?.getZoom() ?? 99) < data.world_zoom) {
        onWorld();
        return;
      }
      if (!t) return;
      if (t.kind === 'record') {
        if (t.peers.length > 1) {
          const key = MODULE_BY_TYPE.point.keyField;
          const items = t.peers.map((p) => ({ ...(p.properties as Record<string, unknown>) })).sort((a, b) => String(a[key]).localeCompare(String(b[key])));
          onSelect({ type: 'records', layerId: t.f.source, items });
        } else {
          const props = { ...(t.f.properties as Record<string, unknown>) };
          onSelect({ type: 'record', layerId: t.f.source, props });
          // A place with several records may open as a fan around its badge: the screen position of its point
          const d = data.metas[data.layers.find((l) => l.layer_id === t.f.source)?.meta_id ?? '']?.display;
          const n = Number(props[d?.count_field ?? '']);
          const g = t.f.geometry;
          if (d?.count_field && d.count_breaks && n >= d.count_breaks[0] && g.type === 'Point' && mapRef.current) {
            const pt = mapRef.current.project(g.coordinates as [number, number]);
            onFan({ layerId: t.f.source, props, x: pt.x, y: pt.y });
          }
        }
      } else if (t.kind === 'country') onCountry(t.iso3);
      else onUnit(t.unit);
    },
    [targetOf, onSelect, onCountry, onUnit, onWorld, onFan, data.world_zoom, data.metas, data.layers],
  );

  const layerIdSet = useMemo(() => new Set(data.layers.map((l) => l.layer_id)), [data]);
  // The description of the basemap did not come: borders are then drawn as the outlines of the units
  const [noBasemap, setNoBasemap] = useState(false);
  const ownSources = useMemo(() => new Set(['boundaries', ...layerIdSet]), [layerIdSet]);
  // Borders of a level: from the layer of lines when the boundaries have one, else the outlines of its polygons
  const borders = (level: 0 | 1, units: string) =>
    borderLayers(level, Boolean(bnd.borders), noBasemap).map((b) => (
      <Layer
        key={b.id}
        id={b.id}
        type="line"
        source-layer={b.from === 'lines' ? (bnd.borders?.tiles.source_layer ?? units) : units}
        beforeId={BEFORE}
        {...(b.minzoom === undefined ? {} : { minzoom: b.minzoom })}
        {...(b.filter ? { filter: b.filter } : {})}
        {...(b.visibility ? { layout: { visibility: b.visibility } } : {})}
        paint={b.paint}
      />
    ));
  const ctx = useMemo(() => ({ metas: data.metas, visible, selected, typeFilter, layerFilters, before: BEFORE, beforeFill: UNDER_WATER }), [data.metas, visible, selected, typeFilter, layerFilters]);

  return (
    <MapGL
      ref={mapRef}
      initialViewState={{ longitude: -40, latitude: 30, zoom: 1.5 }}
      projection="globe"
      mapStyle={STYLE_URL}
      style={{ width: '100%', height: '100%' }}
      attributionControl={false}
      interactiveLayerIds={interactiveLayerIds}
      cursor={cursor}
      onMouseMove={onMove}
      onMouseLeave={() => { setCursor(''); setHover(null); }}
      onClick={onClick}
      onMoveStart={() => onFan(null)}
      onLoad={() => {
        // Test hook, only in a build made with NEXT_PUBLIC_E2E=1 (never set on Vercel)
        if (process.env.NEXT_PUBLIC_E2E) (window as unknown as { __map?: unknown }).__map = mapRef.current?.getMap();
        setReady(true);
        onReady?.();
      }}
      onMove={(e) => onZoom(Math.round(e.viewState.zoom * 10) / 10)}
      onError={(e) => {
        const err = e as unknown as { sourceId?: string; tile?: unknown };
        if (err.sourceId && layerIdSet.has(err.sourceId)) onFailed(err.sourceId);
        else if (isBasemapLost(err, ownSources)) setNoBasemap(true);
      }}
    >
      <NavigationControl position="bottom-right" showCompass={false} />

      {/* 1. Fill layers: all mounted in a fixed order, only the active one is visible */}
      {MODULES.filter((m) => m.exclusive).map((m) => (
        <Fragment key={m.type}>{m.renderLayers(dataLayers.filter((l) => l.tiles.geometry_type === m.type), ctx)}</Fragment>
      ))}

      {/* 2. Boundaries: one PMTiles file, several source layers */}
      {bnd.adm0 && (
        <Source id="boundaries" type="vector" url={`pmtiles://${bnd.adm0.tiles.url}`} promoteId={promoteId}>
          {/* Shown through feature state only: a change of filter, layout or data-driven paint of a layer reloads and
              re-parses the tiles of the whole source, which made the highlight lag behind the card. */}
          {/* Start globe: countries with data in a grey tint (flat lists: <Source> passes its id to direct children only) */}
          <Layer
            id="data-countries"
            type="fill"
            source-layer={bnd.adm0.tiles.source_layer}
            beforeId={UNDER_WATER}
            paint={{ 'fill-color': COLORS.dataCountry, 'fill-opacity': FS_OPACITY('datac', 0.5) }}
          />
          {/* A dataset of kind table colors countries by the category of its table: the color is set by feature state, so a switch never reloads tiles */}
          <Layer
            id="table-fill"
            type="fill"
            source-layer={bnd.adm0.tiles.source_layer}
            beforeId={UNDER_WATER}
            paint={{
              'fill-color': ['coalesce', ['feature-state', 'tfill'], '#000000'] as ExpressionSpecification,
              'fill-opacity': ['case', ['==', ['typeof', ['feature-state', 'tfill']], 'string'], 1, 0] as ExpressionSpecification,
            }}
          />
          {/* Plain polygons of the level the map shows when the indicator has no data at that level */}
          {[bnd.adm0, bnd.adm1, bnd.adm2].flatMap((b, i) =>
            b
              ? [
                  <Layer
                    key={`neutral-${i}`}
                    id={`neutral-${i}`}
                    type="fill"
                    source-layer={b.tiles.source_layer}
                    beforeId={UNDER_WATER}
                    paint={{ 'fill-color': COLORS.neutralUnit, 'fill-opacity': FS_OPACITY('neutral', 1) }}
                  />,
                ]
              : [],
          )}
          {bnd.disputed && (
            <Layer
              id="disputed-fill"
              type="fill"
              source-layer={bnd.disputed.tiles.source_layer}
              beforeId={UNDER_WATER}
              paint={{ 'fill-color': COLORS.disputedFill }}
            />
          )}
          {bnd.disputed && (
            <Layer
              id="disputed-line"
              type="line"
              source-layer={bnd.disputed.tiles.source_layer}
              beforeId={BEFORE}
              paint={{ 'line-color': COLORS.disputedLine, 'line-width': 0.8, 'line-dasharray': [2, 2] }}
            />
          )}
          {bnd.disputed && (
            <Layer
              id="disputed-label"
              type="symbol"
              source-layer={bnd.disputed.tiles.source_layer}
              beforeId={BEFORE}
              minzoom={3}
              layout={{
                'text-field': ['concat', ['coalesce', ['get', 'label'], 'Disputed area'], '\n', 'Not assigned to any country'] as ExpressionSpecification,
                'text-font': ['Noto Sans Regular'],
                'text-size': 10,
                'text-max-width': 8,
              }}
              paint={{ 'text-color': '#52514e', 'text-halo-color': COLORS.surface, 'text-halo-width': 1.2 }}
            />
          )}
          {bnd.adm2 && (
            <Layer
              id="adm2-lines"
              type="line"
              source-layer={bnd.adm2.tiles.source_layer}
              beforeId={BEFORE}
              minzoom={5}
              paint={{ 'line-color': COLORS.surface, 'line-width': 0.4 }}
            />
          )}
          {bnd.adm1 && borders(1, bnd.adm1.tiles.source_layer)}
          {/* Invisible: nothing is recoloured; these only let a click choose a country or a unit */}
          {([bnd.adm0, bnd.adm1, bnd.adm2] as (typeof bnd.adm0)[]).map(
            (b, i) =>
              b && (
                <Layer key={HIT[i]} id={HIT[i]} type="fill" source-layer={b.tiles.source_layer} beforeId={BEFORE} paint={{ 'fill-opacity': 0 }} />
              ),
          )}
          {borders(0, bnd.adm0.tiles.source_layer)}
          {/* The whole world chosen: one translucent body */}
          <Layer
            id="world-tint"
            type="fill"
            source-layer={bnd.adm0.tiles.source_layer}
            beforeId={UNDER_WATER}
            layout={{ visibility: worldOn ? 'visible' : 'none' }}
            paint={{ 'fill-color': COLORS.selected, 'fill-opacity': 0.3 }}
          />
          {/* The chosen unit: a translucent fill (strength set by feature state), in the layer of its own level; no outline */}
          {[bnd.adm0, bnd.adm1, bnd.adm2].flatMap((b, i) =>
            b
              ? [
                  <Layer
                    key={`sel-tint-${i}`}
                    id={`sel-tint-${i}`}
                    type="fill"
                    source-layer={b.tiles.source_layer}
                    beforeId={UNDER_WATER}
                    paint={{ 'fill-color': COLORS.selected, 'fill-opacity': ['coalesce', ['feature-state', 'tint'], 0] as ExpressionSpecification }}
                  />,
                ]
              : [],
          )}
          {/* Hover: a translucent grey fill of the country or unit a click would choose now, over data fills too (it goes
              away with the pointer). No line: a polygon line runs along the coast and looks like a second shore. */}
          {[bnd.adm0, bnd.adm1, bnd.adm2].flatMap((b, i) =>
            b
              ? [
                  <Layer
                    key={`hov-fill-${i}`}
                    id={`hov-fill-${i}`}
                    type="fill"
                    source-layer={b.tiles.source_layer}
                    beforeId={UNDER_WATER}
                    paint={{ 'fill-color': COLORS.hover, 'fill-opacity': FS_OPACITY('hov', HOVER_OPACITY), 'fill-antialias': false }}
                  />,
                ]
              : [],
          )}
        </Source>
      )}

      {/* 3. Overlays: lines, then points (each geometry type has its own module) */}
      {MODULES.filter((m) => !m.exclusive).map((m) => (
        <Fragment key={m.type}>{m.renderLayers(dataLayers.filter((l) => l.tiles.geometry_type === m.type), ctx)}</Fragment>
      ))}
    </MapGL>
  );
});

export default MapCanvas;
