/**
 * Mobile Government ID KYC & Member Profile API service for UniteCare Expo Android App.
 * Uses WP5-C Bearer authentication; zero DOM/web dependencies.
 */

import type {
  GovernmentIDMetadataDTO,
  GovernmentIDType,
  MemberSummaryDTO,
  VolunteerInvitationDTO,
} from '@unitecare/api-client';

export interface MobileGovIdUploadPayload {
  document_type: GovernmentIDType;
  document_number?: string;
  front_file_name: string;
  front_mime_type: string;
  front_content_base64: string;
  back_file_name?: string;
  back_mime_type?: string;
  back_content_base64?: string;
}

export class MobileMemberKycService {
  private baseUrl: string;

  constructor(baseUrl: string = '/api/v1') {
    this.baseUrl = baseUrl.replace(/\/+$/, '');
  }

  private async request<T>(
    path: string,
    accessToken: string,
    method: 'GET' | 'POST' | 'PATCH' = 'GET',
    body?: unknown,
    idempotencyKey?: string
  ): Promise<T> {
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${accessToken}`,
    };
    if (idempotencyKey) {
      headers['Idempotency-Key'] = idempotencyKey;
    }

    const res = await fetch(`${this.baseUrl}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `Request failed (${res.status})`);
    }
    return res.json();
  }

  uploadGovernmentId(
    accessToken: string,
    payload: MobileGovIdUploadPayload
  ): Promise<GovernmentIDMetadataDTO> {
    return this.request<GovernmentIDMetadataDTO>(
      '/me/government-id',
      accessToken,
      'POST',
      payload
    );
  }

  getMyGovernmentId(accessToken: string): Promise<GovernmentIDMetadataDTO | null> {
    return this.request<GovernmentIDMetadataDTO | null>(
      '/me/government-id',
      accessToken,
      'GET'
    );
  }

  listMyInvitations(accessToken: string): Promise<VolunteerInvitationDTO[]> {
    return this.request<VolunteerInvitationDTO[]>('/me/invitations', accessToken, 'GET');
  }

  redeemInvitation(
    accessToken: string,
    inviteCode: string
  ): Promise<MemberSummaryDTO> {
    return this.request<MemberSummaryDTO>('/me/invitations/redeem', accessToken, 'POST', {
      invite_code: inviteCode,
    });
  }

  createMembershipRequest(
    accessToken: string,
    payload: { organization_id: string; branch_id?: string; message?: string },
    idempotencyKey?: string
  ): Promise<MemberSummaryDTO> {
    return this.request<MemberSummaryDTO>(
      '/me/membership-requests',
      accessToken,
      'POST',
      payload,
      idempotencyKey
    );
  }
}
