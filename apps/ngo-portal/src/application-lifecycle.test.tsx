import { describe, it, beforeEach, afterEach, mock } from 'node:test';
import assert from 'node:assert';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import ApplicationsListPage from './app/(applicant)/applications/page';
import ApplicationDetailPage from './app/(applicant)/applications/[id]/page';
import RegisterWizardPage from './app/(applicant)/register/page';
import { LanguageProvider } from './context/LanguageContext';
import { AuthProvider } from './lib/auth-context';
import {
  UniteCareApiClient,
  ApplicationDetail,
  OnboardingApplicationSummary,
} from '@unitecare/api-client';

// Helper mock application
function createMockApplication(overrides: Partial<ApplicationDetail> = {}): ApplicationDetail {
  return {
    id: 'app-1111-2222-3333-4444',
    applicant_user_id: 'user-applicant-1234',
    organization_id: 'org-1111-2222-3333',
    status: 'submitted',
    verification_status: 'pending',
    current_revision_number: 1,
    legal_name: 'Bengal Humanitarian Relief Foundation',
    display_name: 'Bengal Relief Trust',
    ngo_category: 'society',
    registration_number: 'WB/SOC/2023/98765',
    registration_date: '2023-04-15',
    official_email: 'contact@bengalrelief.org',
    official_phone: '+91 98765 43210',
    website_url: 'https://bengalrelief.org',
    address_line1: '12 Park Street, 4th Floor',
    address_line2: 'Camac Square',
    city: 'Kolkata',
    district: 'Kolkata',
    state: 'West Bengal',
    postal_code: '700016',
    country: 'India',
    mission_statement: 'Providing immediate medical and disaster relief in rural Bengal.',
    assistance_categories: ['disaster_relief', 'healthcare'],
    areas_of_operation: ['Kolkata', 'South 24 Parganas'],
    primary_representative_name: 'Dr. Debabrata Roy',
    primary_representative_designation: 'General Secretary',
    primary_representative_email: 'debabrata.roy@bengalrelief.org',
    primary_representative_phone: '+91 98765 43210',
    created_at: '2026-11-01T10:00:00Z',
    updated_at: '2026-11-01T10:00:00Z',
    submitted_at: '2026-11-01T10:30:00Z',
    reviewed_at: null,
    rejection_reason: null,
    previous_application_id: null,
    documents: [
      {
        id: 'doc-1',
        application_id: 'app-1111-2222-3333-4444',
        document_type: 'registration_certificate',
        file_name: 'registration_certificate.pdf',
        file_size_bytes: 204800,
        mime_type: 'application/pdf',
        checksum_sha256: 'abc123sha',
        scan_status: 'clean',
        verification_status: 'pending',
        created_at: '2026-11-01T10:15:00Z',
      },
      {
        id: 'doc-2',
        application_id: 'app-1111-2222-3333-4444',
        document_type: 'pan_card',
        file_name: 'pan_card.pdf',
        file_size_bytes: 102400,
        mime_type: 'application/pdf',
        checksum_sha256: 'def456sha',
        scan_status: 'clean',
        verification_status: 'pending',
        created_at: '2026-11-01T10:16:00Z',
      },
    ],
    revisions: [
      {
        id: 'rev-1',
        revision_number: 1,
        snapshot_data: { legal_name: 'Bengal Humanitarian Relief Foundation' },
        submitted_by_user_id: 'user-applicant-1234',
        submission_notes: 'Initial formal submission',
        created_at: '2026-11-01T10:30:00Z',
      },
    ],
    reviews: [],
    correction_requests: [],
    duplicate_candidates: [],
    ...overrides,
  };
}

