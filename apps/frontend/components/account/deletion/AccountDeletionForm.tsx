'use client';

import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useTranslations } from 'next-intl';
import { z } from 'zod';
import { FormField } from '@/components/form/FormField';
import { FIELD_CONTROL } from '@/components/form/fieldStyles';
import { Button } from '@/components/ui/button';
import { DialogFooter } from '@/components/ui/dialog';
import { PasswordInput } from '@/components/ui/password-input';
import { accountDeletionRefusal } from '@/lib/account-deletion-errors';
import { cn } from '@/lib/utils';

const schema = z.object({ password: z.string().min(1, 'password_required') });
type AccountDeletionValues = z.infer<typeof schema>;

interface AccountDeletionFormProps {
  onCancel: () => void;
  /** Échoue (rejette) si le serveur refuse. */
  onSubmit: (password: string) => Promise<void>;
}

/** Mot de passe redemandé ; le serveur le vérifie et décide. */
export function AccountDeletionForm({ onCancel, onSubmit }: AccountDeletionFormProps) {
  const t = useTranslations('profile.deletion');
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<AccountDeletionValues>({
    resolver: zodResolver(schema), defaultValues: { password: '' },
  });
  const submit = handleSubmit(async ({ password }) => {
    try {
      await onSubmit(password);
    } catch (error) {
      const { field, message } = accountDeletionRefusal(error);
      setError(field, { message }, { shouldFocus: field === 'password' });
    }
  });
  const text = (key: string | undefined) => (key ? t(`errors.${key}`) : undefined);

  return (
    <form onSubmit={submit} noValidate className="mt-5 flex flex-col gap-4">
      <FormField label={t('password')} required error={text(errors.password?.message)}>
        {(control) => <PasswordInput {...control} {...register('password')} autoComplete="current-password" className={cn(FIELD_CONTROL, 'pe-9')} />}
      </FormField>
      {errors.root && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{text(errors.root.message)}</p>}
      <DialogFooter className="mt-2">
        <Button type="button" variant="outline" onClick={onCancel} disabled={isSubmitting} className="h-11 px-4">{t('keep')}</Button>
        <Button type="submit" variant="destructive" disabled={isSubmitting} aria-busy={isSubmitting} className="h-11 px-4">{t(isSubmitting ? 'submitting' : 'submit')}</Button>
      </DialogFooter>
    </form>
  );
}
