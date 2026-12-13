'use client';

import Link from 'next/link';
import CopyButton from '@/components/CopyButton';
import { doiUrl, formatBytes, isoDate } from '@/lib/format';
import { citeText } from '@/lib/tableView';
import type { TableView } from '@/lib/data';
import Shell from './Shell';

/** The (i) card of a dataset of kind table: what the meta says, with the license note in full. */
export default function TableInfo({ view, onClose }: { view: TableView; onClose: () => void }) {
  const cite = citeText(view.citation.text, { version: view.version, doi: view.doi });
  return (
    <Shell title={view.title} subtitle={`${view.dataset} v${view.version}`} onClose={onClose}>
      <p className="mt-2">{view.description}</p>
      <p className="mt-3"><strong>Coverage.</strong> {view.coverage.geography}</p>
      {view.coverage.known_gaps.length > 0 && (
        <>
          <p className="mt-3 font-semibold">Known gaps</p>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-ink2">
            {view.coverage.known_gaps.map((g) => <li key={g}>{g}</li>)}
          </ul>
        </>
      )}
      <p className="mt-3"><strong>Freshness.</strong> Data through {view.freshness.source_current_through ?? 'n/a'} · built {isoDate(view.freshness.built_at)}</p>
      <p className="mt-3"><strong>License.</strong> <a href={view.license.url}>{view.license.name}</a></p>
      <blockquote className="mt-1 border-l-4 border-line pl-3 text-xs text-ink2">{view.license.attribution_text}</blockquote>
      <p className="mt-2 text-xs text-ink2">{view.rights_note}</p>
      <p className="mt-3 text-xs text-ink2">{view.verification.method}</p>
      <ul className="mt-3 text-xs text-ink2">
        {view.tables.map((t) => t.files.csv && <li key={t.table_id}><a href={t.files.csv.url}>{t.table_id}.csv</a> · {formatBytes(t.files.csv.bytes)}</li>)}
      </ul>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <CopyButton text={cite} label="Cite this dataset" />
        <Link href="/data/">All files</Link>
      </div>
      {view.doi && <p className="mt-3 text-xs text-muted">DOI <a href={doiUrl(view.doi) ?? undefined}>{view.doi}</a></p>}
    </Shell>
  );
}
