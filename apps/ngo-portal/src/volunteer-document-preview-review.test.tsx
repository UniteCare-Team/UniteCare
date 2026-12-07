import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import {
  ForbiddenError,
  NotFoundError,
  UnauthorizedError,
  type VolunteerApplicationDetailDTO,
  type VolunteerApplicationSummaryDTO,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { VolunteerApplicationsTab } from '@/components/volunteers/VolunteerApplicationsTab';
import { resolveSafePreviewFormat } from '@/components/volunteers/DocumentUploadPreview';

const SUMMARY: VolunteerApplicationSummaryDTO = {
  id: 'app-vol-1',
  application_code: 'UC-VOL-2026-001',
  user_id: 'user-vol-1',
  organization_id: 'org-1',
  organization_name: 'Seva Foundation',
  branch_id: 'branch-1',
  branch_name: 'South Kolkata Branch',
  full_name: 'Ananya Sengupta',
  calculated_age: 29,
  is_minor: false,
  primary_phone: '+919830023301',
  email: 'ananya@example.com',
  city_locality: 'Ballygunge',
  district: 'Kolkata',
  state: 'West Bengal',
  occupation: 'employed',
  areas_of_interest: ['education'],
  skills: ['Teaching'],
  status: 'submitted',
  background_check_status: 'not_started',
  gov_id_status: 'pending',
  submitted_at: '2026-12-06T10:00:00Z',
  created_at: '2026-12-06T10:00:00Z',
  updated_at: '2026-12-06T10:00:00Z',
};

const DETAIL: VolunteerApplicationDetailDTO = {
  ...SUMMARY,
  date_of_birth: '1997-08-21',
  gender: 'female',
  whatsapp_same_as_primary: true,
  whatsapp_phone: '+919830023301',
  address_line: '19 Gariahat Road',
  pin_code: '700019',
  country: 'India',
  emergency_contact_name: 'Subrata Sengupta',
  emergency_contact_relationship: 'Father',
  emergency_contact_phone: '+919830088877',
  availability_days: ['saturday'],
  availability_time_slots: ['morning'],
  preferred_hours_per_week: 6,
  qualifications: [],
  has_prior_experience: false,
  experience_entries: [],
  government_id_document_id: 'gov-1',
  government_id_metadata: {
    id: 'gov-1',
    user_id: 'user-vol-1',
    document_type: 'masked_aadhaar',
    document_number_masked: 'XXXXXXXX9012',
    front_mime_type: 'image/png',
    front_file_size: 4096,
    has_back_side: true,
    back_mime_type: 'image/jpeg',
    back_file_size: 5120,
    is_encrypted: true,
    verification_status: 'pending',
    created_at: '2026-12-06T10:00:00Z',
  },
  medical_info_consent_given: false,
  documents: [
    {
      id: 'supp-1',
      application_id: 'app-vol-1',
      category: 'qualification',
      title: 'First Aid Certificate',
      file_name: 'first_aid_cert.pdf',
      mime_type: 'application/pdf',
      file_size_bytes: 12000,
      is_encrypted: true,
      verification_status: 'pending',
      created_at: '2026-12-06T10:00:00Z',
    },
  ],
  consents: [
    {
      id: 'c-1',
      consent_type: 'volunteer_declaration',
      agreement_version: '1.0',
      accepted: true,
      accepted_at: '2026-12-06T10:00:00Z',
    },
  ],
  events: [],
};

describe('NGO Volunteer Application Document Preview & Human Review', () => {
  const originalVolMethods = { ...apiClient.volunteers };
  const origCreateObjectUrl = URL.createObjectURL;
  const origRevokeObjectUrl = URL.revokeObjectURL;
  const createdUrls: string[] = [];

  beforeEach(() => {
    createdUrls.length = 0;
    let urlSeq = 0;
    URL.createObjectURL = () => {
      urlSeq += 1;
      const u = `blob:http://localhost:3000/mock-doc-${urlSeq}`;
      createdUrls.push(u);
      return u;
    };
    URL.revokeObjectURL = () => {};

    apiClient.volunteers.listOrgApplications = async () => ({
      items: [SUMMARY],
      total: 1,
      page: 1,
      page_size: 20,
    });
    apiClient.volunteers.getOrgApplication = async () => DETAIL;
  });

  afterEach(() => {
    cleanup();
    Object.assign(apiClient.volunteers, originalVolMethods);
    URL.createObjectURL = origCreateObjectUrl;
    URL.revokeObjectURL = origRevokeObjectUrl;
  });

  test('1. Displays entered name, DOB, Gov ID details, front/back previews, and PDF supporting document preview', async () => {
    const fetchedSides: string[] = [];
    apiClient.volunteers.fetchOrgGovIdFile = async (_orgId, _appId, side) => {
      fetchedSides.push(side);
      return {
        blob: new Blob([new Uint8Array([1, 2, 3])], {
          type: side === 'front' ? 'image/png' : 'image/jpeg',
        }),
        contentType: side === 'front' ? 'image/png' : 'image/jpeg',
        fileName: `GovID-masked_aadhaar-${side}.${side === 'front' ? 'png' : 'jpg'}`,
      };
    };
    apiClient.volunteers.fetchOrgDocumentFile = async () => ({
      blob: new Blob([new Uint8Array([0x25, 0x50, 0x44, 0x46])], {
        type: 'application/pdf',
      }),
      contentType: 'application/pdf',
      fileName: 'first_aid_cert.pdf',
    });

    render(
      <VolunteerApplicationsTab
        organizationId="org-1"
        branches={[{ id: 'branch-1', organization_id: 'org-1', name: 'South Kolkata Branch' } as any]}
        onChanged={() => {}}
      />
    );

    const reviewBtn = await screen.findByRole('button', { name: 'Review' });
    fireEvent.click(reviewBtn);

    // Entered details & human comparison banner visible
    await screen.findByText(/Applicant Identity & Entered Details/i);
    assert.ok(screen.getAllByText(/Ananya Sengupta/).length >= 1);
    assert.ok(screen.getAllByText(/Aug 21, 1997/).length >= 1);
    assert.ok(screen.getAllByText(/XXXXXXXX9012/).length >= 1);
    assert.ok(screen.getByText(/Human reviewer confirmation required/i));

    // Preview Gov ID Front (PNG image)
    fireEvent.click(screen.getByRole('button', { name: /Preview Front/i }));
    await waitFor(() => {
      const img = screen.getByAltText('GovID-masked_aadhaar-front.png') as HTMLImageElement;
      assert.ok(img.src.startsWith('blob:'));
    });
    assert.deepEqual(fetchedSides, ['front']);

    // Preview Gov ID Back (JPEG image)
    fireEvent.click(screen.getByRole('button', { name: /Preview Back/i }));
    await waitFor(() => {
      const img = screen.getByAltText('GovID-masked_aadhaar-back.jpg') as HTMLImageElement;
      assert.ok(img.src.startsWith('blob:'));
    });
    assert.deepEqual(fetchedSides, ['front', 'back']);

    // Preview Supporting PDF (iframe)
    const previewBtns = screen.getAllByRole('button', { name: 'Preview' });
    fireEvent.click(previewBtns[0]);
    await waitFor(() => {
      const frame = screen.getByTitle('Preview: first_aid_cert.pdf') as HTMLIFrameElement;
      assert.ok(frame.src.startsWith('blob:'));
    });
  });

  test('2. Surfaces 403, 401 expired session, and 404 missing object errors clearly with Retry & Download fallback', async () => {
    let callCount = 0;
    let downloadCalled = false;
    apiClient.volunteers.fetchOrgGovIdFile = async (_org, _app, _side, opts) => {
      if (opts?.download) {
        downloadCalled = true;
        return {
          blob: new Blob([new Uint8Array([1, 2, 3])], { type: 'image/png' }),
          contentType: 'image/png',
          fileName: 'gov-front.png',
        };
      }
      callCount += 1;
      if (callCount === 1) {
        throw new ForbiddenError('Access denied for this application.', 'Access denied for this application.');
      }
      if (callCount === 2) {
        throw new UnauthorizedError('Expired', 'Expired');
      }
      throw new NotFoundError('Document file not found in private storage.', 'Document file not found in private storage.');
    };

    render(
      <VolunteerApplicationsTab organizationId="org-1" branches={[]} onChanged={() => {}} />
    );

    fireEvent.click(await screen.findByRole('button', { name: 'Review' }));
    await screen.findByText(/Applicant Identity & Entered Details/i);

    // Attempt 1: 403 Forbidden
    fireEvent.click(screen.getByRole('button', { name: /Preview Front/i }));
    await screen.findByText(/Access denied for this application\./i);

    // Retry -> Attempt 2: 401 Expired Session
    fireEvent.click(screen.getByRole('button', { name: /Retry/i }));
    await screen.findByText(/session has expired/i);

    // Retry -> Attempt 3: 404 Missing storage object
    fireEvent.click(screen.getByRole('button', { name: /Retry/i }));
    await screen.findByText(/not found in private storage/i);

    // Secure download fallback works when inline preview fails
    fireEvent.click(screen.getByRole('button', { name: /Download Safely/i }));
    await waitFor(() => {
      assert.equal(downloadCalled, true);
    });
  });

  test('3. Human Gov ID verification decision submits via reviewOrgGovId (never auto-approved)', async () => {
    let reviewedDecision: string | null = null;
    apiClient.volunteers.reviewOrgGovId = async (_org, _app, payload) => {
      reviewedDecision = payload.decision;
      return {
        ...DETAIL.government_id_metadata!,
        verification_status: payload.decision,
      };
    };

    render(
      <VolunteerApplicationsTab organizationId="org-1" branches={[]} onChanged={() => {}} />
    );

    fireEvent.click(await screen.findByRole('button', { name: 'Review' }));
    await screen.findByText(/Verify ID Match/i);

    fireEvent.click(screen.getByRole('button', { name: /Verify ID Match/i }));
    await waitFor(() => {
      assert.equal(reviewedDecision, 'approved');
    });
  });

  test('4. resolveSafePreviewFormat normalizes aliases, falls back from octet-stream by extension, and blocks SVG/HTML', () => {
    assert.deepEqual(resolveSafePreviewFormat('application/pdf; charset=utf-8', 'doc.pdf'), {
      kind: 'pdf',
      resolvedMime: 'application/pdf',
    });
    assert.deepEqual(resolveSafePreviewFormat('application/octet-stream', 'photo.jpg'), {
      kind: 'image',
      resolvedMime: 'image/jpeg',
    });
    assert.deepEqual(resolveSafePreviewFormat('image/x-png', 'scan.png'), {
      kind: 'image',
      resolvedMime: 'image/png',
    });
    assert.equal(resolveSafePreviewFormat('image/svg+xml', 'xss.svg').kind, 'unsupported');
    assert.equal(resolveSafePreviewFormat('text/html', 'page.html').kind, 'unsupported');
  });
});
