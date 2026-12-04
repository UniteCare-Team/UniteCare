import type { DocumentResponse } from "@unitecare/api-client";

export type PreviewKind = "pdf" | "image" | "unsupported";

const PREVIEWABLE_IMAGE_MIMES = new Set([
  "image/png",
  "image/jpeg",
  "image/jpg",
  "image/webp",
  "image/gif",
]);

const PREVIEWABLE_IMAGE_EXTS = new Set([".png", ".jpg", ".jpeg", ".webp", ".gif"]);

function getFileExtension(fileName: string): string {
  const idx = fileName.lastIndexOf(".");
  return idx >= 0 ? fileName.slice(idx).toLowerCase() : "";
}

/**
 * Determines whether an uploaded compliance document can be safely previewed
 * inline in the browser without risking script execution (e.g. SVG/HTML) or
 * triggering an accidental download.
 */
export function getDocumentPreviewKind(
  doc: Pick<DocumentResponse, "mime_type" | "file_name">
): PreviewKind {
  const mime = (doc.mime_type || "").split(";")[0].trim().toLowerCase();
  const ext = getFileExtension(doc.file_name || "");

  if (
    mime === "image/svg+xml" ||
    mime === "text/html" ||
    ext === ".svg" ||
    ext === ".html" ||
    ext === ".htm"
  ) {
    return "unsupported";
  }
  if (
    mime === "application/pdf" ||
    ((!mime || mime === "application/octet-stream") && ext === ".pdf")
  ) {
    return "pdf";
  }
  if (
    PREVIEWABLE_IMAGE_MIMES.has(mime) ||
    ((!mime || mime === "application/octet-stream") && PREVIEWABLE_IMAGE_EXTS.has(ext))
  ) {
    return "image";
  }
  return "unsupported";
}

export function extractFilenameFromDisposition(
  disposition: string | null,
  fallback: string
): string {
  if (!disposition) return fallback;
  const utf8Match = disposition.match(/filename\*\s*=\s*UTF-8''([^;\r\n]+)/i);
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1].trim());
    } catch {
      // Fall through to quoted match
    }
  }
  const quotedMatch = disposition.match(/filename\s*=\s*"([^"]+)"/i);
  if (quotedMatch?.[1]) {
    return quotedMatch[1].trim();
  }
  const bareMatch = disposition.match(/filename\s*=\s*([^;\r\n]+)/i);
  if (bareMatch?.[1]) {
    return bareMatch[1].trim();
  }
  return fallback;
}
