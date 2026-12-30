import type { Metadata } from 'next'
import ProductPage from '@/components/ProductPage'

export const metadata: Metadata = {
  title: 'AEGIS: reports that hold up',
  description: 'AEGIS drafts suspicious activity reports from case evidence, scores them, and tests them the way a reviewer would, before you file.',
}

export default function Page() {
  return <ProductPage />
}
