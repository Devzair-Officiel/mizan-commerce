'use client';

import { useState } from 'react';
import { flushSync } from 'react-dom';
import { useFieldArray, useWatch, type UseFormReturn } from 'react-hook-form';
import { emptyRow, MEASURED_UNITS, type ProductFormValues, type StockMode } from './productFormSchema';

/** Ligne dont la fenêtre « Référence et code-barres » est ouverte, et le champ qui reçoit le focus. */
export interface ReferenceTarget {
  index: number;
  field: 'sku' | 'barcode';
}

/**
 * Formats du formulaire article : format unique (une ligne, cartes Prix et Stock) ou tableau
 * (« Plusieurs formats »). Ajout, suppression, retrait de la vente et raccourcis de saisie.
 * À la création, dès deux formats, la question du stock commun : d'elle-même pour une unité de
 * mesure (kg, L…), sur demande pour la pièce. En modification, le mode ne change pas ici.
 */
export function useProductFormats(form: UseFormReturn<ProductFormValues>, editing: boolean) {
  const { control, getValues, setValue, setFocus, clearErrors, formState } = form;
  const array = useFieldArray({ control, name: 'formats', keyName: 'key' });
  const [rows, multi, stockMode, unit] = useWatch({ control, name: ['formats', 'multi', 'stock_mode', 'unit'] });
  const [references, setReferences] = useState<ReferenceTarget | null>(null);
  const [asked, setAsked] = useState(false);
  const activeCount = rows.filter((r) => r.is_active).length;
  const common = multi && stockMode === 'pool';
  const choosable = !editing && multi && (rows.length > 1 || common);
  const showChoice = choosable && (MEASURED_UNITS.includes(unit) || asked || common);

  /** Le format unique devient la première ligne, à nommer, suivie d'une ligne vide. */
  function toMulti() {
    flushSync(() => {
      setValue('multi', true, { shouldDirty: true });
      array.append(emptyRow(), { shouldFocus: false });
    });
    setFocus('formats.0.name');
  }

  /** Retour au format unique (il ne reste qu'une ligne) : elle reprend le nom par défaut et son propre stock. */
  function toSingle() {
    setValue('formats.0.name', '', { shouldDirty: true });
    clearErrors('formats.0.name');
    setValue('stock_mode', 'own', { shouldDirty: true });
    setValue('multi', false, { shouldDirty: true });
  }

  /** Stock commun : le contenu de la première ligne reçoit le focus. Par format : le formulaire d'avant. */
  function setStockMode(mode: StockMode) {
    flushSync(() => setValue('stock_mode', mode, { shouldDirty: true }));
    if (mode === 'pool') setFocus('formats.0.content');
  }

  /** Recopie la valeur de la première ligne dans les suivantes. */
  function copyFirst(field: 'selling_price' | 'low_stock_threshold') {
    const value = getValues(`formats.0.${field}`);
    for (let i = 1; i < rows.length; i += 1) {
      setValue(`formats.${i}.${field}`, value, { shouldDirty: true, shouldValidate: formState.isSubmitted });
    }
  }

  return {
    keys: array.fields.map((f) => f.key),
    rows,
    multi,
    /** Stock commun : les lignes gardent contenu et prix, le stock se saisit dans la carte Stock commun. */
    common,
    showChoice,
    /** Pièce : « Ces formats partagent le même stock ? » ouvre la question. */
    offerChoice: choosable && !showChoice,
    askChoice: () => setAsked(true),
    setStockMode,
    references,
    setReferences,
    toMulti,
    toSingle,
    add: () => array.append(emptyRow(), { focusName: `formats.${rows.length}.name` }),
    remove: (index: number) => array.remove(index),
    toggleActive: (index: number) => setValue(`formats.${index}.is_active`, !getValues(`formats.${index}.is_active`), { shouldDirty: true }),
    samePrice: () => copyFirst('selling_price'),
    sameThreshold: () => copyFirst('low_stock_threshold'),
    /** La dernière ligne en vente ne se retire ni ne se supprime : un article garde un format en vente. */
    isLastActive: (index: number) => rows[index]?.is_active === true && activeCount === 1,
  };
}

export type ProductFormats = ReturnType<typeof useProductFormats>;
