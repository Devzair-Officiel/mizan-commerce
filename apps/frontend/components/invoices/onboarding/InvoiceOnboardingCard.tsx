'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import { X } from 'lucide-react';
import { CustomizeLink } from '@/components/invoices/preview/CustomizeLink';
import { useInvoiceOnboarding } from '@/lib/hooks/useInvoiceOnboarding';

/** Masquée pour la session seulement : elle revient tant qu'aucune facture n'est émise et qu'il manque une information. */
const STORAGE_KEY = 'mizan.invoice-onboarding';

function isDismissed(): boolean {
  try {
    return sessionStorage.getItem(STORAGE_KEY) === '1';
  } catch {
    return false;
  }
}

function rememberDismissed(): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, '1');
  } catch { /* Stockage indisponible (navigation privée) : masquée jusqu'au rechargement. */ }
}

interface InvoiceOnboardingCardProps {
  /** Page où ramènent les réglages de facture. */
  returnTo: string;
  /** Éditeur : enregistre le brouillon avant de partir (voir `CustomizeLink`). */
  prepare?: () => Promise<string | null>;
}

const STEP = 'flex gap-3';
const NUMBER = 'grid size-7 shrink-0 place-items-center rounded-full bg-primary/10 text-sm font-semibold text-primary';
const LINK = 'inline-flex min-h-11 items-center text-sm font-semibold text-primary';

/**
 * Première facture, tant qu'aucune n'est émise et que manquent les informations du vendeur signalées par la vérification
 * avant émission : 1 « Informations légales » (liste du serveur), 2 « Personnaliser » (logo et couleur selon la formule).
 */
export function InvoiceOnboardingCard({ returnTo, prepare }: InvoiceOnboardingCardProps) {
  const t = useTranslations('invoices.onboarding');
  const tc = useTranslations('invoices.editor.check');
  const { data } = useInvoiceOnboarding();
  const [dismissed, setDismissed] = useState(false);
  if (!data || data.has_issued || !data.missing.length || dismissed || isDismissed()) return null;

  const dismiss = () => {
    rememberDismissed();
    setDismissed(true);
  };

  return <section aria-labelledby="invoice-onboarding-title" data-invoice-onboarding
    className="flex flex-col gap-4 rounded-2xl border border-primary/30 bg-primary/5 p-4">
    <div className="flex items-start gap-3">
      <div className="min-w-0 flex-1">
        <h2 id="invoice-onboarding-title" className="text-base font-semibold">{t('title')}</h2>
        <p className="text-sm text-muted-foreground">{t('intro')}</p>
      </div>
      <button type="button" onClick={dismiss} aria-label={t('dismiss')} data-onboarding-dismiss
        className="-me-2 -mt-2 grid size-11 shrink-0 place-items-center rounded-full text-muted-foreground hover:bg-muted">
        <X size={18} aria-hidden />
      </button>
    </div>
    <ol className="flex flex-col gap-4">
      <li className={STEP}><span className={NUMBER} aria-hidden>1</span><div className="min-w-0 flex-1">
        <p className="text-sm font-semibold">{t('legal_title')}</p>
        <p className="text-sm text-muted-foreground">{t('legal_body')}</p>
        <ul className="mt-1 list-disc ps-5 text-sm">{data.missing.map((code) => <li key={code}>{tc('issue_title', { code })}</li>)}</ul>
        <CustomizeLink returnTo={returnTo} prepare={prepare} className={LINK}>{t('legal_action')}</CustomizeLink>
      </div></li>
      <li className={STEP}><span className={NUMBER} aria-hidden>2</span><div className="min-w-0 flex-1">
        <p className="text-sm font-semibold">{t('customize_title')}</p>
        <p className="text-sm text-muted-foreground">{t('customize_body', { branding: data.branding ? 'yes' : 'no' })}</p>
        <CustomizeLink returnTo={returnTo} prepare={prepare} className={LINK}>{t('customize_action')}</CustomizeLink>
      </div></li>
    </ol>
  </section>;
}
