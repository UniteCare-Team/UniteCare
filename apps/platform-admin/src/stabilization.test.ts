import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  getDocumentPreviewKind,
  extractFilenameFromDisposition,
} from './lib/document-preview';

test('Issue 1: getDocumentPreviewKind classifies PDF, raster images, and unsafe/unsupported types accurately', () => {
  assert.equal(
    getDocumentPreviewKind({ mime_type: 'application/pdf', file_name: 'cert.pdf' }),
    'pdf'
  );
  assert.equal(
    getDocumentPreviewKind({ mime_type: 'application/octet-stream', file_name: 'REG_CERT.PDF' }),
    'pdf'
  );
  assert.equal(
    getDocumentPreviewKind({ mime_type: 'image/png', file_name: 'pan.png' }),
    'image'
  );
  assert.equal(
    getDocumentPreviewKind({ mime_type: 'image/jpeg', file_name: 'address.jpg' }),
    'image'
  );
  // Security: SVG and HTML must NOT be previewed inline
  assert.equal(
    getDocumentPreviewKind({ mime_type: 'image/svg+xml', file_name: 'logo.svg' }),
    'unsupported'
  );
  assert.equal(
    getDocumentPreviewKind({ mime_type: 'text/html', file_name: 'malicious.html' }),
    'unsupported'
  );
  // Unsupported office documents fall back safely to download-only
  assert.equal(
    getDocumentPreviewKind({
      mime_type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      file_name: 'bylaws.docx',
    }),
    'unsupported'
  );
});

test('Issue 1: extractFilenameFromDisposition preserves original filename from RFC 5987 and quoted headers', () => {
  assert.equal(
    extractFilenameFromDisposition(
      `attachment; filename="Registration Cert 2026.pdf"; filename*=UTF-8''Registration%20Cert%202026.pdf`,
      'fallback.pdf'
    ),
    'Registration Cert 2026.pdf'
  );
  assert.equal(
    extractFilenameFromDisposition('attachment; filename="pan_card.png"', 'fallback.png'),
    'pan_card.png'
  );
  assert.equal(extractFilenameFromDisposition(null, 'original_doc.pdf'), 'original_doc.pdf');
});

test('Issues 1 & 2: Platform Admin review workspace separates Inspect and Download, shows modal errors, and displays correction history', () => {
  const reviewPageSource = fs.readFileSync(
    path.join(process.cwd(), 'src/app/applications/[id]/page.tsx'),
    'utf-8'
  );

  // Separate Inspect and Download actions (old combined label must be gone)
  assert.equal(reviewPageSource.includes('Inspect / Download'), false);
  assert.ok(reviewPageSource.includes('getAdminDocumentPreviewUrl'));
  assert.ok(reviewPageSource.includes('getAdminDocumentDownloadUrl'));
  assert.ok(reviewPageSource.includes('document-preview-modal'));
  assert.ok(reviewPageSource.includes('preview-pdf-frame'));
  assert.ok(reviewPageSource.includes('preview-image-element'));
  assert.ok(reviewPageSource.includes('preview-unsupported-state'));

  // Correction modal errors rendered inside the modal + correction history displayed
  assert.ok(reviewPageSource.includes('correctionModalError'));
  assert.ok(reviewPageSource.includes('correction-modal-error'));
  assert.ok(reviewPageSource.includes('correction-requests-history'));

  // Same-origin browser proxy enforced so session & CSRF cookies match
  assert.ok(reviewPageSource.includes('baseUrl: typeof window !== "undefined" ? "" : undefined'));
});
