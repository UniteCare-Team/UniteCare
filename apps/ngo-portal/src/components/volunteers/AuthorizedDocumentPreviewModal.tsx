'use client';

import React, { useEffect, useState } from 'react';
import { X, FileText, Loader2, AlertCircle, Download, Lock } from 'lucide-react';

interface AuthorizedDocumentPreviewModalProps {
  isOpen: boolean;
  onClose: () => void;
  title: string;
  fileUrl: string;
  mimeType?: string | null;
  trackingToken?: string | null;
}

export function AuthorizedDocumentPreviewModal({
  isOpen,
  onClose,
  title,
  fileUrl,
  mimeType,
  trackingToken,
}: AuthorizedDocumentPreviewModalProps) {
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [resolvedMime, setResolvedMime] = useState<string>(mimeType || '');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen || !fileUrl) return;
    let active = true;
    let createdUrl: string | null = null;

    const load = async () => {
      setLoading(true);
      setError(null);
      try {
        const headers: Record<string, string> = {};
        if (trackingToken) headers['X-Tracking-Token'] = trackingToken;
        const res = await fetch(fileUrl, {
          method: 'GET',
          credentials: 'include',
          headers,
        });
        if (!res.ok) {
          throw new Error(`Unable to load authorized document (HTTP ${res.status}).`);
        }
        const blob = await res.blob();
        if (!active) return;
        const detectedMime = blob.type || mimeType || 'application/octet-stream';
        // Never render uploaded HTML or executable content
        if (
          detectedMime.includes('html') ||
          detectedMime.includes('javascript') ||
          detectedMime.includes('svg')
        ) {
          throw new Error('Blocked unsafe document MIME type for inline preview.');
        }
        setResolvedMime(detectedMime);
        createdUrl = URL.createObjectURL(blob);
        setBlobUrl(createdUrl);
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : 'Failed to decrypt document.');
        }
      } finally {
        if (active) setLoading(false);
      }
    };

    void load();

    return () => {
      active = false;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
      setBlobUrl(null);
    };
  }, [isOpen, fileUrl, mimeType, trackingToken]);

  if (!isOpen) return null;

  const isImage = resolvedMime.startsWith('image/');
  const isPdf = resolvedMime === 'application/pdf';

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Secure Preview: ${title}`}
      className="fixed inset-0 z-50 bg-slate-950/85 backdrop-blur-xs flex flex-col p-4 sm:p-8"
    >
      <div className="flex items-center justify-between text-white pb-3 border-b border-slate-800">
        <div className="flex items-center gap-2 min-w-0">
          <Lock className="w-4 h-4 text-emerald-400 shrink-0" />
          <span className="font-semibold text-sm truncate">{title}</span>
          <span className="text-[11px] bg-slate-800 text-slate-300 px-2 py-0.5 rounded">
            Authorized Decrypted Stream
          </span>
        </div>
        <div className="flex items-center gap-2">
          {blobUrl && (
            <a
              href={blobUrl}
              download={title}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-500 text-white text-xs font-semibold"
            >
              <Download className="w-3.5 h-3.5" />
              Download
            </a>
          )}
          <button
            type="button"
            onClick={onClose}
            aria-label="Close document preview"
            className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-white"
          >
            <X className="w-5 h-5" />
          </button>
        </div>
      </div>

      <div className="flex-1 flex items-center justify-center overflow-auto py-4">
        {loading ? (
          <div className="flex flex-col items-center gap-3 text-slate-300">
            <Loader2 className="w-8 h-8 animate-spin text-teal-400" />
            <p className="text-sm">Decrypting private document securely...</p>
          </div>
        ) : error ? (
          <div className="bg-rose-950/80 border border-rose-700 rounded-xl p-6 max-w-md text-center text-rose-100 space-y-2">
            <AlertCircle className="w-8 h-8 text-rose-400 mx-auto" />
            <p className="text-sm font-semibold">Document Preview Unavailable</p>
            <p className="text-xs text-rose-200">{error}</p>
          </div>
        ) : blobUrl && isImage ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={blobUrl}
            alt={title}
            className="max-w-full max-h-full object-contain rounded-lg shadow-2xl"
          />
        ) : blobUrl && isPdf ? (
          <object
            data={blobUrl}
            type="application/pdf"
            className="w-full h-full max-w-4xl min-h-[70vh] rounded-lg bg-white"
          >
            <div className="bg-white rounded-xl p-6 text-center text-slate-800 space-y-3">
              <FileText className="w-10 h-10 text-teal-600 mx-auto" />
              <p className="text-sm font-semibold">{title}</p>
              <a
                href={blobUrl}
                download={title}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 text-white text-xs font-semibold"
              >
                Download PDF
              </a>
            </div>
          </object>
        ) : (
          <div className="bg-white rounded-xl p-6 text-center text-slate-800 max-w-md space-y-2">
            <FileText className="w-10 h-10 text-slate-500 mx-auto" />
            <p className="text-sm font-semibold">{title}</p>
            <p className="text-xs text-slate-500">
              Safe file preview is unavailable for this format ({resolvedMime || 'unknown'}).
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
