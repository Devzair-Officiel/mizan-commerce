import Link from 'next/link';
import { useTranslations } from 'next-intl';
import { buttonVariants } from '@/components/ui/button';
import { SupportLink } from '@/components/ui/SupportLink';
import { useFormatShopDate } from '@/lib/hooks/useFormat';
import type { ShopDeletion } from '@/lib/hooks/useShopDeletion';
import { cn } from '@/lib/utils';

/** Déjà demandée, pas encore ouverte dans l'application, ou abonnement à résilier d'abord. */
export type DeletionBlock = 'pending' | 'disabled' | 'subscription';

interface ShopDeletionBlockedProps {
  block: DeletionBlock;
  deletion: ShopDeletion | null;
}

/** Pourquoi la suppression ne peut pas être demandée ici, et quoi faire. */
export function ShopDeletionBlocked({ block, deletion }: ShopDeletionBlockedProps) {
  const t = useTranslations('settings.data.deletion');
  const formatDate = useFormatShopDate();
  return (
    <div data-deletion-block={block} className="flex flex-col gap-3 rounded-xl bg-muted px-4 py-3 text-sm text-foreground">
      {block === 'pending' && deletion && (
        <>
          <p className="font-semibold">
            {t(deletion.status === 'scheduled' ? 'pending_title' : 'running_title', { date: formatDate(deletion.due_at, { dateStyle: 'long', timeStyle: 'short' }) })}
          </p>
          {deletion.status === 'scheduled' && <p className="text-muted-foreground">{t('pending_hint')}</p>}
        </>
      )}
      {block === 'disabled' && <p>{t.rich('disabled', { mail: () => <SupportLink /> })}</p>}
      {block === 'subscription' && (
        <>
          <p>{t('subscription_active')}</p>
          <Link href="/settings/subscription" className={cn(buttonVariants({ variant: 'outline' }), 'h-11 px-4 sm:self-start')}>
            {t('subscription_link')}
          </Link>
        </>
      )}
    </div>
  );
}
