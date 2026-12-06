import React, { useState } from 'react';
import type { GovernmentIDMetadataDTO, GovernmentIDType } from '@unitecare/api-client';
import { MobileButton } from '../components/MobileUI';
import { t } from '../localization/i18n';
import { MobileAuthService } from '../services/auth';

export interface GovernmentIdUploadScreenProps {
  authService: MobileAuthService;
  onUploaded: (doc: GovernmentIDMetadataDTO) => void;
  onBack?: () => void;
}

const MAX_BYTES = 5 * 1024 * 1024;
const ALLOWED_TYPES = ['image/jpeg', 'image/png', 'application/pdf'];

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result || '');
      const comma = result.indexOf(',');
      resolve(comma >= 0 ? result.slice(comma + 1) : result);
    };
    reader.onerror = () => reject(new Error('Failed to read selected file.'));
    reader.readAsDataURL(file);
  });
}

export const GovernmentIdUploadScreen: React.FC<GovernmentIdUploadScreenProps> = ({
  authService,
  onUploaded,
  onBack,
}) => {
  const [docType, setDocType] = useState<GovernmentIDType>('masked_aadhaar');
  const [docNumber, setDocNumber] = useState('');
  const [frontFile, setFrontFile] = useState<File | null>(null);
  const [backFile, setBackFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const validateFile = (file: File): string | null => {
    if (!ALLOWED_TYPES.includes(file.type)) {
      return 'Only JPEG, PNG, or PDF files are allowed.';
    }
    if (file.size > MAX_BYTES) {
      return 'File exceeds maximum allowed size of 5 MB.';
    }
    return null;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!frontFile) {
      setError('Front-side government ID document is required.');
      return;
    }
    const frontErr = validateFile(frontFile);
    if (frontErr) {
      setError(frontErr);
      return;
    }
    if (backFile) {
      const backErr = validateFile(backFile);
      if (backErr) {
        setError(backErr);
        return;
      }
    }

    setUploading(true);
    try {
      const frontBase64 = await fileToBase64(frontFile);
      const backBase64 = backFile ? await fileToBase64(backFile) : undefined;
      const result = await authService.uploadGovernmentId({
        document_type: docType,
        document_number: docNumber.trim() || undefined,
        front_file_name: frontFile.name,
        front_mime_type: frontFile.type,
        front_content_base64: frontBase64,
        back_file_name: backFile?.name,
        back_mime_type: backFile?.type,
        back_content_base64: backBase64,
      });
      onUploaded(result);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : t('networkError'));
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="max-w-md mx-auto p-6 bg-white rounded-xl shadow-sm border border-gray-100 space-y-5">
      {onBack && (
        <button
          type="button"
          onClick={onBack}
          className="text-sm text-gray-500 hover:text-gray-800"
        >
          ← {t('backButton')}
        </button>
      )}

      <div>
        <h1 className="text-xl font-bold text-gray-900">{t('govIdTitle')}</h1>
        <p className="text-xs text-gray-600 mt-1">{t('govIdSubtitle')}</p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label htmlFor="gov-id-type" className="block text-sm font-medium text-gray-700 mb-1">
            {t('govIdTypeLabel')}
          </label>
          <select
            id="gov-id-type"
            value={docType}
            onChange={(e) => setDocType(e.target.value as GovernmentIDType)}
            className="w-full px-3 py-2.5 border border-gray-300 rounded-lg bg-white text-sm"
            disabled={uploading}
          >
            <option value="masked_aadhaar">{t('govIdMaskedAadhaar')}</option>
            <option value="pan_card">{t('govIdPanCard')}</option>
            <option value="voter_id">{t('govIdVoterId')}</option>
            <option value="driving_license">{t('govIdDrivingLicense')}</option>
            <option value="passport">{t('govIdPassport')}</option>
            <option value="other_govt_id">{t('govIdOther')}</option>
          </select>
        </div>

        <div>
          <label htmlFor="gov-id-number" className="block text-sm font-medium text-gray-700 mb-1">
            {t('govIdNumberLabel')}
          </label>
          <input
            id="gov-id-number"
            type="text"
            value={docNumber}
            onChange={(e) => setDocNumber(e.target.value)}
            placeholder="XXXX-1234"
            className="w-full px-3 py-2.5 border border-gray-300 rounded-lg text-sm"
            disabled={uploading}
          />
        </div>

        <div>
          <label htmlFor="gov-id-front" className="block text-sm font-medium text-gray-700 mb-1">
            {t('govIdFrontLabel')}
          </label>
          <input
            id="gov-id-front"
            type="file"
            accept=".jpg,.jpeg,.png,.pdf"
            onChange={(e) => setFrontFile(e.target.files?.[0] || null)}
            className="w-full text-sm text-gray-600"
            disabled={uploading}
          />
        </div>

        <div>
          <label htmlFor="gov-id-back" className="block text-sm font-medium text-gray-700 mb-1">
            {t('govIdBackLabel')}
          </label>
          <input
            id="gov-id-back"
            type="file"
            accept=".jpg,.jpeg,.png,.pdf"
            onChange={(e) => setBackFile(e.target.files?.[0] || null)}
            className="w-full text-sm text-gray-600"
            disabled={uploading}
          />
        </div>

        <p className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-lg p-3">
          {t('govIdPrivacyNotice')}
        </p>

        {error && (
          <div role="alert" className="p-3 text-sm text-red-700 bg-red-50 rounded-lg">
            {error}
          </div>
        )}

        <MobileButton type="submit" loading={uploading} disabled={!frontFile} variant="primary">
          {uploading ? t('govIdUploading') : t('govIdUploadButton')}
        </MobileButton>
      </form>
    </div>
  );
};
