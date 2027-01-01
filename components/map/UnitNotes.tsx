import { Fragment } from 'react';
import { fillTemplate } from '@/lib/indexCard';
import { contestedOf, splitTemplate } from '@/lib/unitNotes';
import type { NoteLink, UnitNotesData } from '@/lib/unitNotes';
import type { UnitRef } from './types';

/**
 * Right under the name of the unit, before any number, with or without records: first the areas of disputed control that
 * name the unit, then, for a country without a first level, the reason and its source (SPEC_WEB_BND_v0_5_0 §2.2, §2.5).
 */
export default function UnitNotes({ notes, unit, iso3, countryName }: { notes: UnitNotesData | undefined; unit: UnitRef; iso3: string; countryName: string }) {
  if (!notes) return null;
  const tx = notes.texts;
  const areas = contestedOf(notes, unit.unit_id);
  const none = unit.level === 0 ? notes.no_adm1[iso3] : undefined;
  if (areas.length === 0 && !none) return null;

  return (
    <div className="mt-2 space-y-2 break-words text-xs text-ink2">
      {areas.map((a, i) => (
        <div key={i} className="space-y-1">
          <p className="text-ink">{fillTemplate(a.extent === 'part' ? tx.card_contested_part : tx.card_contested, { label: a.label })}</p>
          <p>
            {splitTemplate(tx.card_contested_sources).map((piece, j) =>
              'text' in piece ? <Fragment key={j}>{piece.text}</Fragment> : <Links key={j} links={piece.key === 'source_control' ? a.control : a.claim} />,
            )}
          </p>
        </div>
      ))}
      {none && (
        <div className="space-y-1">
          <p>{fillTemplate(tx.card_no_adm1, { country: countryName.replace(/\.$/, '') })}</p>
          <p>{none.reason}</p>
          {none.links.length > 0 && (
            <p>
              {tx.card_no_adm1_source} <Links links={none.links} separator="; " />
            </p>
          )}
        </div>
      )}
    </div>
  );
}

function Links({ links, separator = ', ' }: { links: NoteLink[]; separator?: string }) {
  return (
    <>
      {links.map((l, i) => (
        <Fragment key={i}>
          {i > 0 && separator}
          <a href={l.href} target="_blank" rel="noopener noreferrer" className="text-accent underline">
            <bdi>{l.text}</bdi>
          </a>
        </Fragment>
      ))}
    </>
  );
}
