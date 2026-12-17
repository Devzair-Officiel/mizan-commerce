'use client';

import { useTranslations } from 'next-intl';
import { Boxes, Cylinder } from 'lucide-react';
import type { StockMode } from './productFormSchema';

const CHOICES = [
  { value: 'own', icon: Boxes, label: 'stock_mode_own', help: 'stock_mode_own_help', example: 'stock_mode_own_example' },
  { value: 'pool', icon: Cylinder, label: 'stock_mode_pool', help: 'stock_mode_pool_help', example: 'stock_mode_pool_example' },
] as const;

interface StockModeChoiceProps {
  value: StockMode;
  onChange: (mode: StockMode) => void;
  /** Unité de l'article (« kg », « piece ») : le stock commun se compte dans cette unité. */
  unit: string;
}

/**
 * La question du stock commun, en une phrase : un stock par format (par défaut) ou un stock commun ;
 * chaque choix a son exemple dans l'unité de l'article (texte fixe, aucun calcul sur la saisie).
 */
export function StockModeChoice({ value, onChange, unit }: StockModeChoiceProps) {
  const t = useTranslations('articles.form');
  return (
    <fieldset className="flex flex-col gap-1.5">
      <legend className="mb-1.5 text-[0.8125rem] font-medium text-foreground">{t('stock_mode_legend')}</legend>
      <div className="grid gap-1 rounded-xl bg-muted p-1 sm:grid-cols-2">
        {CHOICES.map(({ value: choice, icon: Icon, label, help, example }) => (
          <label key={choice}
            className="group/choice flex cursor-pointer items-start gap-2.5 rounded-lg px-3 py-2.5 text-muted-foreground transition-colors has-checked:bg-card has-checked:text-foreground has-checked:shadow-sm has-focus-visible:ring-3 has-focus-visible:ring-primary/30">
            <input type="radio" name="stock_mode" value={choice} checked={value === choice} onChange={() => onChange(choice)} className="sr-only" />
            <Icon size={18} strokeWidth={1.75} aria-hidden className="mt-0.5 shrink-0 group-has-checked/choice:text-primary" />
            <span className="min-w-0">
              <span className="block text-sm font-semibold">{t(label)}</span>
              <span className="block text-xs text-muted-foreground">{t(help, { unit })}</span>
              <span className="mt-0.5 block text-xs text-muted-foreground">{t(example, { unit })}</span>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
