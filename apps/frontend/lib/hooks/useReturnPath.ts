import { useSyncExternalStore } from 'react';
import { safeReturnPath } from '@/lib/returnPath';

const subscribe = () => () => {};
const read = () => safeReturnPath(new URLSearchParams(window.location.search).get('return'));

/**
 * Page de retour passée par `?return=` (« Personnaliser » depuis un document), seulement si c'est une
 * page interne autorisée ; `null` au rendu serveur et sinon. Lue sans `useSearchParams`, qui
 * demanderait une frontière Suspense à la page.
 */
export function useReturnPath(): string | null {
  return useSyncExternalStore(subscribe, read, () => null);
}