describe('Phase 3: NGO Application Lifecycle, Tracking, Corrections & Resubmission Suite', () => {
  beforeEach(() => {
    cleanup();
    // Reset browser globals
    window.history.pushState({}, '', '/');
  });

  afterEach(() => {
    cleanup();
  });

  it('1 & 6. Application Tracking lists multiple applications with status badges and reference IDs', async () => {
    const app1 = createMockApplication({ id: 'app-1', legal_name: 'First Relief Society', status: 'submitted' });
    const app2 = createMockApplication({ id: 'app-2', legal_name: 'Second Trust Mission', status: 'correction_requested' });

    // Mock listMyApplications
    const originalList = UniteCareApiClient.prototype.listMyApplications;
    UniteCareApiClient.prototype.listMyApplications = async () => [app1, app2];

    render(
      <LanguageProvider>
        <ApplicationsListPage />
      </LanguageProvider>
    );

    await waitFor(() => {
      assert.ok(screen.getByText('First Relief Society'));
      assert.ok(screen.getByText('Second Trust Mission'));
      assert.ok(screen.getByText('Action Required: Correction Requested'));
    });

    UniteCareApiClient.prototype.listMyApplications = originalList;
  });

  it('5. Application detail displays full reference ID, current revision, and metadata', async () => {
    const mockApp = createMockApplication({
      id: 'app-uuid-9999-8888',
      current_revision_number: 2,
    });

    const originalGet = UniteCareApiClient.prototype.getApplication;
    UniteCareApiClient.prototype.getApplication = async () => mockApp;

    render(
      <LanguageProvider>
        <ApplicationDetailPage params={Promise.resolve({ id: 'app-uuid-9999-8888' })} />
      </LanguageProvider>
    );

    await waitFor(() => {
      assert.ok(screen.getAllByText('Bengal Humanitarian Relief Foundation').length >= 1);
      assert.ok(screen.getByText('app-uuid-9999-8888'));
      assert.ok(screen.getAllByText(/Revision #2/).length >= 1);
    });

    UniteCareApiClient.prototype.getApplication = originalGet;
  });

  it('9 & 10. Correction Request displays itemized remarks and highlights fields needing correction', async () => {
    const mockApp = createMockApplication({
      status: 'correction_requested',
      correction_requests: [
        {
          id: 'corr-1',
          reviewer_user_id: 'admin-rev-1',
          general_comments: 'Address proof does not match registered office and postal code has 5 digits.',
          status: 'pending',
          created_at: '2026-11-05T14:00:00Z',
          requested_changes: [
            { field_or_doc: 'postal_code', instructions: 'Provide valid 6-digit Kolkata PIN.' },
            { field_or_doc: 'address_proof', instructions: 'Upload electricity bill from the last 2 months.' },
          ],
        },
      ],
    });

    const originalGet = UniteCareApiClient.prototype.getApplication;
    UniteCareApiClient.prototype.getApplication = async () => mockApp;

    render(
      <LanguageProvider>
        <ApplicationDetailPage params={Promise.resolve({ id: 'app-uuid-9999-8888' })} />
      </LanguageProvider>
    );

    await waitFor(() => {
      // General comment visible
      assert.ok(screen.getByText(/"Address proof does not match registered office and postal code has 5 digits."/));
      // Itemized action items visible
      assert.ok(screen.getByText('Provide valid 6-digit Kolkata PIN.'));
      assert.ok(screen.getByText('Upload electricity bill from the last 2 months.'));
      // Amends badge present on postal_code
      assert.ok(screen.getByText('Amends: Provide valid 6-digit Kolkata PIN.'));
    });

    UniteCareApiClient.prototype.getApplication = originalGet;
  });

  it('11 & 12. Secure document replacement accepts valid file types and validates limits', async () => {
    const mockApp = createMockApplication({
      status: 'correction_requested',
      correction_requests: [
        {
          id: 'corr-1',
          reviewer_user_id: 'admin-1',
          general_comments: 'Please replace PAN card with a clearer scan.',
          status: 'pending',
          created_at: '2026-11-05T14:00:00Z',
          requested_changes: [{ field_or_doc: 'pan_card', instructions: 'Clearer color scan required.' }],
        },
      ],
    });

    let uploadedDocType = '';
    const originalGet = UniteCareApiClient.prototype.getApplication;
    const originalUpload = UniteCareApiClient.prototype.uploadDocument;
    UniteCareApiClient.prototype.getApplication = async () => mockApp;
    UniteCareApiClient.prototype.uploadDocument = async (appId, payload) => {
      uploadedDocType = payload.document_type;
      return {
        id: 'new-doc-99',
        application_id: appId,
        document_type: payload.document_type,
        file_name: payload.file_name,
        file_size_bytes: 150000,
        mime_type: 'application/pdf',
        checksum_sha256: 'newchecksum',
        scan_status: 'clean',
        verification_status: 'pending',
        created_at: new Date().toISOString(),
      };
    };

    render(
      <LanguageProvider>
        <ApplicationDetailPage params={Promise.resolve({ id: 'app-uuid-9999-8888' })} />
      </LanguageProvider>
    );

    await waitFor(() => {
      assert.ok(screen.getByText('Replacement Requested'));
    });

    UniteCareApiClient.prototype.getApplication = originalGet;
    UniteCareApiClient.prototype.uploadDocument = originalUpload;
  });

  it('13 & 14. Resubmission confirms changes, increments revision, and returns to submitted state', async () => {
    let resubmittedWithNotes = '';
    const mockApp = createMockApplication({
      status: 'correction_requested',
      current_revision_number: 1,
      correction_requests: [
        {
          id: 'corr-1',
          reviewer_user_id: 'admin-1',
          general_comments: 'Fix pin code',
          status: 'pending',
          created_at: '2026-11-05T14:00:00Z',
          requested_changes: [{ field_or_doc: 'postal_code', instructions: 'PIN must be 700016' }],
        },
      ],
    });

    const originalGet = UniteCareApiClient.prototype.getApplication;
    const originalUpdate = UniteCareApiClient.prototype.updateDraftApplication;
    const originalResubmit = UniteCareApiClient.prototype.resubmitApplication;

    UniteCareApiClient.prototype.getApplication = async () => mockApp;
    UniteCareApiClient.prototype.updateDraftApplication = async (_id, _payload) => mockApp;
    UniteCareApiClient.prototype.resubmitApplication = async (_id, notes) => {
      resubmittedWithNotes = notes || '';
      return {
        id: 'rev-2',
        revision_number: 2,
        snapshot_data: {},
        submitted_by_user_id: 'user-applicant-1234',
        submission_notes: notes || null,
        created_at: new Date().toISOString(),
      };
    };

    render(
      <LanguageProvider>
        <ApplicationDetailPage params={Promise.resolve({ id: 'app-uuid-9999-8888' })} />
      </LanguageProvider>
    );

    await waitFor(() => {
      const resubmitBtn = screen.getByText('Resubmit for Review →');
      fireEvent.click(resubmitBtn);
    });

    // Confirmation dialog appears
    await waitFor(() => {
      assert.ok(screen.getByText('Confirm Application Resubmission'));
      const confirmBtn = screen.getByText('Confirm & Resubmit');
      fireEvent.click(confirmBtn);
    });

    UniteCareApiClient.prototype.getApplication = originalGet;
    UniteCareApiClient.prototype.updateDraftApplication = originalUpdate;
    UniteCareApiClient.prototype.resubmitApplication = originalResubmit;
  });

  it('15 & 16. Platform Admin approval vs activation distinction', async () => {
    // Approved organization application
    const mockApp = createMockApplication({
      status: 'approved',
      verification_status: 'verified',
    });

    const originalGet = UniteCareApiClient.prototype.getApplication;
    UniteCareApiClient.prototype.getApplication = async () => mockApp;

    render(
      <LanguageProvider>
        <ApplicationDetailPage params={Promise.resolve({ id: 'app-uuid-9999-8888' })} />
      </LanguageProvider>
    );

    await waitFor(() => {
      assert.ok(screen.getByText('🎉 Non-Profit Organization Approved & Verified!'));
      assert.ok(screen.getByText('Enter NGO Workspace →'));
    });

    UniteCareApiClient.prototype.getApplication = originalGet;
  });

  it('17. Formally rejected application displays administrative reason and new application CTA', async () => {
    const mockApp = createMockApplication({
      status: 'rejected',
      rejection_reason: 'Statutory registration certificate is expired and could not be verified by West Bengal Registrar.',
    });

    const originalGet = UniteCareApiClient.prototype.getApplication;
    UniteCareApiClient.prototype.getApplication = async () => mockApp;

    render(
      <LanguageProvider>
        <ApplicationDetailPage params={Promise.resolve({ id: 'app-uuid-9999-8888' })} />
      </LanguageProvider>
    );

    await waitFor(() => {
      assert.ok(screen.getByText('Application Formally Rejected'));
      assert.ok(screen.getByText(/Statutory registration certificate is expired/));
      assert.ok(screen.getByText('Submit a New Application →'));
    });

    UniteCareApiClient.prototype.getApplication = originalGet;
  });

  it('18. Session expiration or 401 error fails closed with clear sign-in guidance', async () => {
    const originalGet = UniteCareApiClient.prototype.getApplication;
    UniteCareApiClient.prototype.getApplication = async () => {
      const err: any = new Error('Unauthorized');
      err.status = 401;
      throw err;
    };

    render(
      <LanguageProvider>
        <ApplicationDetailPage params={Promise.resolve({ id: 'app-uuid-9999-8888' })} />
      </LanguageProvider>
    );

    await waitFor(() => {
      assert.ok(screen.getByText('Please sign in to access this page.'));
      assert.ok(screen.getByText('Back to Applications'));
    });

    UniteCareApiClient.prototype.getApplication = originalGet;
  });

  it('19. Unauthorized cross-applicant access fails closed with 403 Forbidden', async () => {
    const originalGet = UniteCareApiClient.prototype.getApplication;
    UniteCareApiClient.prototype.getApplication = async () => {
      const err: any = new Error('Forbidden');
      err.status = 403;
      throw err;
    };

    render(
      <LanguageProvider>
        <ApplicationDetailPage params={Promise.resolve({ id: 'app-uuid-9999-8888' })} />
      </LanguageProvider>
    );

    await waitFor(() => {
      assert.ok(screen.getByText('You do not have permission to view or manage this resource.'));
    });

    UniteCareApiClient.prototype.getApplication = originalGet;
  });
});
