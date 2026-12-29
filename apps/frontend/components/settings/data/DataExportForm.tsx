'use client';

import type { RefObject } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useTranslations } from 'next-intl';
import { z } from 'zod';
import { FormField } from '@/components/form/FormField';
import { FIELD_CONTROL } from '@/components/form/fieldStyles';
import { Button } from '@/components/ui/button';
import { DialogFooter } from '@/components/ui/dialog';
import { PasswordInput } from '@/components/ui/password-input';
import { ApiError } from '@/lib/api-client';
import { cn } from '@/lib/utils';

const schema = z.object({ password: z.string().min(1, 'password_required') });
type ExportValues = z.infer<typeof schema>;

const REFUSALS: Record<number, string> = { 409: 'in_progress', 429: 'too_many_attempts', 503: 'unavailable' };

interface DataExportFormProps {
  inputRef: RefObject<HTMLInputElement | null>;
  onCancel: () => void;
  /** Échoue (rejette) si le serveur refuse. */
  onSubmit: (password: string) => Promise<void>;
}

/** Mot de passe redemandé avant l'export ; ses erreurs s'affichent sous le champ. */
export function DataExportForm({ inputRef, onCancel, onSubmit }: DataExportFormProps) {
  const t = useTranslations('settings.data.export');
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<ExportValues>({
    resolver: zodResolver(schema), defaultValues: { password: '' },
  });
  const { ref, ...field } = register('password');

  const submit = handleSubmit(async ({ password }) => {
    try {
      await onSubmit(password);
    } catch (error) {
      const status = error instanceof ApiError ? error.status : 0;
      if (status === 400) setError('password', { message: 'password_wrong' }, { shouldFocus: true });
      else setError('root', { message: REFUSALS[status] ?? 'request_failed' });
    }
  });
  const text = (key: string | undefined) => (key ? t(key) : undefined);

  return (
    <form onSubmit={submit} noValidate className="mt-5">
      <FormField label={t('password')} required error={text(errors.password?.message)}>
        {(control) => (
          <PasswordInput {...control} {...field} ref={(node) => { ref(node); inputRef.current = node; }}
            autoComplete="current-password" className={cn(FIELD_CONTROL, 'pe-9')} />
        )}
      </FormField>
      {errors.root && <p role="alert" className="mt-3 text-sm text-red-700 dark:text-red-400">{text(errors.root.message)}</p>}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onCancel} disabled={isSubmitting} className="h-11 px-4">{t('cancel')}</Button>
        <Button type="submit" disabled={isSubmitting} className="h-11 px-4">{t(isSubmitting ? 'submitting' : 'submit')}</Button>
      </DialogFooter>
    </form>
  );
}
