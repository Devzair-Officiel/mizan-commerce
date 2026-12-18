'use client';

import { usePathname } from 'next/navigation';
import { useQuery } from '@tanstack/react-query';
import { apiFetch } from '@/lib/api-client';
import { DRAFT_KINDS, type DraftDocuments, type DraftKind } from '@/lib/hooks/useDocumentDrafts';
import type { Shop } from '@/lib/hooks/useShop';
import { DraftGate } from './DraftGate';
import { InvoiceEditor } from './InvoiceEditor';

interface NewDraftEditorProps<K extends DraftKind> {
  kind: K;
  shop: Shop;
}

/**
 * Éditeur de `/new`. Au premier enregistrement, `history.replaceState` donne à la page l'URL du brouillon,
 * mais Next garde dans cette entrée d'historique l'arbre de `/new` et le restaure au retour (aperçu,
 * réglages) : la page reprend alors le brouillon de son URL au lieu d'un éditeur vide. Pendant la saisie,
 * l'éditeur reste le même (mêmes type et position), le brouillon déjà en cache (`useSaveDraft`).
 */
export function NewDraftEditor<K extends DraftKind>({ kind, shop }: NewDraftEditorProps<K>) {
  const { api, route, keys } = DRAFT_KINDS[kind];
  const id = usePathname().match(new RegExp(`^${route}/([0-9a-f-]{36})/edit$`))?.[1];
  const { data } = useQuery({
    queryKey: keys.detail(id ?? ''),
    queryFn: () => apiFetch<DraftDocuments[K]>(`${api}/${id}/`),
    enabled: !!id,
  });
  const draft: DraftDocuments[K] | undefined = data;
  if (id && !draft) return <div className="mx-4 mt-4 h-96 animate-pulse rounded-2xl bg-muted" />;
  // Terminé depuis (émis, envoyé) : l'éditeur n'est plus proposé.
  if (draft && draft.status !== 'draft') return <DraftGate kind={kind} draft={draft}>{null}</DraftGate>;
  return <InvoiceEditor kind={kind} draft={draft} shop={shop} />;
}
