'use client';

import Link from 'next/link';
import { useTranslations } from 'next-intl';
import { TopBar } from '@/components/layout/TopBar';
import { buttonVariants } from '@/components/ui/button';
import { DRAFT_KINDS, type DraftKind } from '@/lib/hooks/useDocumentDrafts';
import { cn } from '@/lib/utils';
import { IssuedDocumentScreen } from './IssuedDocumentScreen';
import type { IssuedDocument } from './IssuedSummaryCard';

interface IssuedGateProps {
  kind: DraftKind;
  /** `undefined` tant qu'il se charge ou s'il est introuvable. */
  document: (IssuedDocument & { status: string }) | undefined;
  loading: boolean;
}

/** Chargement, document introuvable ou encore brouillon (lien direct) : l'écran n'existe que pour un document émis. */
export function IssuedGate({ kind, document, loading }: IssuedGateProps) {
  const t = useTranslations('invoices.issued');
  const { route } = DRAFT_KINDS[kind];
  if (document && document.status !== 'draft') return <IssuedDocumentScreen kind={kind} document={document} />;
  return <><TopBar title={t('title', { doc: kind })} back backLabel={t('back', { doc: kind })} hideSearch />
    {loading ? <div className="mx-4 h-72 animate-pulse rounded-2xl bg-muted" />
      : document ? <div className="flex flex-col items-start gap-3 p-4">
        <p className="text-sm text-muted-foreground">{t('still_draft', { doc: kind })}</p>
        <Link href={`${route}/${document.id}/edit`} className={cn(buttonVariants(), 'h-11 rounded-full px-5')}>{t('resume', { doc: kind })}</Link></div>
        : <p role="alert" className="p-4 text-sm text-destructive">{t('not_found', { doc: kind })}</p>}
  </>;
}
