"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { ShieldCheck, RefreshCw } from "lucide-react";
import { useAdminAuth } from "@/lib/admin-auth-context";

export default function RootPage() {
  const router = useRouter();
  const { session, isPlatformAdmin, isLoading, bootstrapAvailable } = useAdminAuth();

  useEffect(() => {
    if (isLoading) return;

    if (session && isPlatformAdmin) {
      router.replace("/admin/lifecycle/overview");
    } else if (bootstrapAvailable === true) {
      router.replace("/setup");
    } else {
      router.replace("/login");
    }
  }, [isLoading, session, isPlatformAdmin, bootstrapAvailable, router]);

  return (
    <div className="min-h-screen bg-slate-900 flex flex-col items-center justify-center p-4">
      <div className="w-12 h-12 rounded-xl bg-violet-600/20 border border-violet-500/30 flex items-center justify-center mb-4 animate-pulse">
        <ShieldCheck className="w-6 h-6 text-violet-400" />
      </div>
      <p className="text-white text-sm font-semibold tracking-wide">UniteCare Platform Administration</p>
      <div className="mt-4 flex items-center gap-2 text-violet-400 text-xs font-medium">
        <RefreshCw className="w-3.5 h-3.5 animate-spin" />
        <span>Routing to secure administrative gateway...</span>
      </div>
    </div>
  );
}
