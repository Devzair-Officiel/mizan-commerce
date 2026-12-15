import type { OcrMatchingCandidate, OcrResult } from '@/lib/hooks/useOcr';
import type { PickedVariant } from './InvoiceLinePickerSheet';
import type { StockEntryForm, StockEntryValues } from './useStockEntryForm';

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/** Montant lu (« 28.000 ») au format du champ (« 28.00 ») ; `null` s'il est illisible ou hors bornes. */
export function readDecimal(value: string | null, digits: number, positive: boolean): string | null {
  const n = Number(value);
  if (value === null || value.trim() === '' || !Number.isFinite(n) || n < 0 || (positive && n === 0)) return null;
  return digits === 2 ? n.toFixed(2) : String(Number(n.toFixed(digits)));
}

/**
 * Lignes préremplies depuis la facture lue : quantité et prix (`prefill_*` de l'association, sinon
 * la ligne lue), texte lu, association trouvée et ligne ignorée d'office. Un stock commun n'a ni
 * quantité ni prix préremplis : la facture compte par conditionnement, le stock en kg.
 */
export function invoiceDefaults(result: OcrResult): StockEntryValues {
  const invoice = result.invoice;
  const matching = new Map((result.matching?.lines ?? []).map((line) => [line.invoice_line_index, line]));
  return {
    lines: (invoice?.lines ?? []).map((line, index) => {
      const association = matching.get(index)?.association ?? null;
      const pool = association?.is_stock_pool === true;
      const read = { quantity: readDecimal(line.quantity, 3, true) ?? '', price: readDecimal(line.unit_price, 2, false) ?? '' };
      return {
        variant: association?.variant_id ?? '',
        name: association?.product_name ?? '',
        packaging: association?.packaging_name ?? '',
        stock: null,
        pool,
        unit: association?.is_stock_pool ? association.unit : 'piece',
        quantity: pool ? '' : (association ? readDecimal(association.prefill_quantity, 3, true) : null) ?? (read.quantity || '1'),
        price: pool ? '' : (association ? readDecimal(association.prefill_unit_price, 2, false) : null) ?? read.price,
        invoiceIndex: index,
        readLabel: line.description.trim() || line.supplier_reference || '',
        readQuantity: read.quantity,
        readPrice: read.price,
        readTotal: readDecimal(line.line_total, 2, false) ?? '',
        ignored: matching.get(index)?.ignored === true,
      };
    }),
    supplier_name: (invoice?.supplier_name ?? '').slice(0, 255),
    invoice_number: (invoice?.invoice_number ?? '').slice(0, 100),
    invoice_date: invoice?.invoice_date && ISO_DATE.test(invoice.invoice_date) ? invoice.invoice_date : '',
  };
}

/** Suggestions de chaque ligne lue, par index de ligne de facture. */
export function invoiceCandidates(result: OcrResult): Map<number, OcrMatchingCandidate[]> {
  return new Map((result.matching?.lines ?? []).map((line) => [line.invoice_line_index, line.candidates]));
}

/**
 * Associe une ligne lue à un format. Stock commun : quantité et prix vides (la facture compte en
 * seaux, le stock en kg). Retour à un format compté : la quantité et le prix lus écrasent ceux
 * saisis pour le stock commun ; entre deux formats comptés, la saisie est gardée.
 */
export function associateLine(form: StockEntryForm, index: number, picked: PickedVariant): void {
  // Copie : `getValues` rend l'objet du formulaire, que les `setValue` ci-dessous modifient (`pool` compris).
  const line = { ...form.getValues(`lines.${index}`) };
  const opts = { shouldDirty: true } as const;
  form.setValue(`lines.${index}.name`, picked.name, opts);
  form.setValue(`lines.${index}.packaging`, picked.packaging, opts);
  form.setValue(`lines.${index}.pool`, picked.pool, opts);
  form.setValue(`lines.${index}.unit`, picked.pool ? picked.unit : 'piece', opts);
  if (picked.pool || line.pool) {
    const quantity = picked.pool ? '' : readDecimal(picked.prefill?.quantity ?? null, 3, true) ?? (line.readQuantity || '1');
    const price = picked.pool ? '' : readDecimal(picked.prefill?.price ?? null, 2, false) ?? line.readPrice;
    form.setValue(`lines.${index}.quantity`, quantity, opts);
    form.setValue(`lines.${index}.price`, price, opts);
  }
  form.setValue(`lines.${index}.variant`, picked.variant, { ...opts, shouldValidate: form.formState.isSubmitted });
}
