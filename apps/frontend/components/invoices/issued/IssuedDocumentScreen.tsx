'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { CheckCircle2 } from 'lucide-react';
import { TopBar } from '@/components/layout/TopBar';
import { isolateNumber } from '@/components/orders/OrderNumber';
import { DRAFT_KINDS, type DraftKind } from '@/lib/hooks/useDocumentDrafts';
import { DocumentEmailLauncher } from '../email/DocumentEmailLauncher';
import { useDocumentEmailSheet } from '../email/useDocumentEmailSheet';
import { DocumentShareLauncher } from '../share/DocumentShareLauncher';
import { useDocumentShare } from '../share/useDocumentShare';
import { IssuedActions } from './IssuedActions';
import { IssuedSummaryCard, type IssuedDocument } from './IssuedSummaryCard';
import { useIssuedActions } from './useIssuedActions';

interface IssuedDocumentScreenProps {
  kind: DraftKind;
  document: IssuedDocument;
}

/**
 * Écran qui suit l'émission d'une facture ou l'envoi d'un devis : le document est figé, mais rien n'est
 * encore parti chez le client. Le texte le dit, puis propose de l'envoyer par e-mail ou WhatsApp, de partager
 * ou télécharger le PDF, ou de copier son lien.
 */
export function IssuedDocumentScreen({ kind, document }: IssuedDocumentScreenProps) {
  const t = useTranslations('invoices.issued');
  const router = useRouter();
  const { route } = DRAFT_KINDS[kind];
  const actions = useIssuedActions(kind, document.id);
  const email = useDocumentEmailSheet(kind);
  const share = useDocumentShare(kind, document.id);
  return <>
    <TopBar title={t('title', { doc: kind })} back backLabel={t('back', { doc: kind })} onBack={() => router.push(route)} hideSearch />
    <div className="mx-auto flex w-full max-w-lg flex-col gap-5 px-4 pt-4 pb-8" data-issued-screen={kind}>
      <div className="flex flex-col items-center gap-2 text-center">
        <span className="grid size-14 place-items-center rounded-full bg-accent text-accent-foreground"><CheckCircle2 aria-hidden size={30} /></span>
        <p role="status" className="text-lg font-semibold">{t('headline', { doc: kind, number: isolateNumber(document.number) })}</p>
        <p className="text-sm text-muted-foreground">{t('hint', { doc: kind })}</p>
      </div>
      <IssuedSummaryCard document={document} />
      <IssuedActions actions={actions} share={share} onEmail={() => email.open()} />
      <Link href={`${route}/${document.id}`} className="min-h-11 self-center py-2 text-sm font-semibold text-primary" data-issued-open>{t('open', { doc: kind })}</Link>
    </div>
    <DocumentEmailLauncher sheet={email} document={document} />
    <DocumentShareLauncher share={share} />
  </>;
}
