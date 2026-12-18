'use client';

import { useTranslations } from 'next-intl';
import { Button } from '@/components/ui/button';
import type { DraftKind } from '@/lib/hooks/useDocumentDrafts';

interface PreviewActionsProps {
  kind: DraftKind;
  /** Un point bloquant, ou vérification pas encore lue : l'émission attend. */
  blocking: boolean;
  issuing: boolean;
  onIssue: () => void;
  /** Retour à l'éditeur, brouillon conservé. */
  onEdit: () => void;
  /** `card` : colonne latérale (desktop) ; `bar` : barre flottante (mobile). */
  variant: 'card' | 'bar';
}

/** « Émettre la facture » ou « Valider et envoyer » (devis), et « Modifier ». */
export function PreviewActions({ kind, blocking, issuing, onIssue, onEdit, variant }: PreviewActionsProps) {
  const t = useTranslations('invoices.preview');
  // `flex-1` dans la barre (ligne) seulement : dans la carte (colonne), il écraserait la hauteur du bouton.
  const issue = <Button type="button" className={`h-11 rounded-full px-5 ${variant === 'bar' ? 'flex-1' : ''}`} disabled={blocking || issuing} onClick={onIssue}
    data-preview-issue>{t('issue', { doc: kind })}</Button>;
  const edit = <Button type="button" variant="outline" className="h-11 rounded-full px-5" disabled={issuing} onClick={onEdit}
    data-preview-edit>{t('edit')}</Button>;
  if (variant === 'bar') return <div className="flex w-full items-center gap-2">{edit}{issue}</div>;
  return <div className="flex flex-col gap-3 rounded-2xl border border-border bg-card p-4 max-lg:hidden lg:sticky lg:top-20">
    <p className="text-sm text-muted-foreground">{t('final_hint', { doc: kind })}</p>
    {issue}
    {edit}
  </div>;
}
