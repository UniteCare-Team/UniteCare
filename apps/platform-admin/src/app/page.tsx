import { redirect } from 'next/navigation';

/**
 * Root page — redirect authenticated Platform Admins to lifecycle overview.
 * Unauthenticated users will be redirected to /login by middleware or the
 * AdminAuthProvider on the client side.
 */
export default function HomePage() {
  redirect('/admin/lifecycle/overview');
"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function RootPage() {
  const router = useRouter();

  useEffect(() => {
    router.replace("/applications");
  }, [router]);

  return null;
}
