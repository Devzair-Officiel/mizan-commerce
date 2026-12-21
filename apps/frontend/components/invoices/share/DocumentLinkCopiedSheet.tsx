'use client';

import { useId } from 'react';
import { useTranslations } from 'next-intl';
import { FIELD_READONLY } from '@/components/form/fieldStyles';
import { BottomSheet } from '@/components/ui/BottomSheet';
import { Button } from '@/components/ui/button';
import type { DraftKind } from '@/lib/hooks/useDocumentDrafts';

/**
 * Après « Copier le lien » : ce que permet le lien (texte d'aide). Ouverte dès le geste : `result` vaut
 * `null` (squelette) tant que le lien se crée. Presse-papiers refusé : le lien s'affiche, sélectionné d'un
 * geste, pour être copié à la main.
 */
export function DocumentLinkCopiedSheet({ kind, result, onClose }: {
  kind: DraftKind; result: { url: string; copied: boolean } | null; onClose: () => void;
}) {
  const t = useTranslations('invoices.share');
  const inputId = useId();
  const state = result ? (result.copied ? 'yes' : 'no') : 'loading';
  return (
    <BottomSheet open onClose={onClose} title={result ? t('copied_title', { copied: state }) : t('copy')}>
      <div className="flex flex-col gap-4" data-share-copied={state}>
        {!result && <div className="h-11 animate-pulse rounded-xl bg-muted" aria-busy />}
        {result && !result.copied && <div className="flex flex-col gap-1.5">
          <label htmlFor={inputId} className="text-xs font-medium text-muted-foreground">{t('manual')}</label>
          <input id={inputId} readOnly value={result.url} dir="ltr" onFocus={(e) => e.currentTarget.select()} className={FIELD_READONLY} data-share-url />
        </div>}
        <p className="text-sm text-muted-foreground" data-share-help>{t('help', { doc: kind })}</p>
        <Button type="button" onClick={onClose} className="h-12 w-full rounded-full">{t('done')}</Button>
      </div>
    </BottomSheet>
  );
}
