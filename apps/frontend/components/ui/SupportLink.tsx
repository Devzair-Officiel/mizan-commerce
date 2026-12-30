import { LEGAL } from '@/lib/legal';

/** Adresse du support, toujours lue de gauche à droite. */
export function SupportLink() {
  return (
    <a href={`mailto:${LEGAL.email}`} dir="ltr" className="font-semibold whitespace-nowrap text-primary underline underline-offset-2">
      {LEGAL.email}
    </a>
  );
}
