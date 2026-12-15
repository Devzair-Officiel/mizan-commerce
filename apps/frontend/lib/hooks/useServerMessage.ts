'use client';

import { useCallback } from 'react';
import { useTranslations } from 'next-intl';

/**
 * Messages de refus du serveur (texte français exact de l'API) et leur clé dans `server_messages`.
 * La traduction française reprend le même texte. Seul fichier de correspondance : un message absent
 * s'affiche tel quel, jamais sa clé.
 */
const SERVER_MESSAGES: Readonly<Record<string, string>> = {
  "C'est le dernier format en vente de cet article : désactivez plutôt l'article.": 'last_active_format',
  'Ce format a déjà servi : retirez-le de la vente.': 'format_in_use',
  "Ce format n'appartient pas à cet article.": 'format_foreign',
  'Un format existant garde son propre stock : ajoutez un nouveau format qui puise dans le stock commun.': 'existing_to_pool',
  "Ce format puise dans le stock commun : il ne s'en détache pas.": 'detach_from_pool',
  "Créez d'abord le stock commun de l'article.": 'pool_missing',
  'Ajoutez au moins un format qui puise dans le stock commun.': 'pool_without_format',
  'Indiquez le contenu du format.': 'content_missing',
  'Le contenu du format doit être strictement positif.': 'content_positive',
  "Un format qui puise dans le stock commun n'a pas de stock propre : saisissez le stock sur le stock commun.": 'drawing_initial_stock',
  "Le prix d'achat se saisit sur le stock commun, par unité.": 'drawing_purchase_price',
  "Le seuil d'alerte se règle sur le stock commun.": 'drawing_threshold',
  'Des formats en vente puisent dans ce stock commun : il reste actif.': 'pool_stays_active',
  'Des formats puisent dans ce stock commun : il ne peut pas être supprimé.': 'pool_in_use',
  'Le stock commun se modifie par une entrée ou un inventaire.': 'pool_initial_stock',
  'Le stock commun ne se supprime pas.': 'pool_not_deleted',
  "L'unité du stock commun ne change pas une fois créé.": 'pool_unit_fixed',
  "Choisissez l'unité du stock commun.": 'pool_unit_required',
  'Le prix de vente de référence par unité doit être strictement positif.': 'pool_price',
  'Cet article a déjà un stock commun.': 'pool_exists',
  'Le stock commun demande le tableau des formats.': 'pool_needs_formats',
  "Un service n'a pas de stock commun.": 'conversion_service',
  'Un article à un seul format garde son stock par format.': 'conversion_single_format',
  'Choisissez au moins un format.': 'conversion_choose_format',
  'Choisissez au moins un format en vente.': 'conversion_choose_active',
  'Un format est choisi deux fois.': 'conversion_duplicate_format',
  "Un format n'appartient pas à cet article.": 'conversion_foreign_format',
  "Confirmez avoir pris connaissance de l'écart de valeur.": 'conversion_gap',
  'Le stock a changé pendant votre saisie : vérifiez les nouveaux chiffres.': 'conversion_stale',
  "Des commandes à préparer ou préparées réservent ces formats : expédiez-les ou annulez-les d'abord.": 'conversion_open_orders',
  'Unité inconnue.': 'conversion_unit_unknown',
};

/** Message de refus du serveur dans la langue de l'interface, ou tel quel s'il n'est pas répertorié. */
export function useServerMessage() {
  const t = useTranslations('server_messages');
  return useCallback((text: string) => {
    const key = SERVER_MESSAGES[text];
    return key ? t(key) : text;
  }, [t]);
}
