'use client';

import { Fragment, useCallback, useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import CopyButton from '@/components/CopyButton';
import { loadCsv } from '@/lib/csvLoad';
import { doiUrl } from '@/lib/format';
import { blockState, buildGroups, chartsOf, citeText, copyLinks, countryCsv, formatValue, missingEdgeIds, officialGroups, officialKind, parseTable, splitTemplate, statementsOf, textDir } from '@/lib/tableView';
import type { Chart, ChartPoint, Group, GroupKind, Row } from '@/lib/tableView';
import type { TableView } from '@/lib/data';

// The register block of the card of a country (SPEC_WEB_DCPOWER r2 5). The two tables the block reads are loaded once
// per session, when the block is first opened.

interface Loaded {
  summary: Row[];
  mentions: Row[];
  mentionsText: string;
}
const loadedCache = new Map<string, Promise<Loaded>>();

function loadTables(view: TableView): Promise<Loaded> {
  let p = loadedCache.get(view.dataset);
  if (!p) {
    const s = view.files.summary;
    const m = view.files.statements;
    if (!s || !m) return Promise.reject(new Error('the manifest has no url for the tables'));
    p = Promise.all([loadCsv(s.url), loadCsv(m.url)]).then(([st, mt]) => {
      const summary = parseTable(st);
      const mentions = parseTable(mt);
      const missing = missingEdgeIds(summary, mentions);
      if (missing.length) throw new Error(`min_ids / max_ids name statements that are not in the table: ${missing.join(', ')}`);
      return { summary, mentions, mentionsText: mt };
    });
    p.catch(() => loadedCache.delete(view.dataset));
    loadedCache.set(view.dataset, p);
  }
  return p;
}

const label = (view: TableView, col: string, v: string): string => view.value_labels[col]?.[v] ?? v;

/** A text with {names}: a name is replaced by a node (a value, or a link to a statement). */
function Fill({ text, values }: { text: string; values: Record<string, ReactNode> }) {
  return (
    <>
      {splitTemplate(text).map((p, i) => <Fragment key={i}>{typeof p === 'string' ? p : p.key in values ? values[p.key] : `{${p.key}}`}</Fragment>)}
    </>
  );
}

function Edge({ value, ids, onJump }: { value: string; ids: string[]; onJump: ((id: string) => void) | null }) {
  const shown = formatValue(value);
  if (!onJump || ids.length === 0) return <>{shown}</>;
  const link = (id: string, text: string) => (
    <a
      key={id}
      href={`#${id}`}
      onClick={(e) => {
        e.preventDefault();
        onJump(id);
      }}
    >
      {text}
    </a>
  );
  return (
    <>
      {link(ids[0], shown)}
      {ids.length > 1 && <sup className="ml-0.5 text-[10px]">{ids.slice(1).map((id, i) => <span key={id}>{i > 0 ? ' ' : ''}{link(id, `+${id}`)}</span>)}</sup>}
    </>
  );
}

/** The line of a group (SPEC 5 p. 4): by the kind of the group; with the official filter, the official range and no links. */
export function GroupLine({ view, g, official, onJump }: { view: TableView; g: Group; official: boolean; onJump: (id: string) => void }) {
  const t = view.texts;
  const r = g.row;
  const kind: GroupKind = official ? officialKind(g) : g.kind;
  const unit = r.unit_std;
  if (kind === 'no_year') return <p className="text-xs text-ink2">{t.card_group_no_year}</p>;
  if (official) {
    const vals = { period_year: g.period, target_year: r.target_year, official_min: formatValue(r.official_min), official_max: formatValue(r.official_max), unit_std: unit };
    const text = kind === 'single' ? t.card_group_single_official : kind === 'forecast' ? t.card_group_range_forecast_official : t.card_group_range_official;
    return <p className="text-sm text-ink"><Fill text={text} values={vals} /></p>;
  }
  if (kind === 'single') return <p className="text-sm text-ink"><Fill text={t.card_group_single} values={{ value: <Edge value={r.value_min} ids={g.minIds} onJump={onJump} />, unit_std: unit }} /></p>;
  const vals = {
    period_year: g.period,
    target_year: r.target_year,
    value_min: <Edge value={r.value_min} ids={g.minIds} onJump={onJump} />,
    value_max: <Edge value={r.value_max} ids={g.maxIds} onJump={onJump} />,
    unit_std: unit,
  };
  return <p className="text-sm text-ink"><Fill text={kind === 'forecast' ? t.card_group_range_forecast : t.card_group_range} values={vals} /></p>;
}

/** One statement of a group (SPEC 5 p. 6). Every quoted field is shown as published. */
export function Statement({ view, s, first, cite, showLang, showNote = false }: { view: TableView; s: Row; first: boolean; cite: string; showLang: boolean; showNote?: boolean }) {
  const t = view.texts;
  const lo = formatValue(s.value_low_std);
  const hi = formatValue(s.value_high_std);
  const std = lo === hi ? lo : `${lo}–${hi}`;
  const basis = s.power_basis === 'unspecified' || !s.power_basis ? null : label(view, 'power_basis', s.power_basis);
  const copies = Number(s.copies_seen);
  const links = copyLinks(s.copy_urls);
  const href = /^https?:\/\//.test(s.url) ? s.url : null;
  const originType = s.origin_type ? ` (${label(view, 'publisher_type', s.origin_type)})` : '';
  return (
    <li id={s.mention_id} className={`${first ? '' : 'border-t border-line pt-2'} scroll-mt-16 pb-2 text-xs text-ink2`}>
      <p className="text-sm text-ink">
        <strong dir="auto">{s.value_as_written}</strong>
        <span className="ml-2 text-xs text-ink2">{std} {s.unit_std}</span>
      </p>
      {basis ? <p>{t.card_field_basis}: {basis}</p> : s.power_basis === 'unspecified' && (s.dimension === 'power' || s.dimension === 'apparent_power') ? <p className="text-muted">{t.card_basis_unspecified}</p> : null}
      <p>{t.card_field_origin}: {s.origin_key}{originType}</p>
      {s.publisher && s.publisher !== s.origin_key && <p>{t.card_field_publisher}: <bdi>{s.publisher}</bdi></p>}
      {s.attributed_to && <p>{t.card_field_attributed}: <bdi>{s.attributed_to}</bdi></p>}
      {s.ref_period && s.ref_period !== 'unspecified' && <p>{t.card_field_period}: {s.ref_period}</p>}
      {s.target_year && <p>{t.card_field_target_year}: {s.target_year}</p>}
      {s.published_date && <p>{t.card_field_published}: {s.published_date}</p>}
      {(s.doc_title || href) && (
        <p className="break-words">
          {t.card_field_document}:{' '}
          {href ? <a href={href} target="_blank" rel="noopener noreferrer" dir="auto">{s.doc_title || href}</a> : <bdi>{s.doc_title}</bdi>}
        </p>
      )}
      {s.phrase && (
        <>
          {showLang && <p className="mt-1 text-[11px] text-muted">{t.card_quote_language}</p>}
          <blockquote lang={s.language || undefined} dir={textDir(s.language)} className="mt-1 border-l-4 border-line pl-2 text-ink">“{s.phrase}”</blockquote>
        </>
      )}
      {s.note_en && <p className="mt-1">{t.card_field_note}: {s.note_en}</p>}
      <p className="mt-1 text-muted">{label(view, 'verification', s.verification)}</p>
      {showNote && <p className="text-[11px] text-muted">{t.card_reviewed_note}</p>}
      {links.length > 0 ? (
        <p className="text-muted">
          {links.length < copies ? t.card_copies_links_partial.replace('{n}', String(copies)) : t.card_copies_links}{' '}
          {links.map((l, i) => (
            <Fragment key={i}>
              {i > 0 ? ', ' : ''}
              <a href={l.href} target="_blank" rel="noopener noreferrer">{l.text}</a>
            </Fragment>
          ))}
        </p>
      ) : (
        copies > 0 && <p className="text-muted">{copies === 1 ? t.card_copies_seen_one : t.card_copies_seen.replace('{n}', String(copies))}</p>
      )}
      <p className="mt-1 flex flex-wrap items-center gap-2">
        <span className="text-muted">{s.mention_id}</span>
        <CopyButton text={cite} label={t.card_cite} className="inline-flex items-center gap-1 rounded-md border border-line px-2 py-0.5 text-xs text-accent hover:bg-[#eef6f5]" />
      </p>
    </li>
  );
}

const W = 300;
const H = 104;
const PAD = { l: 40, r: 16, t: 8, b: 18 };
/** space between the axis and the first and last year, so a dot never sits on a label */
const INSET = 10;

/** Dots by year for one family (SPEC 5 p. 5): a filled dot is an official publisher, a vertical segment is a range; no lines, no trend. */
const SHAPE_SIZE = 3;
const NEUTRAL = '#6b6f76';
function shapeOf(scope: string, cx: number, cy: number, fill: string, stroke: string) {
  const r = SHAPE_SIZE;
  if (scope === 'ai_dc') return <rect x={cx - r * 0.95} y={cy - r * 0.95} width={r * 1.9} height={r * 1.9} transform={`rotate(45 ${cx} ${cy})`} fill={fill} stroke={stroke} strokeWidth={1.2} />;
  if (scope === 'all_dc') return <circle cx={cx} cy={cy} r={r} fill={fill} stroke={stroke} strokeWidth={1.2} />;
  return <rect x={cx - r * 0.85} y={cy - r * 0.85} width={r * 1.7} height={r * 1.7} fill={fill} stroke={stroke} strokeWidth={1.2} />;
}

function ChartView({ view, c, titles, color, onJump }: { view: TableView; c: Chart; titles: Map<string, string>; color: string; onJump: (id: string) => void }) {
  const t = view.texts;
  const xs = c.years;
  const x0 = xs[0];
  const x1 = xs[xs.length - 1];
  const top = Math.max(...c.points.map((p) => p.hi)) || 1;
  const px = (x: number) => PAD.l + INSET + ((x - x0) / (x1 - x0 || 1)) * (W - PAD.l - PAD.r - 2 * INSET);
  const py = (v: number) => H - PAD.b - (v / top) * (H - PAD.b - PAD.t);
  // several statements of one year stand side by side so no dot hides another
  const seen = new Map<number, number>();
  const spread = (xp: number, x: number) => {
    const n = c.points.filter((p) => p.x === x).length;
    const i = seen.get(x) ?? 0;
    seen.set(x, i + 1);
    return xp + (i - (n - 1) / 2) * 7;
  };
  const ticks = [0, top / 2, top];
  // year labels no closer than 24 units, so none overprints another; the list below holds every year
  const labelled = xs.reduce<number[]>((acc, x) => (acc.length === 0 || px(x) - px(acc[acc.length - 1]) >= 24 ? [...acc, x] : acc), []);
  const title = `${t.chart_y.replace('{unit_std}', c.unit)}; ${t.chart_x_year}`;
  // the same points as a list, by indicator: the text a screen reader reads
  const fams = [...new Set(c.points.map((p) => p.family))];
  // solid = a current figure, outline only = a forecast; circle = all data centers, diamond = AI data centers, square = any other scope
  const colorOf = (q: string) => view.quantity_colors?.[q] ?? NEUTRAL;
  const mark = (p: ChartPoint, cx: number, cy: number) => shapeOf(p.scope, cx, cy, p.forecast ? '#fff' : colorOf(p.quantity), colorOf(p.quantity));
  const scopes = ['all_dc', 'ai_dc', 'other'].filter((x) => c.points.some((p) => (x === 'other' ? p.scope !== 'all_dc' && p.scope !== 'ai_dc' : p.scope === x)));
  const order = Object.keys(view.value_labels?.quantity ?? {});
  const quantities = [...new Set(c.points.map((p) => p.quantity))].sort((a, b) => order.indexOf(a) - order.indexOf(b));
  return (
    <figure className="mt-2 rounded-md border border-line p-2">
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label={title}>
        <title>{title}</title>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={PAD.l} x2={W - PAD.r} y1={py(v)} y2={py(v)} stroke="#d9d6cf" strokeWidth={0.5} />
            <text x={PAD.l - 4} y={py(v) + 3} textAnchor="end" fontSize={8} fill="#6b6f76">{formatValue(String(Math.round(v * 10) / 10))}</text>
          </g>
        ))}
        {labelled.map((x) => (
          <text key={x} x={px(x)} y={H - 6} textAnchor="middle" fontSize={8} fill="#6b6f76">{x}</text>
        ))}
        {c.points.map((p) => {
          const cx = spread(px(p.x), p.x);
          return (
            <g key={p.id}>
              {p.hi > p.lo && <line x1={cx} x2={cx} y1={py(p.lo)} y2={py(p.hi)} stroke={colorOf(p.quantity)} strokeWidth={1.5} />}
              {mark(p, cx, py(p.hi > p.lo ? p.hi : p.lo))}
              {p.hi > p.lo && mark(p, cx, py(p.lo))}
              <title>{`${titles.get(p.family) ?? ''} · ${p.id}: ${formatValue(String(p.lo))}${p.hi > p.lo ? `–${formatValue(String(p.hi))}` : ''} ${c.unit}${p.forecast ? ` · ${t.chart_x_target_year} ${p.x}` : ''}`}</title>
            </g>
          );
        })}
      </svg>
      <div className="mt-1 text-[11px] text-ink2">
        <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="font-medium">{t.chart_legend_indicator_title}:</span>
          {quantities.map((q) => (
            <span key={q} className="inline-flex items-center gap-1">
              <svg width={10} height={10} viewBox="0 0 10 10" aria-hidden="true"><rect x={1} y={1} width={8} height={8} fill={colorOf(q)} /></svg>
              {label(view, 'quantity', q)}
            </span>
          ))}
        </p>
        <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
          {scopes.map((sc) => (
            <span key={sc} className="inline-flex items-center gap-1">
              <svg width={10} height={10} viewBox="0 0 10 10" aria-hidden="true">{shapeOf(sc, 5, 5, NEUTRAL, NEUTRAL)}</svg>
              {sc === 'all_dc' ? t.chart_legend_shape_all : sc === 'ai_dc' ? t.chart_legend_shape_ai : t.chart_legend_shape_other}
            </span>
          ))}
          <span className="inline-flex items-center gap-1">
            <svg width={10} height={10} viewBox="0 0 10 10" aria-hidden="true"><circle cx={5} cy={5} r={3} fill={NEUTRAL} stroke={NEUTRAL} strokeWidth={1.2} /></svg>
            {t.chart_legend_current}
          </span>
          <span className="inline-flex items-center gap-1">
            <svg width={10} height={10} viewBox="0 0 10 10" aria-hidden="true"><circle cx={5} cy={5} r={3} fill="#fff" stroke={NEUTRAL} strokeWidth={1.2} /></svg>
            {t.chart_legend_forecast}
          </span>
        </p>
      </div>
      <ul className="mt-1 text-[11px] text-ink2">
        {fams.map((f) => (
          <li key={f} className="mt-1">
            <span className="font-medium">{titles.get(f)}</span>
            {[...new Set(c.points.filter((p) => p.family === f).map((p) => p.x))].map((x) => (
              <span key={x} className="block">
                {c.points.some((p) => p.family === f && p.x === x && p.forecast) ? `${t.chart_x_target_year} ${x}` : x}:{' '}
                {c.points.filter((p) => p.family === f && p.x === x).map((p, i) => (
                  <span key={p.id}>
                    {i > 0 ? ', ' : ''}
                    <a href={`#${p.id}`} onClick={(e) => { e.preventDefault(); onJump(p.id); }}>{formatValue(String(p.lo))}{p.hi > p.lo ? `–${formatValue(String(p.hi))}` : ''}</a>
                  </span>
                ))}
              </span>
            ))}
          </li>
        ))}
      </ul>
    </figure>
  );
}

