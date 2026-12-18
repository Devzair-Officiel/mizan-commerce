import { DRAFT_KINDS, type ComplianceIssue, type DraftKind } from '@/lib/hooks/useDocumentDrafts';
import { customizeHref } from '@/lib/returnPath';

/**
 * Où mène « Compléter » depuis l'aperçu : la fiche du client (SIREN), l'identité de la boutique
 * (nom), les réglages de facture (avec retour à l'aperçu), sinon le champ concerné dans l'éditeur.
 */
export function completeHref(kind: DraftKind, id: string, customer: string | null, issue: ComplianceIssue): string {
  const { route } = DRAFT_KINDS[kind];
  if (issue.code === 'customer_siren' && customer) return `/customers/${customer}/edit`;
  if (issue.code === 'seller_name') return '/settings';
  if (issue.target === 'invoice_settings') return customizeHref(`${route}/${id}/preview`);
  return `${route}/${id}/edit?focus=${issue.target === 'lines' ? 'lines' : 'customer'}`;
}
