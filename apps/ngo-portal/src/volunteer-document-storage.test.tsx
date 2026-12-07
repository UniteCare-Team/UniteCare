import test, { describe, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import React, { useState } from 'react';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import {
  ServiceUnavailableError,
  getSafeUserErrorMessage,
} from '@unitecare/api-client';
import {
  DocumentUploadPreview,
  type LocalUploadedDocument,
} from '@/components/volunteers/DocumentUploadPreview';

describe('Volunteer private document upload & retry safety', () => {
  afterEach(() => {
    cleanup();
  });

  test('1. DocumentUploadPreview rejects image/webp cleanly while allowing JPEG, PNG, and PDF', async () => {
    function Harness() {
      const [doc, setDoc] = useState<LocalUploadedDocument | null>(null);
      return (
        <div>
          <DocumentUploadPreview
            label="Government ID Front"
            required
            value={doc}
            onChange={setDoc}
          />
          <div data-testid="doc-status">{doc ? doc.fileName : 'none'}</div>
        </div>
      );
    }

    const { container } = render(<Harness />);
    const input = container.querySelector('input[type="file"]') as HTMLInputElement;
    assert.ok(input);
    assert.equal(input.accept, 'image/jpeg,image/png,application/pdf');

    // Reject WebP (unsupported by backend document store)
    const webp = new window.File(['webp-bytes'], 'id.webp', { type: 'image/webp' });
    fireEvent.change(input, { target: { files: [webp] } });

    await waitFor(() => {
      assert.match(container.textContent || '', /Unsupported file format.*JPEG, PNG, or PDF/i);
      assert.equal(screen.getByTestId('doc-status').textContent, 'none');
    });

    // Accept valid PNG and preserve state
    const png = new window.File([new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])], 'aadhaar.png', {
      type: 'image/png',
    });
    fireEvent.change(input, { target: { files: [png] } });

    await waitFor(() => {
      assert.equal(screen.getByTestId('doc-status').textContent, 'aadhaar.png');
    });
  });

  test('2. Storage diagnostic error codes map to safe user guidance without leaking backend secrets', () => {
    const cases: Array<[number, string, string]> = [
      [
        503,
        'DOCUMENT_STORAGE_BUCKET_NOT_FOUND',
        'The configured private document storage bucket could not be found. Please contact a UniteCare administrator.',
      ],
      [
        503,
        'DOCUMENT_STORAGE_MISCONFIGURED',
        'Document storage is not properly configured on the server. Please contact a UniteCare administrator.',
      ],
      [
        503,
        'DOCUMENT_STORAGE_AUTH_ERROR',
        'Document storage credentials could not be authenticated by the server. Please contact a UniteCare administrator.',
      ],
      [
        503,
        'DOCUMENT_STORAGE_PERMISSION_DENIED',
        'Document storage rejected access permissions for the private bucket. Please contact a UniteCare administrator.',
      ],
      [
        503,
        'DOCUMENT_STORAGE_UNAVAILABLE',
        'Private document storage is temporarily unavailable.',
      ],
    ];

    for (const [status, code, detail] of cases) {
      const err = new ServiceUnavailableError(status, detail, { errorCode: code }, code as any);
      assert.equal(getSafeUserErrorMessage(err), detail);
    }
  });

  test('3. Volunteer Apply page preserves submission idempotency key and Retry Submission UX across transient errors', () => {
    const pagePath = path.join(
      process.cwd(),
      'src',
      'app',
      '(public)',
      'volunteer',
      'apply',
      'page.tsx'
    );
    const source = fs.readFileSync(pagePath, 'utf8');
    assert.ok(source.includes('submissionIdempotencyKey'));
    assert.ok(source.includes('canRetrySubmission'));
    assert.ok(source.includes('Retry Submission'));
    assert.ok(source.includes('apiClient.volunteers.createApplication'));
    assert.equal(source.includes('SUPABASE_SERVICE_ROLE_KEY'), false);
    assert.equal(source.includes('/storage/v1/object/public/'), false);
  });
});
