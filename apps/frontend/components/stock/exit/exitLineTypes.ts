import type { StockExitForm } from './useStockExitForm';

export interface StockExitLineProps {
  form: StockExitForm;
  index: number;
  onRemove: () => void;
  /** Focus à l'ouverture sur la quantité : stock commun prérempli (`?variant=`). */
  autoFocusQuantity?: boolean;
}
