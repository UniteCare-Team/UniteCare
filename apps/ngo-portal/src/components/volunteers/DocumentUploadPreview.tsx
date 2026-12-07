'use client';

import React, { useRef, useState } from 'react';
import {
  FileText,
  Upload,
  Eye,
  Trash2,
  X,
  CheckCircle2,
  AlertCircle,
  Download,
  ShieldCheck,
  Loader2,
  RefreshCw,
} from 'lucide-react';

export interface LocalUploadedDocument {
  id: string;
  fileName: string;
  mimeType: string;
  sizeBytes: number;
  base64Content: string;
  dataUrl: string;
  label?: string;
}

const MIME_ALIAS_TO_CANONICAL: Record<string, string> = {
  'application/pdf': 'application/pdf',
  'application/x-pdf': 'application/pdf',
  'image/jpeg': 'image/jpeg',
  'image/jpg': 'image/jpeg',
  'image/pjpeg': 'image/jpeg',
  'image/png': 'image/png',
  'image/x-png': 'image/png',
};

const GENERIC_BROWSER_MIMES = new Set([
  '',
  'application/octet-stream',
  'binary/octet-stream',
  'application/x-unknown',
  'unknown/unknown',
]);

const ALLOWED_EXTENSIONS = new Set(['.pdf', '.png', '.jpg', '.jpeg']);

const EXT_TO_CANONICAL_MIME: Record<string, string> = {
  '.pdf': 'application/pdf',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
};

const MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024; // 10 MB

function getLowerExtension(fileName: string): string {
  const leaf = fileName.split(/[\\/]/).pop() || '';
  const dot = leaf.lastIndexOf('.');
  return dot > 0 ? leaf.slice(dot).toLowerCase() : '';
}

function detectFormatFromBase64(base64: string): 'application/pdf' | 'image/png' | 'image/jpeg' | null {
  try {
    const clean = base64.slice(0, 32);
    if (!clean) return null;
    const bin = atob(clean);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i += 1) {
      bytes[i] = bin.charCodeAt(i);
    }
    if (
      bytes.length >= 5 &&
      bytes[0] === 0x25 &&
      bytes[1] === 0x50 &&
      bytes[2] === 0x44 &&
      bytes[3] === 0x46 &&
      bytes[4] === 0x2d
    ) {
      return 'application/pdf';
    }
    if (
      bytes.length >= 8 &&
      bytes[0] === 0x89 &&
      bytes[1] === 0x50 &&
      bytes[2] === 0x4e &&
      bytes[3] === 0x47 &&
      bytes[4] === 0x0d &&
      bytes[5] === 0x0a &&
      bytes[6] === 0x1a &&
      bytes[7] === 0x0a
    ) {
      return 'image/png';
    }
    if (bytes.length >= 3 && bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) {
      return 'image/jpeg';
    }
    return null;
  } catch {
    return null;
  }
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export type SafePreviewKind = 'image' | 'pdf' | 'unsupported';

export function resolveSafePreviewFormat(
  mimeType: string | null | undefined,
  fileName: string | null | undefined
): { kind: SafePreviewKind; resolvedMime: string } {
  const rawMime = (mimeType || '').split(';')[0].trim().toLowerCase();
  const ext = getLowerExtension(fileName || '');

  if (
    rawMime === 'image/svg+xml' ||
    rawMime === 'text/html' ||
    rawMime === 'application/xhtml+xml' ||
    ext === '.svg' ||
    ext === '.html' ||
    ext === '.htm'
  ) {
    return { kind: 'unsupported', resolvedMime: rawMime || 'application/octet-stream' };
  }

  const canonical = MIME_ALIAS_TO_CANONICAL[rawMime];
  if (canonical === 'application/pdf') {
    return { kind: 'pdf', resolvedMime: 'application/pdf' };
  }
  if (canonical === 'image/png' || canonical === 'image/jpeg') {
    return { kind: 'image', resolvedMime: canonical };
  }

  if (GENERIC_BROWSER_MIMES.has(rawMime)) {
    const extMime = EXT_TO_CANONICAL_MIME[ext];
    if (extMime === 'application/pdf') {
      return { kind: 'pdf', resolvedMime: 'application/pdf' };
    }
    if (extMime === 'image/png' || extMime === 'image/jpeg') {
      return { kind: 'image', resolvedMime: extMime };
    }
  }

  return { kind: 'unsupported', resolvedMime: rawMime || 'application/octet-stream' };
}

