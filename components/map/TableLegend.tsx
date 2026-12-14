'use client';

import type { TableView } from '@/lib/data';

/**
 * Legend of the colors of a dataset of kind table (SPEC_WEB_DCPOWER r2 4): the labels of the categories and one line under
 * them. No numbers. A category without a color (null) is an empty outlined square.
 */
export default function TableLegend({ view }: { view: TableView }) {
  const labels = view.value_labels[view.category_field] ?? {};
  return (
    <div className="mx-1 mt-1 rounded-md border border-line bg-surface p-2">
      <p className="mb-2 text-sm font-semibold leading-tight text-ink">{view.title}</p>
      <ul className="space-y-1">
        {view.categories.map((c) => {
          const color = view.colors[c];
          return (
            <li key={c} className="flex items-center gap-2 text-xs text-ink">
              <span className="inline-block h-3 w-5 shrink-0 rounded-sm border" style={color ? { background: color, borderColor: color } : { background: 'transparent', borderColor: '#6b6f76' }} aria-hidden />
              {labels[c] ?? c}
            </li>
          );
        })}
      </ul>
      <p className="mt-2 text-xs text-ink2">{view.texts.layer_legend_note}</p>
    </div>
  );
}
