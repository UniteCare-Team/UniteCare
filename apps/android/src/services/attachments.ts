/**
 * Private Field Evidence Attachment Picker & Validator
 *
 * Security & privacy invariants:
 * - Attachments are strictly local until the user explicitly confirms report submission.
 * - Never triggers background uploads when picking a file/photo.
 * - Enforces MIME type allowlist and 10 MB size ceiling matching backend private storage rules.
 * - Does not collect continuous GPS coordinates or background location tracking.
 */

import type { AttachmentKind } from '@unitecare/api-client';

export const MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024; // 10 MB backend ceiling
export const ALLOWED_ATTACHMENT_MIME_TYPES = new Set<string>([
  'image/jpeg',
  'image/jpg',
  'image/png',
  'image/webp',
  'application/pdf',
]);

export interface PickedAttachmentFile {
  uri: string;
  fileName: string;
  mimeType: string;
  fileSizeBytes: number;
  attachmentKind: AttachmentKind;
}

export interface AttachmentFileReader {
  readBase64(uri: string): Promise<string>;
}

export function validateAttachmentCandidate(candidate: {
  fileName: string;
  mimeType: string;
  fileSizeBytes: number;
}): { valid: true } | { valid: false; reason: string } {
  const name = candidate.fileName.trim();
  if (!name) {
    return { valid: false, reason: 'Selected file must have a valid file name.' };
  }
  const mime = candidate.mimeType.trim().toLowerCase();
  if (!ALLOWED_ATTACHMENT_MIME_TYPES.has(mime)) {
    return {
      valid: false,
      reason: 'Only JPEG, PNG, WEBP images and PDF documents are permitted as private evidence.',
    };
  }
  if (candidate.fileSizeBytes <= 0) {
    return { valid: false, reason: 'Selected file appears to be empty.' };
  }
  if (candidate.fileSizeBytes > MAX_ATTACHMENT_BYTES) {
    return {
      valid: false,
      reason: 'File exceeds the 10 MB private storage limit. Please select a smaller file.',
    };
  }
  return { valid: true };
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export class ExpoAttachmentFileReader implements AttachmentFileReader {
  async readBase64(uri: string): Promise<string> {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const FileSystem = require('expo-file-system');
    return FileSystem.readAsStringAsync(uri, {
      encoding: FileSystem.EncodingType.Base64,
    });
  }
}

export async function pickPhotoFromCamera(): Promise<PickedAttachmentFile | null> {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const ImagePicker = require('expo-image-picker');
  const perm = await ImagePicker.requestCameraPermissionsAsync();
  if (!perm.granted) {
    throw new Error('Camera permission is required to capture field evidence photographs.');
  }

  const result = await ImagePicker.launchCameraAsync({
    mediaTypes: ['images'],
    quality: 0.8,
    exif: false,
  });

  if (result.canceled || !result.assets?.length) {
    return null;
  }

  const asset = result.assets[0];
  const fileName = asset.fileName || `field-photo-${Date.now()}.jpg`;
  const mimeType = asset.mimeType || 'image/jpeg';
  const fileSizeBytes = asset.fileSize ?? 1;

  const check = validateAttachmentCandidate({ fileName, mimeType, fileSizeBytes });
  if (!check.valid) {
    throw new Error(check.reason);
  }

  return {
    uri: asset.uri,
    fileName,
    mimeType,
    fileSizeBytes,
    attachmentKind: 'photograph',
  };
}

export async function pickPhotoFromLibrary(): Promise<PickedAttachmentFile | null> {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const ImagePicker = require('expo-image-picker');
  const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
  if (!perm.granted) {
    throw new Error('Photo library permission is required to attach field evidence photographs.');
  }

  const result = await ImagePicker.launchImageLibraryAsync({
    mediaTypes: ['images'],
    quality: 0.8,
    exif: false,
  });

  if (result.canceled || !result.assets?.length) {
    return null;
  }

  const asset = result.assets[0];
  const fileName = asset.fileName || `field-image-${Date.now()}.jpg`;
  const mimeType = asset.mimeType || 'image/jpeg';
  const fileSizeBytes = asset.fileSize ?? 1;

  const check = validateAttachmentCandidate({ fileName, mimeType, fileSizeBytes });
  if (!check.valid) {
    throw new Error(check.reason);
  }

  return {
    uri: asset.uri,
    fileName,
    mimeType,
    fileSizeBytes,
    attachmentKind: 'photograph',
  };
}

export async function pickSupportingDocument(): Promise<PickedAttachmentFile | null> {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const DocumentPicker = require('expo-document-picker');
  const result = await DocumentPicker.getDocumentAsync({
    type: ['application/pdf', 'image/jpeg', 'image/png', 'image/webp'],
    copyToCacheDirectory: true,
    multiple: false,
  });

  if (result.canceled || !result.assets?.length) {
    return null;
  }

  const asset = result.assets[0];
  const fileName = asset.name || `supporting-doc-${Date.now()}.pdf`;
  const mimeType = asset.mimeType || 'application/pdf';
  const fileSizeBytes = asset.size ?? 1;

  const check = validateAttachmentCandidate({ fileName, mimeType, fileSizeBytes });
  if (!check.valid) {
    throw new Error(check.reason);
  }

  return {
    uri: asset.uri,
    fileName,
    mimeType,
    fileSizeBytes,
    attachmentKind: mimeType === 'application/pdf' ? 'form_document' : 'supporting_document',
  };
}
