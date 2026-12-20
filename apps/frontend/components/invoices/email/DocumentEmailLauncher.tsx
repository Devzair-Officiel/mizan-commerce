'use client';

import { useTranslations } from 'next-intl';
import { UpgradeSheet } from '@/components/subscription/UpgradeSheet';
import { DocumentEmailSheet, type EmailedDocument } from './DocumentEmailSheet';
import type { DocumentEmailSheetState } from './useDocumentEmailSheet';

/** La feuille d'envoi une fois ouverte, ou la carte de mise à niveau quand la formule ne permet pas l'envoi. */
export function DocumentEmailLauncher({ sheet, document }: { sheet: DocumentEmailSheetState; document: EmailedDocument }) {
  const t = useTranslations('invoices.email');
  return <>
    {sheet.target && <DocumentEmailSheet sheet={sheet} document={document} />}
    <UpgradeSheet open={sheet.locked} onClose={sheet.unlock} feature={sheet.kind === 'invoice' ? 'invoices' : 'quotes'} title={t('title')} />
  </>;
}
