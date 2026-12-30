import Link from 'next/link';
import { useTranslations } from 'next-intl';
import { buttonVariants } from '@/components/ui/button';
import { SupportLink } from '@/components/ui/SupportLink';
import type { AccountDeletionState } from '@/lib/hooks/useAccountDeletion';
import { cn } from '@/lib/utils';

export type AccountDeletionBlock = NonNullable<AccountDeletionState['blocked']> | 'disabled';

/** Pourquoi ce compte ne se supprime pas ici : sa boutique d'abord, ou le support. */
export function AccountDeletionBlocked({ block }: { block: AccountDeletionBlock }) {
  const t = useTranslations('profile.deletion');
  return (
    <div data-account-deletion-block={block} className="flex flex-col gap-3 text-sm text-foreground">
      <p>{t.rich(`blocked.${block}`, { mail: () => <SupportLink /> })}</p>
      {block === 'owner_account' && (
        <Link href="/settings/data" className={cn(buttonVariants({ variant: 'outline' }), 'h-12 px-4 sm:self-start lg:h-11')}>
          {t('owner_link')}
        </Link>
      )}
    </div>
  );
}
