'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import { useForm, useWatch } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useRouter } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { DRAFT_KINDS, useDraftCompliance, type DraftDocuments, type DraftKind } from '@/lib/hooks/useDocumentDrafts';
import { useInvoiceSettings } from '@/lib/hooks/useInvoiceSettings';
import type { Shop } from '@/lib/hooks/useShop';
import { notify } from '@/lib/notify';
import { editorDefaults, editorSchema, estimateTotals, type EditorValues } from './editorSchema';
import { useDraftAutosave } from './useDraftAutosave';

/**
 * État de l'éditeur (facture ou devis) : formulaire, enregistrement automatique, totaux estimés (taux du brouillon,
 * sinon celui qu'appliquera le serveur), recommandations restantes et « Prévisualiser ».
 */
export function useInvoiceEditor<K extends DraftKind>(kind: K, draft: DraftDocuments[K] | undefined, shop: Shop) {
  const t = useTranslations('invoices.editor');
  const router = useRouter();
  const { data: settings } = useInvoiceSettings();
  const schema = useMemo(() => editorSchema(t, kind), [t, kind]);
  const form = useForm<EditorValues>({ resolver: zodResolver(schema), mode: 'onChange', defaultValues: editorDefaults(draft, shop) });
  const { reset } = form;
  const onReload = useCallback((saved: DraftDocuments[K]) => reset(editorDefaults(saved, shop)), [reset, shop]);
  const autosave = useDraftAutosave(kind, form, draft, onReload);
  const { data: compliance } = useDraftCompliance(kind, autosave.id);
  const [leaving, setLeaving] = useState(false);
  const { route } = DRAFT_KINDS[kind];
  useFocusFromPreview(form);

  const [lines, discount, shipping, operation, days, customer, validity] = useWatch({
    control: form.control, name: ['lines', 'discount_amount', 'shipping_amount', 'operation_category', 'payment_terms_days', 'customer', 'validity_days'],
  });
  const taxRate = draft?.tax_rate ?? (settings?.invoice_vat_regime === 'exempt' ? '0' : shop.default_tax_rate);
  const totals = estimateTotals({ lines, discount_amount: discount, shipping_amount: shipping }, taxRate);
  const recommended = compliance?.issues.filter((i) => i.level === 'recommended').length ?? 0;

  const setCustomer = (id: string) => {
    form.setValue('customer', id, { shouldDirty: true });
    autosave.schedule();
  };

  /** Saisie valide (sinon : premier champ en erreur), enregistrée, puis aperçu du brouillon. */
  const preview = async () => {
    if (!(await form.trigger(undefined, { shouldFocus: true }))) {
      notify.error(t('preview_invalid', { doc: kind }));
      return;
    }
    setLeaving(true);
    const id = await autosave.flush();
    if (id) router.push(`${route}/${id}/preview`);
    else setLeaving(false);
  };

  /** « Personnaliser » : la saisie est enregistrée avant de partir ; retour à l'éditeur de ce brouillon. */
  const saveForLeave = async () => {
    const id = await autosave.flush();
    return id ? `${route}/${id}/edit` : null;
  };

  return { form, autosave, totals, taxRate, operation, days, validity, customer, recommended, leaving, setCustomer, preview, saveForLeave };
}

/** Arrivée par « Compléter » depuis l'aperçu (`?focus=lines` ou `customer`) : mène au champ, une fois. */
function useFocusFromPreview(form: ReturnType<typeof useForm<EditorValues>>) {
  useEffect(() => {
    const focus = new URLSearchParams(window.location.search).get('focus');
    if (focus !== 'lines' && focus !== 'customer') return;
    document.getElementById(`invoice-${focus}`)?.scrollIntoView({ block: 'start' });
    if (focus === 'lines') form.setFocus('lines.0.description');
  }, [form]);
}
