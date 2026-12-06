'use client';

import React, { use, useEffect, useState } from 'react';
import Link from 'next/link';
import { AlertCircle, ArrowLeft, Loader2 } from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type NeedDraftDetail,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { NeedDraftEditor } from '@/components/officer/NeedDraftEditor';

export default function EditNeedDraftPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const [draft, setDraft] = useState<NeedDraftDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    apiClient.needsOfficer
      .getDraft(id)
      .then((data) => {
        if (!active) return;
        setDraft(data);
      })
      .catch((err) => {
        if (!active) return;
        setError(getSafeUserErrorMessage(err, 'Unable to load Need Draft.'));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [id]);

  if (loading) {
    return (
      <div className="py-16 flex flex-col items-center justify-center text-slate-500">
        <Loader2 className="w-6 h-6 animate-spin text-teal-600 mb-2" />
        <span className="text-xs">Loading Need Draft...</span>
      </div>
    );
  }

  if (error || !draft) {
    return (
      <div className="bg-white rounded-xl border border-rose-200 p-6 space-y-2 text-xs">
        <p className="font-bold text-rose-700 flex items-center gap-1.5">
          <AlertCircle className="w-4 h-4" />
          {error || 'Need Draft not found.'}
        </p>
        <Link href="/officer/drafts" className="text-teal-700 font-semibold underline">
          Back to Need Drafts
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div>
        <Link
          href="/officer/drafts"
          className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-teal-700"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Need Drafts
        </Link>
        <h1 className="text-xl font-bold text-slate-900 mt-1">Edit Need Draft</h1>
      </div>
      <NeedDraftEditor mode="edit" initialDraft={draft} />
    </div>
  );
}