function familyTitle(view: TableView, g: Group): string {
  const r = g.row;
  const parts = [r.geo_scope === 'subnational' && r.region ? r.region : '', label(view, 'quantity', r.quantity), label(view, 'dc_scope', r.dc_scope), r.dimension ? label(view, 'dimension', r.dimension) : ''];
  return parts.filter(Boolean).join(' · ');
}

export function Body({ view, iso3, data }: { view: TableView; iso3: string; data: Loaded }) {
  const t = view.texts;
  const [official, setOfficial] = useState(false);
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [all, setAll] = useState<Set<string>>(new Set());
  const [jump, setJump] = useState<string | null>(null);
  const groups = useMemo(() => buildGroups(data.summary, data.mentions, iso3, view), [data, iso3, view]);
  const shown = useMemo(() => (official ? officialGroups(groups) : groups), [groups, official]);
  const off = official ? view.official_types : null;
  const titles = useMemo(() => new Map(shown.map((g) => [g.family, familyTitle(view, g)] as [string, string])), [shown, view]);
  const charts = useMemo(() => chartsOf(shown.map((g) => (official ? { ...g, statements: statementsOf(g, view.official_types) } : g)), view.official_types), [shown, official, view.official_types]);
  const color = view.colors[view.categories[0]] ?? '#7a1f64';
  const cite = (id: string) => citeText(view.citation.record_pattern, { version: view.version, doi: view.doi, record_key: id });
  const counts = view.countries[iso3];

  const groupOfId = useCallback((id: string) => groups.find((g) => g.statements.some((s) => s.mention_id === id)), [groups]);
  const onJump = useCallback(
    (id: string) => {
      const g = groupOfId(id);
      if (g) {
        setOpen((p) => new Set(p).add(g.id));
        setAll((p) => new Set(p).add(g.id));
      }
      setJump(id);
    },
    [groupOfId],
  );
  useEffect(() => {
    if (!jump) return;
    const el = document.getElementById(jump);
    if (el) el.scrollIntoView({ block: 'center' });
    setJump(null);
  }, [jump, open, all]);

  const toggle = (id: string) => setOpen((p) => { const n = new Set(p); if (n.has(id)) n.delete(id); else n.add(id); return n; });

  const download = () => {
    const csv = countryCsv(data.mentionsText, iso3, citeText(view.citation.text, { version: view.version, doi: view.doi }), [view.license.attribution_text]);
    if (!csv) return;
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
    a.download = `${view.dataset}-${iso3}-statements.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(a.href);
  };

  let langShown = false;
  let noteShown = false;
  let lastFamily = '';
  return (
    <div>
      {counts && <p className="text-xs text-ink2">{t.card_counts.replace('{n_mentions}', String(counts[1])).replace('{n_origins}', String(counts[2])).replace('{n_official}', String(counts[3]))}</p>}
      <p className="mt-2 text-xs text-ink2">{t.card_intro}</p>
      <label className="mt-3 flex min-h-[32px] items-center gap-2 text-sm text-ink">
        <input type="checkbox" checked={official} onChange={(e) => setOfficial(e.target.checked)} />
        {t.card_official_filter}
      </label>
      {official && shown.length === 0 && <p className="mt-2 text-xs text-ink2">{t.card_official_none}</p>}

      {charts.length > 0 && (
        <div className="mt-3">
          <p className="text-[11px] text-muted">{t.chart_caption}</p>
          {charts.map((c) => (
            <div key={c.key} className="mt-3">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">{[c.region, c.dimension ? label(view, 'dimension', c.dimension) : ''].filter(Boolean).join(' · ')}</h3>
              <ChartView view={view} c={c} titles={titles} color={color} onJump={onJump} />
            </div>
          ))}
        </div>
      )}

      <div className="mt-3">
        {shown.map((g) => {
          const head = g.family !== lastFamily;
          lastFamily = g.family;
          const sts = statementsOf(g, off);
          const isOpen = open.has(g.id) || sts.length === 1;
          const limit = view.groups_open;
          const list = all.has(g.id) ? sts : sts.slice(0, limit);
          return (
            <section key={g.id} className="border-t border-line py-2" aria-label={familyTitle(view, g)}>
              {head && <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">{familyTitle(view, g)}</h3>}
              <div className="mt-1 flex items-start justify-between gap-2">
                <GroupLine view={view} g={g} official={official} onJump={onJump} />
                {sts.length > 1 && (
                  <button type="button" className="shrink-0 text-xs text-accent hover:underline" aria-expanded={isOpen} onClick={() => toggle(g.id)}>
                    {sts.length}
                  </button>
                )}
              </div>
              {isOpen && (
                <ul className="mt-2">
                  {list.map((s, i) => {
                    const lang = !langShown && Boolean(s.phrase);
                    if (lang) langShown = true;
                    const note = !noteShown && s.verification === 'reviewed';
                    if (note) noteShown = true;
                    return <Statement key={s.mention_id} view={view} s={s} first={i === 0} cite={cite(s.mention_id)} showLang={lang} showNote={note} />;
                  })}
                  {!all.has(g.id) && sts.length > limit && (
                    <li><button type="button" className="text-xs text-accent hover:underline" onClick={() => setAll((p) => new Set(p).add(g.id))}>{t.card_show_all.replace('{n}', String(sts.length))}</button></li>
                  )}
                </ul>
              )}
            </section>
          );
        })}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-line pt-3 text-xs">
        <button type="button" className="rounded-md border border-line px-3 py-1 text-accent hover:bg-[#eef6f5]" onClick={download}>{t.card_download_csv}</button>
        {view.doi && <a href={doiUrl(view.doi) ?? undefined}>DOI {view.doi}</a>}
      </div>
    </div>
  );
}

/** Loads the tables when the block is first opened and shows the groups, or the failed line. */
function Loader({ view, iso3 }: { view: TableView; iso3: string }) {
  const [state, setState] = useState<{ status: 'loading' } | { status: 'failed' } | { status: 'ok'; data: Loaded }>({ status: 'loading' });
  useEffect(() => {
    let live = true;
    loadTables(view)
      .then((data) => live && setState({ status: 'ok', data }))
      .catch((e) => {
        console.error(`${view.dataset}:`, e);
        if (live) setState({ status: 'failed' });
      });
    return () => {
      live = false;
    };
  }, [view]);
  if (state.status === 'failed') return <p className="text-xs text-ink2">{view.texts.card_failed}</p>;
  if (state.status === 'loading') return <p className="text-xs text-muted" aria-live="polite">…</p>;
  return <Body view={view} iso3={iso3} data={state.data} />;
}

/**
 * The block of one table dataset in the card of a country, at country level. With statements, a plate that opens (and then
 * loads the tables); a country without statements gets one line, only while the layer is on.
 */
export default function TableBlock({ view, iso3, layerOn }: { view: TableView; iso3: string; layerOn: boolean }) {
  const st = blockState(view, iso3, layerOn);
  const [open, setOpen] = useState(layerOn);
  if (!st) return null;
  if (st.kind === 'line') {
    return (
      <div className="mt-3 rounded-md border border-line px-3 py-2">
        <p className="text-[13px] font-semibold leading-snug text-ink">{view.texts.card_block_title}</p>
        <p className="mt-1 text-xs text-ink2">{st.text}</p>
      </div>
    );
  }
  const color = view.colors[view.categories[0]] ?? '#7a1f64';
  return (
    <details className="group mt-3 overflow-hidden rounded-md border border-line" open={open} onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}>
      <summary className="flex cursor-pointer list-none items-center justify-between gap-2 px-3 py-2 text-white [&::-webkit-details-marker]:hidden" style={{ backgroundColor: color }}>
        <span className="text-[13px] font-semibold leading-snug">{view.texts.card_block_title}</span>
        <span aria-hidden className="text-xs transition-transform group-open:rotate-90">›</span>
      </summary>
      <div className="px-3 pb-3 pt-2">{open && <Loader view={view} iso3={iso3} />}</div>
    </details>
  );
}

