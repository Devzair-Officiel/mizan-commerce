import { useEffect, useState } from 'react';
import { keepPreviousData, useMutation, useQuery, useQueryClient, type Query } from '@tanstack/react-query';
import { apiFetch } from '@/lib/api-client';
import { qk } from '@/lib/query-keys';
import type { ProductUnit } from './useProducts';

/** Pause de saisie avant l'aperçu : un appel par contenu posé, pas par touche. */
const PREVIEW_DELAY_MS = 300;

/** Format choisi et son contenu, dans une unité de la famille du stock commun. */
export interface ConversionFormatInput {
  variant_id: string;
  unit: ProductUnit;
  base_quantity: string;
}

export interface ConversionInput {
  unit: ProductUnit;
  formats: ConversionFormatInput[];
}

export interface ConversionLine {
  variant_id: string;
  packaging_name: string;
  stock_quantity: string;
  /** Contenu dans l'unité du stock commun. */
  content: string;
  /** Quantité transférée : stock × contenu. */
  quantity: string;
  /** Prix de vente du format par unité du stock commun, information seulement. */
  unit_selling_price: string;
}

/** Commandes à préparer ou préparées qui réservent les formats choisis : 5 numéros au plus. */
export interface ConversionOpenOrders {
  numbers: string[];
  count: number;
}

/** Aperçu calculé par le serveur, rien d'enregistré. */
export interface ConversionPlan {
  unit: ProductUnit;
  lines: ConversionLine[];
  quantity: string;
  /** Quantité comptée dans la valeur du stock (article actif, jamais négative). */
  counted_quantity: string;
  purchase_value_before: string;
  sale_value_before: string;
  /** Moyenne pondérée des formats à stock > 0 avec un prix d'achat ; `null` sans aucun. */
  proposed_purchase_price: string | null;
  /** Formats à stock > 0 sans prix d'achat : leur stock sera valorisé au prix proposé. */
  unpriced_ids: string[];
  open_orders: ConversionOpenOrders;
}

/** Confirmation : stocks et valeurs « avant » vus à l'aperçu, relus par le serveur sous verrou. */
export interface ConversionPayload {
  unit: ProductUnit;
  formats: (ConversionFormatInput & { expected_stock: string })[];
  purchase_price: string | null;
  selling_price: string;
  purchase_value_before: string;
  sale_value_before: string;
  gap_acknowledged: boolean;
}

/**
 * Aperçu du passage au stock commun après une courte pause de saisie ; `input` nul (saisie
 * incomplète) : aucun appel. Jamais relancé au retour sur l'onglet : les chiffres affichés restent
 * ceux que le commerçant lit. `settling` : une saisie attend encore son aperçu.
 */
export function useConversionPreview(productId: string, input: ConversionInput | null) {
  const serialized = input ? JSON.stringify(input) : '';
  const [debounced, setDebounced] = useState(serialized);

  useEffect(() => {
    const id = setTimeout(() => setDebounced(serialized), PREVIEW_DELAY_MS);
    return () => clearTimeout(id);
  }, [serialized]);

  const query = useQuery({
    queryKey: qk.products.conversionPreview(productId, debounced),
    queryFn: () => apiFetch<ConversionPlan>(`/products/${productId}/common-stock-conversion/preview/`, { method: 'POST', body: debounced }),
    enabled: debounced !== '',
    placeholderData: keepPreviousData,
    retry: false,
    refetchOnWindowFocus: false,
    staleTime: 0,
  });
  return { ...query, settling: serialized !== debounced || query.isFetching };
}

/** Tout ce que le passage change côté articles, sauf son aperçu (refusé dès que l'article est converti). */
const outsidePreview = { queryKey: qk.products.all, predicate: (q: Query) => q.queryKey[1] !== 'conversion-preview' };

/**
 * Passage au stock commun, définitif. Invalide la fiche et les listes d'articles, le stock (niveaux,
 * mouvements), la zakat (valeur du stock), l'accueil et les pastilles de navigation.
 */
export function useConvertToCommonStock(productId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: ConversionPayload) =>
      apiFetch<{ stock_pool_id: string }>(`/products/${productId}/common-stock-conversion/`, {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    onSuccess: () => Promise.all([
      qc.invalidateQueries(outsidePreview),
      ...[qk.stock.all, qk.zakat.all, qk.dashboard.all, qk.navBadges.all].map((queryKey) => qc.invalidateQueries({ queryKey })),
    ]),
  });
}
