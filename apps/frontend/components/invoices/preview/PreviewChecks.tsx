'use client';

import Link from 'next/link';
import { useTranslations } from 'next-intl';
import { AlertTriangle, CircleAlert, CircleCheck } from 'lucide-react';
import type { ComplianceIssue, DraftKind } from '@/lib/hooks/useDocumentDrafts';
import { completeHref } from './completeHref';

interface PreviewChecksProps {
  kind: DraftKind;
  id: string;
  customer: string | null;
  /** `null` : vérification en cours de chargement. */
  issues: ComplianceIssue[] | null;
  error: boolean;
  onRetry: () => void;
}

const TONE = {
  blocking: { icon: CircleAlert, className: 'bg-red-500/10 text-red-700 dark:text-red-400' },
  recommended: { icon: AlertTriangle, className: 'bg-amber-500/10 text-amber-700 dark:text-amber-400' },
};

/**
 * Vérification avant émission (facture) ou envoi (devis), en tête de l'aperçu : un point bloquant
 * empêche l'émission, une recommandation se complète ou s'accepte en émettant. Chaque point mène là
 * où il se complète. Le texte n'affirme jamais une conformité légale.
 */
export function PreviewChecks({ kind, id, customer, issues, error, onRetry }: PreviewChecksProps) {
  const t = useTranslations('invoices.editor.check');
  if (error) return <div role="alert" className="flex flex-wrap items-center gap-3 rounded-2xl border border-border bg-card p-4 text-sm">
    <p className="min-w-0 flex-1">{t('load_error', { doc: kind })}</p>
    <button type="button" onClick={onRetry} className="min-h-11 font-semibold text-primary">{t('retry')}</button>
  </div>;
  if (!issues) return <div className="h-20 animate-pulse rounded-2xl bg-muted" aria-hidden />;
  const blocking = issues.some((i) => i.level === 'blocking');
  const intro = blocking ? 'intro_blocking' : issues.length ? 'intro_recommended' : 'intro_ready';
  return <section aria-labelledby="preview-checks-title" data-preview-checks={blocking ? 'blocking' : issues.length ? 'recommended' : 'ready'}
    className="flex flex-col gap-1 rounded-2xl border border-border bg-card p-4">
    <h2 id="preview-checks-title" className="flex items-center gap-2 text-base font-semibold">
      {!issues.length && <CircleCheck size={18} className="shrink-0 text-primary" aria-hidden />}{t('title', { doc: kind })}
    </h2>
    <p className="text-sm text-muted-foreground">{t(intro, { doc: kind })}</p>
    {!!issues.length && <ul className="mt-1 flex flex-col divide-y divide-border">
      {issues.map((issue) => {
        const { icon: Icon, className } = TONE[issue.level];
        return <li key={issue.code} data-issue={issue.code} data-level={issue.level} className="flex items-center gap-3 py-3">
          <span className={`grid size-9 shrink-0 place-items-center rounded-full ${className}`}><Icon size={18} aria-hidden /></span>
          <div className="min-w-0 flex-1">
            <p id={`preview-check-${issue.code}`} className="text-sm font-semibold">{t('issue_title', { code: issue.code })}</p>
            <p className="text-xs text-muted-foreground">{t('level', { level: issue.level })} · {t('issue_hint', { code: issue.code })}</p>
          </div>
          <Link href={completeHref(kind, id, customer, issue)} aria-describedby={`preview-check-${issue.code}`}
            className="inline-flex min-h-11 shrink-0 items-center px-1 text-[0.8125rem] font-semibold whitespace-nowrap text-primary">{t('complete')}</Link>
        </li>;
      })}
    </ul>}
  </section>;
}
