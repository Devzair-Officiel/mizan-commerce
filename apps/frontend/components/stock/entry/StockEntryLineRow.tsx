'use client';

import { useTranslations } from 'next-intl';
import { StockVariantCell } from '../StockVariantCell';
import { EntryPriceField } from './EntryPriceField';
import { EntryQuantityField } from './EntryQuantityField';
import { EntryRemoveButton } from './EntryRemoveButton';
import { EntryStockChange } from './EntryStockChange';
import { InvoiceIgnoredLine } from './InvoiceIgnoredLine';
import { InvoiceLineArticle } from './InvoiceLineArticle';
import { InvoiceLineStateBadge } from './InvoiceLineStateBadge';
import { InvoicePoolHint } from './InvoicePoolHint';
import { currencySymbol, type StockEntryLineProps } from './stockEntryLineTypes';
import { useEntryLine } from './useEntryLine';

const CELL = 'px-4.5 py-3 align-middle';

/** Ligne du tableau d'entrée (desktop). */
export function StockEntryLineRow({ form, index, currencyCode, invoice, autoFocusQuantity, onRemove }: StockEntryLineProps) {
  const t = useTranslations('stock.common');
  const { line, label, added, total } = useEntryLine(form, index, currencyCode);
  if (invoice && line.ignored) return <InvoiceIgnoredLine form={form} index={index} label={label} readLabel={line.readLabel} total={total} layout="row" />;

  return (
    <tr className="border-t border-border">
      <td className={`${CELL} max-w-64`}>
        {invoice
          ? <InvoiceLineArticle form={form} index={index} candidates={invoice.candidates} currencyCode={currencyCode} />
          : <StockVariantCell productName={line.name} packagingName={line.packaging} stockPool={line.pool} />}
      </td>
      {invoice ? (
        <>
          <td className={CELL}><InvoiceLineStateBadge state={line.variant !== '' ? 'associated' : 'to_associate'} /></td>
          <td className={`${CELL} max-w-48`}>
            <span dir="auto" className="block truncate font-mono text-[0.8125rem] text-muted-foreground">{line.readLabel}</span>
            <InvoicePoolHint form={form} index={index} currencyCode={currencyCode} />
          </td>
        </>
      ) : (
        <td className={CELL}><EntryStockChange before={line.stock ?? '0'} added={added} unit={line.pool ? line.unit : undefined} /></td>
      )}
      <td className={CELL}><EntryQuantityField form={form} index={index} label={label} autoFocus={autoFocusQuantity} className="w-32" /></td>
      <td className={CELL}><EntryPriceField form={form} index={index} label={label} currency={currencySymbol(currencyCode)} className={line.pool ? 'w-36' : 'w-28'} /></td>
      <td className={`${CELL} text-end text-sm font-semibold whitespace-nowrap tabular-nums`}>
        {total ?? <span aria-label={t('none')}>—</span>}
      </td>
      <td className="py-3 pe-3 align-middle"><EntryRemoveButton label={label} onClick={onRemove} /></td>
    </tr>
  );
}
