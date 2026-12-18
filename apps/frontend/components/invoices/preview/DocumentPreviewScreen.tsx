'use client';

import { useTranslations } from 'next-intl';
import { Palette } from 'lucide-react';
import { useIssueFlow } from '@/components/invoices/editor/useIssueFlow';
import { FloatingActionBar } from '@/components/layout/FloatingActionBar';
import { TopBar } from '@/components/layout/TopBar';
import { useBackOr } from '@/lib/hooks/useBackOr';
import { DRAFT_KINDS, type DraftDocument, type DraftKind } from '@/lib/hooks/useDocumentDrafts';
import { CustomizeLink } from './CustomizeLink';
import { PreviewActions } from './PreviewActions';
import { PreviewChecks } from './PreviewChecks';
import { PreviewPages } from './PreviewPages';

interface DocumentPreviewScreenProps {
  kind: DraftKind;
  draft: DraftDocument;
}

/**
 * Aperçu d'un brouillon avant émission (facture) ou envoi (devis) : la vérification en tête, puis le
 * document complet tel que le produira le serveur, sans numéro. « Modifier » ramène à l'éditeur
 * (brouillon conservé) ; « Personnaliser » ouvre les réglages de facture et revient ici.
 */
export function DocumentPreviewScreen({ kind, draft }: DocumentPreviewScreenProps) {
  const t = useTranslations('invoices.preview');
  const { route } = DRAFT_KINDS[kind];
  const back = useBackOr(`${route}/${draft.id}/edit`);
  const flow = useIssueFlow(kind, draft.id);
  const actions = { kind, blocking: flow.blocking, issuing: flow.issuing, onIssue: () => void flow.issue(), onEdit: back };

  return <>
    <TopBar title={t('title', { doc: kind })} back backLabel={t('back')} onBack={back} hideSearch />
    <div className="grid gap-4 px-4 pt-4 pb-28 lg:grid-cols-[minmax(0,1fr)_20rem] lg:items-start lg:pt-0 lg:pb-8">
      <div className="flex min-w-0 flex-col gap-4">
        <PreviewChecks kind={kind} id={draft.id} customer={draft.customer} issues={flow.issues} error={flow.checkError}
          onRetry={() => void flow.retryCheck()} />
        <div className="flex flex-wrap items-center justify-between gap-x-3">
          <p className="text-sm text-muted-foreground">{t('number_pending', { doc: kind })}</p>
          <CustomizeLink returnTo={`${route}/${draft.id}/preview`} className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-primary">
            <Palette size={16} aria-hidden />{t('customize')}
          </CustomizeLink>
        </div>
        <PreviewPages kind={kind} id={draft.id} />
      </div>
      <PreviewActions {...actions} variant="card" />
    </div>
    <FloatingActionBar><PreviewActions {...actions} variant="bar" /></FloatingActionBar>
  </>;
}
