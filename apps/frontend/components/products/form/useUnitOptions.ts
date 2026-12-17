'use client';

import { useTranslations } from 'next-intl';
import { UNIT_NAMES, UNITS } from './productFormSchema';

/** Choix de l'unité de vente (« Kilogramme (kg) »…), dans l'ordre de `UNITS`. */
export function useUnitOptions() {
  const tUnits = useTranslations('articles.units');
  return UNITS.map((u) => ({ value: u, label: tUnits(UNIT_NAMES[u]) }));
}
