'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';

export default function NeedsIndexRedirectPage() {
  const router = useRouter();

  useEffect(() => {
    router.replace('/needs/pool');
  }, [router]);

  return null;
}
