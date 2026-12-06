'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';

export default function OfficerRootRedirectPage() {
  const router = useRouter();
  useEffect(() => {
    router.replace('/officer/overview');
  }, [router]);
  return null;
}
