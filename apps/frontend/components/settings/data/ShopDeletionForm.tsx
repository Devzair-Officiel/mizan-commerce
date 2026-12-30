'use client';

import { useForm, useWatch } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useTranslations } from 'next-intl';
import { z } from 'zod';
import { FormField } from '@/components/form/FormField';
import { FIELD_CONTROL } from '@/components/form/fieldStyles';
import { Button } from '@/components/ui/button';
import { DialogFooter } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { PasswordInput } from '@/components/ui/password-input';
import type { ShopDeletionRequest } from '@/lib/hooks/useShopDeletion';
import { deletionRefusal } from '@/lib/shop-deletion-errors';
import { cn } from '@/lib/utils';
import { DeletionWaiver } from './DeletionWaiver';

const schema = z.object({
  shop_name: z.string().trim().min(1, 'shop_name_required'),
  password: z.string().min(1, 'password_required'),
  /** Date à laquelle le propriétaire a renoncé ; vide si rien n'est coché. */
  waived_until: z.string(),
});
type DeletionValues = z.infer<typeof schema>;

interface ShopDeletionFormProps {
  shopName: string;
  paidUntil: string | null;
  onCancel: () => void;
  /** Échoue (rejette) si le serveur refuse. */
  onSubmit: (body: ShopDeletionRequest) => Promise<void>;
}

/** Renonciation éventuelle, nom de la boutique et mot de passe ; le serveur compare et décide. */
export function ShopDeletionForm({ shopName, paidUntil, onCancel, onSubmit }: ShopDeletionFormProps) {
  const t = useTranslations('settings.data.deletion');
  const { register, handleSubmit, setError, setValue, control: formControl, clearErrors, formState: { errors, isSubmitting } } = useForm<DeletionValues>({
    resolver: zodResolver(schema), defaultValues: { shop_name: '', password: '', waived_until: '' },
  });
  // Accord donné pour une date précise : une autre date affichée le rend caduc.
  const accepted = useWatch({ control: formControl, name: 'waived_until' });
  const waived = paidUntil !== null && accepted === paidUntil;

  const submit = handleSubmit(async ({ shop_name, password }) => {
    if (paidUntil && !waived) return setError('waived_until', { message: 'waiver_required' });
    try {
      await onSubmit({ shop_name, password, waived_until: paidUntil });
    } catch (error) {
      for (const { field, message } of deletionRefusal(error)) setError(field, { message }, { shouldFocus: field !== 'root' });
    }
  });
  const text = (key: string | undefined) => (key ? t(`errors.${key}`) : undefined);

  return (
    <form onSubmit={submit} noValidate className="mt-5 flex flex-col gap-4">
      {paidUntil && (
        <DeletionWaiver paidUntil={paidUntil} checked={waived} error={text(errors.waived_until?.message)}
          onChange={(checked) => { setValue('waived_until', checked ? paidUntil : ''); clearErrors('waived_until'); }} />
      )}
      <FormField label={t('shop_name', { name: shopName })} required error={text(errors.shop_name?.message)}>
        {(control) => <Input {...control} {...register('shop_name')} dir="auto" autoComplete="off" autoCapitalize="off" spellCheck={false} className={FIELD_CONTROL} />}
      </FormField>
      <FormField label={t('password')} required error={text(errors.password?.message)}>
        {(control) => <PasswordInput {...control} {...register('password')} autoComplete="current-password" className={cn(FIELD_CONTROL, 'pe-9')} />}
      </FormField>
      {errors.root && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{text(errors.root.message)}</p>}
      <DialogFooter className="mt-2">
        <Button type="button" variant="outline" onClick={onCancel} disabled={isSubmitting} className="h-11 px-4">{t('cancel')}</Button>
        <Button type="submit" variant="destructive" disabled={isSubmitting} aria-busy={isSubmitting} className="h-11 px-4">{t(isSubmitting ? 'submitting' : 'submit')}</Button>
      </DialogFooter>
    </form>
  );
}