interface DocumentPreviewModalProps {
  isOpen: boolean;
  onClose: () => void;
  fileName: string;
  mimeType: string;
  previewUrl: string | null;
  isLoading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  onDownload?: () => void;
  downloading?: boolean;
  comparisonHeader?: React.ReactNode;
}

/**
 * Full-screen safe document preview modal.
 * Never renders arbitrary HTML or executable scripts.
 */
export function DocumentPreviewModal({
  isOpen,
  onClose,
  fileName,
  mimeType,
  previewUrl,
  isLoading = false,
  error = null,
  onRetry,
  onDownload,
  downloading = false,
  comparisonHeader,
}: DocumentPreviewModalProps) {
  const [imgRenderFailed, setImgRenderFailed] = useState(false);

  React.useEffect(() => {
    setImgRenderFailed(false);
  }, [previewUrl, fileName]);

  if (!isOpen) return null;

  const { kind, resolvedMime } = resolveSafePreviewFormat(mimeType, fileName);
  const isImage = kind === 'image' && !imgRenderFailed;
  const isPdf = kind === 'pdf';

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Preview ${fileName}`}
      className="fixed inset-0 z-50 bg-slate-950/85 backdrop-blur-sm flex flex-col"
    >
      <div className="flex items-center justify-between px-4 sm:px-6 py-3.5 bg-slate-900 border-b border-slate-800 text-white">
        <div className="flex items-center gap-2.5 min-w-0">
          <ShieldCheck className="w-4 h-4 text-teal-400 shrink-0" />
          <span className="text-sm font-semibold truncate">{fileName}</span>
          <span className="text-[11px] px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700 shrink-0">
            {resolvedMime}
          </span>
        </div>
        <div className="flex items-center gap-2">
          {onDownload ? (
            <button
              type="button"
              onClick={onDownload}
              disabled={downloading}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 transition-colors disabled:opacity-50"
            >
              <Download className="w-3.5 h-3.5" />
              <span>{downloading ? 'Downloading...' : 'Download'}</span>
            </button>
          ) : (
            previewUrl && (
              <a
                href={previewUrl}
                download={fileName}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 transition-colors"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Download</span>
              </a>
            )
          )}
          <button
            type="button"
            onClick={onClose}
            aria-label="Close document preview"
            className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>
      </div>

      {comparisonHeader && (
        <div className="px-4 sm:px-6 py-2.5 bg-slate-900/90 border-b border-slate-800 text-xs text-slate-200">
          {comparisonHeader}
        </div>
      )}

      <div className="flex-1 overflow-auto flex items-center justify-center p-4 sm:p-8">
        {isLoading ? (
          <div className="text-center text-slate-300 space-y-2">
            <Loader2 className="w-8 h-8 animate-spin mx-auto text-teal-400" />
            <p className="text-sm">Decrypting private document securely...</p>
          </div>
        ) : error || imgRenderFailed ? (
          <div className="bg-rose-950/80 border border-rose-700 text-rose-100 rounded-xl p-6 max-w-md text-center space-y-3">
            <AlertCircle className="w-8 h-8 text-rose-400 mx-auto" />
            <p className="text-sm font-semibold">Unable to preview document</p>
            <p className="text-xs text-rose-200">
              {error || 'The decrypted image could not be rendered inline by this browser.'}
            </p>
            <div className="flex items-center justify-center gap-2 pt-1">
              {onRetry && (
                <button
                  type="button"
                  onClick={onRetry}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-white text-xs font-semibold"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  <span>Retry</span>
                </button>
              )}
              {onDownload && (
                <button
                  type="button"
                  onClick={onDownload}
                  disabled={downloading}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-500 text-white text-xs font-semibold disabled:opacity-50"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>{downloading ? 'Downloading...' : 'Download Safely'}</span>
                </button>
              )}
            </div>
          </div>
        ) : previewUrl && isImage ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={previewUrl}
            alt={fileName}
            onError={() => setImgRenderFailed(true)}
            className="max-w-full max-h-[82vh] rounded-lg shadow-2xl object-contain bg-white"
          />
        ) : previewUrl && isPdf ? (
          <div className="w-full max-w-4xl flex flex-col gap-2">
            <iframe
              src={previewUrl}
              title={`PDF Preview: ${fileName}`}
              className="w-full h-[78vh] rounded-lg bg-white shadow-2xl border border-slate-700"
            />
            <div className="flex items-center justify-between text-xs text-slate-300 px-1">
              <span>If the PDF does not display inline in your browser, use secure download.</span>
              {onDownload ? (
                <button
                  type="button"
                  onClick={onDownload}
                  disabled={downloading}
                  className="inline-flex items-center gap-1 text-teal-300 hover:text-teal-200 font-semibold"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>Download PDF</span>
                </button>
              ) : (
                <a
                  href={previewUrl}
                  download={fileName}
                  className="inline-flex items-center gap-1 text-teal-300 hover:text-teal-200 font-semibold"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>Download PDF</span>
                </a>
              )}
            </div>
          </div>
        ) : (
          <div className="bg-white rounded-xl p-8 max-w-md text-center text-slate-700 space-y-3 shadow-xl">
            <FileText className="w-12 h-12 text-slate-400 mx-auto" />
            <p className="text-sm font-bold text-slate-900">{fileName}</p>
            <p className="text-xs text-slate-500">
              Preview is restricted for this file format ({resolvedMime}) for your security.
            </p>
            {onDownload ? (
              <button
                type="button"
                onClick={onDownload}
                disabled={downloading}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-500 text-white text-xs font-semibold disabled:opacity-50"
              >
                <Download className="w-4 h-4" />
                <span>{downloading ? 'Downloading...' : 'Download File'}</span>
              </button>
            ) : (
              previewUrl && (
                <a
                  href={previewUrl}
                  download={fileName}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-500 text-white text-xs font-semibold"
                >
                  <Download className="w-4 h-4" />
                  <span>Download File</span>
                </a>
              )
            )}
          </div>
        )}
      </div>
    </div>
  );
}

interface DocumentUploadPreviewProps {
  label: string;
  helperText?: string;
  required?: boolean;
  value: LocalUploadedDocument | null;
  onChange: (doc: LocalUploadedDocument | null) => void;
  accept?: string;
}

export function DocumentUploadPreview({
  label,
  helperText,
  required = false,
  value,
  onChange,
  accept = 'application/pdf,image/jpeg,image/png,.pdf,.jpg,.jpeg,.png',
}: DocumentUploadPreviewProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number>(0);
  const [reading, setReading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setError(null);
    const file = e.target.files?.[0];
    if (!file) return;

    if (file.size === 0) {
      setError('Document file cannot be empty. Please upload a PDF, PNG, or JPEG file (max 10 MB).');
      if (inputRef.current) inputRef.current.value = '';
      return;
    }

    if (file.size > MAX_FILE_SIZE_BYTES) {
      setError('File exceeds the 10 MB maximum size limit. Accepted formats: PDF, PNG, JPEG.');
      if (inputRef.current) inputRef.current.value = '';
      return;
    }

    const rawMime = (file.type || '').split(';')[0].trim().toLowerCase();
    const isGenericOrMissingMime = GENERIC_BROWSER_MIMES.has(rawMime);
    const declaredCanonicalMime = isGenericOrMissingMime
      ? null
      : MIME_ALIAS_TO_CANONICAL[rawMime] || null;

    if (!isGenericOrMissingMime && !declaredCanonicalMime) {
      setError('Unsupported file format. Please upload a JPEG, PNG, or PDF file (max 10 MB).');
      if (inputRef.current) inputRef.current.value = '';
      return;
    }

    const ext = getLowerExtension(file.name);
    if (ext && !ALLOWED_EXTENSIONS.has(ext)) {
      setError('Unsupported file format. Accepted formats: PDF (.pdf), PNG (.png), and JPEG (.jpg, .jpeg) up to 10 MB.');
      if (inputRef.current) inputRef.current.value = '';
      return;
    }

    setReading(true);
    setUploadProgress(20);

    const reader = new FileReader();
    reader.onprogress = (ev) => {
      if (ev.lengthComputable) {
        setUploadProgress(Math.min(95, Math.round((ev.loaded / ev.total) * 100)));
      }
    };
    reader.onload = () => {
      const rawDataUrl = typeof reader.result === 'string' ? reader.result : '';
      const base64 = rawDataUrl.includes(',') ? rawDataUrl.split(',')[1] : '';
      const detectedMime = detectFormatFromBase64(base64);

      if (!detectedMime) {
        setReading(false);
        setUploadProgress(0);
        setError('Invalid or corrupted file signature. Please upload a valid PDF, PNG, or JPEG file (max 10 MB).');
        if (inputRef.current) inputRef.current.value = '';
        return;
      }

      if (ext && EXT_TO_CANONICAL_MIME[ext] !== detectedMime) {
        setReading(false);
        setUploadProgress(0);
        setError('File extension does not match the actual file content. Accepted formats: PDF, PNG, JPEG (max 10 MB).');
        if (inputRef.current) inputRef.current.value = '';
        return;
      }

      if (declaredCanonicalMime && declaredCanonicalMime !== detectedMime) {
        setReading(false);
        setUploadProgress(0);
        setError('Declared file type does not match actual document content. Accepted formats: PDF, PNG, JPEG (max 10 MB).');
        if (inputRef.current) inputRef.current.value = '';
        return;
      }

      const canonicalDataUrl = `data:${detectedMime};base64,${base64}`;
      setUploadProgress(100);
      setReading(false);
      onChange({
        id: `local-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
        fileName: file.name,
        mimeType: detectedMime,
        sizeBytes: file.size,
        base64Content: base64,
        dataUrl: canonicalDataUrl,
        label,
      });
    };
    reader.onerror = () => {
      setReading(false);
      setUploadProgress(0);
      setError('Failed to read the selected file. Please try again.');
    };
    reader.readAsDataURL(file);
  };

  const handleRemove = () => {
    setError(null);
    setUploadProgress(0);
    if (inputRef.current) inputRef.current.value = '';
    onChange(null);
  };

  const isImage = value?.mimeType.startsWith('image/') && !value.mimeType.includes('svg');

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <label className="text-xs font-semibold text-slate-800">
          {label} {required && <span className="text-rose-600">*</span>}
        </label>
        <span className="text-[11px] text-slate-500">JPG, PNG or PDF • Max 10 MB</span>
      </div>
      {helperText && <p className="text-xs text-slate-500">{helperText}</p>}

      <input
        ref={inputRef}
        type="file"
        accept={accept}
        onChange={handleFileChange}
        className="hidden"
        aria-label={label}
      />

      {!value ? (
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          disabled={reading}
          className="w-full rounded-xl border-2 border-dashed border-slate-300 hover:border-teal-500 bg-slate-50/70 hover:bg-teal-50/40 p-5 text-center transition-colors flex flex-col items-center justify-center gap-2"
        >
          {reading ? (
            <>
              <Loader2 className="w-6 h-6 text-teal-600 animate-spin" />
              <span className="text-xs font-semibold text-teal-700">
                Preparing encrypted upload ({uploadProgress}%)...
              </span>
            </>
          ) : (
            <>
              <Upload className="w-6 h-6 text-teal-600" />
              <span className="text-xs font-semibold text-slate-700">
                Tap or click to upload document
              </span>
              <span className="text-[11px] text-slate-500">
                Stored privately with AES-256 encryption — never exposed via public URLs
              </span>
            </>
          )}
        </button>
      ) : (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-3 flex items-center gap-3">
          {/* Tappable thumbnail */}
          <button
            type="button"
            onClick={() => setPreviewOpen(true)}
            className="w-14 h-14 rounded-lg border border-slate-200 bg-white overflow-hidden shrink-0 flex items-center justify-center hover:ring-2 hover:ring-teal-500 transition-all"
            title="Tap to open full-screen preview"
          >
            {isImage ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={value.dataUrl}
                alt={value.fileName}
                className="w-full h-full object-cover"
              />
            ) : (
              <FileText className="w-7 h-7 text-teal-600" />
            )}
          </button>

          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-1.5">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
              <p className="text-xs font-semibold text-slate-900 truncate">{value.fileName}</p>
            </div>
            <p className="text-[11px] text-slate-500 mt-0.5">
              {formatFileSize(value.sizeBytes)} • Ready for encrypted submission
            </p>
            <div className="flex items-center gap-3 mt-1.5">
              <button
                type="button"
                onClick={() => setPreviewOpen(true)}
                className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:text-teal-800"
              >
                <Eye className="w-3.5 h-3.5" />
                <span>Preview</span>
              </button>
              <button
                type="button"
                onClick={() => inputRef.current?.click()}
                className="text-xs font-semibold text-slate-600 hover:text-slate-800"
              >
                Replace
              </button>
              <button
                type="button"
                onClick={handleRemove}
                className="inline-flex items-center gap-1 text-xs font-semibold text-rose-600 hover:text-rose-700"
              >
                <Trash2 className="w-3.5 h-3.5" />
                <span>Remove</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {error && (
        <div className="flex items-center gap-1.5 text-xs text-rose-600 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {value && (
        <DocumentPreviewModal
          isOpen={previewOpen}
          onClose={() => setPreviewOpen(false)}
          fileName={value.fileName}
          mimeType={value.mimeType}
          previewUrl={value.dataUrl}
        />
      )}
    </div>
  );
}
