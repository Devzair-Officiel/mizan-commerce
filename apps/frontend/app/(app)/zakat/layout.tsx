import type { ReactNode } from 'react';
import { AccessGuard } from '@/components/auth/AccessGuard';
import { ZakatConsentGate } from '@/components/zakat/consent/ZakatConsentGate';

export default function ZakatLayout({ children }: { children: ReactNode }) {
  return (
    <AccessGuard adminOnly>
      <ZakatConsentGate>{children}</ZakatConsentGate>
    </AccessGuard>
  );
}
