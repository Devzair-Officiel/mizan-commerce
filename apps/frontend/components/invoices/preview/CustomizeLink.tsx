'use client';

import type { MouseEvent, ReactNode } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { customizeHref } from '@/lib/returnPath';

interface CustomizeLinkProps {
  /** Page où ramène le retour des réglages de facture (chemin interne vérifié par `customizeHref`). */
  returnTo: string;
  /** Éditeur : enregistre la saisie avant de partir et donne le chemin du brouillon ; `null` : on reste. */
  prepare?: () => Promise<string | null>;
  className?: string;
  children: ReactNode;
}

/** « Personnaliser » : réglages de facture (logo, couleur, mentions, règlement), avec retour au document. */
export function CustomizeLink({ returnTo, prepare, className, children }: CustomizeLinkProps) {
  const router = useRouter();
  const onClick = prepare ? (event: MouseEvent<HTMLAnchorElement>) => {
    event.preventDefault();
    void prepare().then((path) => { if (path) router.push(customizeHref(path)); });
  } : undefined;
  return <Link href={customizeHref(returnTo)} onClick={onClick} className={className}>{children}</Link>;
}
