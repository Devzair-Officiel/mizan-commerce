'use client';

import { useRouter } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { complianceQueryOptions, DRAFT_KINDS, draftError, useFinalizeDraft, type DraftKind } from '@/lib/hooks/useDocumentDrafts';
import { notify } from '@/lib/notify';

/**
 * « Émettre la facture » ou « Valider et envoyer » (devis), depuis l'aperçu du brouillon enregistré ;
 * le succès s'annonce sur l'écran suivant (`components/invoices/issued`).
 * La vérification affichée en tête de l'aperçu est celle que lit ce hook : un point bloquant
 * désactive l'action, les recommandations affichées sont acceptées en confirmant. Refus du serveur
 * (vérification changée entre-temps) : la liste affichée devient la sienne et rien ne part.
 */
export function useIssueFlow(kind: DraftKind, id: string) {
  const t = useTranslations('invoices.editor');
  const router = useRouter();
  const qc = useQueryClient();
  const { mutateAsync: finalize, isPending } = useFinalizeDraft(kind);
  const { route, done, keys } = DRAFT_KINDS[kind];
  const { data, isError, refetch } = useQuery(complianceQueryOptions(kind, id));
  const issues = data?.issues ?? null;
  const blocking = !issues || issues.some((i) => i.level === 'blocking');

  const issue = async () => {
    if (!issues || blocking) return;
    const acknowledged = issues.filter((i) => i.level === 'recommended').map((i) => i.code);
    try {
      const document = await finalize({ id, acknowledged });
      router.replace(done(document.id));
    } catch (err) {
      const { code, issues: refused } = draftError(err);
      if (code === 'compliance_blocking' || code === 'compliance_warnings') qc.setQueryData(keys.compliance(id), { issues: refused });
      else if (code === 'not_draft') router.replace(`${route}/${id}`);
      else notify.error(t('issue_error', { doc: kind }));
    }
  };

  return { issues, blocking, checkError: isError, retryCheck: refetch, issue, issuing: isPending };
}
