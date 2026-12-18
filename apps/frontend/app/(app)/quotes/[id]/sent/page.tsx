'use client';

import { useParams } from 'next/navigation';
import { IssuedGate } from '@/components/invoices/issued/IssuedGate';
import { useQuote } from '@/lib/hooks/useQuotes';

export default function QuoteSentPage() {
  const { id } = useParams<{ id: string }>();
  const { data: quote, isLoading } = useQuote(id);
  return <IssuedGate kind="quote" document={quote} loading={isLoading} />;
}
