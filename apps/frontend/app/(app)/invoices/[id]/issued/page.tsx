'use client';

import { useParams } from 'next/navigation';
import { IssuedGate } from '@/components/invoices/issued/IssuedGate';
import { useInvoice } from '@/lib/hooks/useInvoices';

export default function InvoiceIssuedPage() {
  const { id } = useParams<{ id: string }>();
  const { data: invoice, isLoading } = useInvoice(id);
  return <IssuedGate kind="invoice" document={invoice} loading={isLoading} />;
}
