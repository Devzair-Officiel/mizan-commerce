'use client';

import { useState, type ReactNode } from 'react';
import Link from 'next/link';
import { useTranslations } from 'next-intl';
import { TopBar } from '@/components/layout/TopBar';
import { buttonVariants } from '@/components/ui/button';
import { useBackOr } from '@/lib/hooks/useBackOr';
import { DRAFT_KINDS, type DraftDocuments, type DraftKind } from '@/lib/hooks/useDocumentDrafts';
import { cn } from '@/lib/utils';

interface DraftGateProps<K extends DraftKind> {
  kind: K;
  draft: DraftDocuments[K];
  /** Éditeur ou aperçu, affiché pour un brouillon. */
  children: ReactNode;
}

/**
 * Brouillon ou non, décidé au chargement : le document terminé depuis l'aperçu (ou l'éditeur) ne le
 * démonte pas avant la redirection.
 */
export function DraftGate<K extends DraftKind>({ kind, draft, children }: DraftGateProps<K>) {
  const t = useTranslations('invoices.editor');
  const { route } = DRAFT_KINDS[kind];
  const back = useBackOr(route);
  const [editable] = useState(draft.status === 'draft');
  if (editable) return children;
  return <><TopBar title={t('title', { doc: kind })} back backLabel={t('back', { doc: kind })} onBack={back} hideSearch />
    <div className="flex flex-col items-start gap-3 p-4"><p className="text-sm text-muted-foreground">{t('not_draft', { doc: kind })}</p>
      <Link href={`${route}/${draft.id}`} className={cn(buttonVariants(), 'h-11 rounded-full px-5')}>{t('open_document', { doc: kind })}</Link></div></>;
}
