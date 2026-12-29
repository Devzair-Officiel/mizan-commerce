import { useTranslations } from 'next-intl';
import { ERASURE_COUNTS, type CustomerErasurePlan } from '@/lib/hooks/useCustomers';
import { EraseUnpaidNotice } from './EraseUnpaidNotice';

const LIST = 'mt-1 flex list-disc flex-col gap-0.5 ps-5 text-muted-foreground';

/** Ce qui sera supprimé (seulement ce qui existe), ce qui est conservé, et les impayés du client. */
export function EraseCustomerSummary({ plan, failed }: { plan: CustomerErasurePlan | undefined; failed: boolean }) {
  const t = useTranslations('customers.detail.erase');
  if (failed) return <p role="alert" className="text-sm text-red-700 dark:text-red-400">{t('load_error')}</p>;
  if (!plan) {
    return (
      <div role="status" className="flex flex-col gap-2">
        <span className="sr-only">{t('loading')}</span>
        {['w-1/3', 'w-4/5', 'w-2/3', 'w-3/4'].map((width) => <div key={width} aria-hidden className={`h-4 animate-pulse rounded bg-muted ${width}`} />)}
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-4 text-sm">
      <section>
        <h3 className="font-semibold">{t('removed_title')}</h3>
        <ul className={LIST}>
          <li>{t('removed_identity')}</li>
          {ERASURE_COUNTS.filter((key) => plan.counts[key] > 0).map((key) => (
            <li key={key}>{t(`counts.${key}`, { count: plan.counts[key] })}</li>
          ))}
        </ul>
      </section>
      <section>
        <h3 className="font-semibold">{t('kept_title')}</h3>
        <ul className={LIST}>
          <li>{t('kept_orders')}</li>
          <li>{t('kept_invoices')}</li>
        </ul>
      </section>
      <EraseUnpaidNotice invoices={plan.unpaid_invoice_numbers} orders={plan.unpaid_order_numbers} />
    </div>
  );
}
