"""Comprehensive security and path traversal tests for document storage adapters.

Tests LocalDiskFileStorage, S3CloudflareR2FileStorage, path traversal prevention
(both Unix and Windows-style), magic-byte validation, file size limits, and
cross-organization document isolation.
"""

from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from botocore.exceptions import ClientError

from app.core.config import Settings
from app.onboarding.enums import (
    DocumentScanStatus,
    DocumentType,
    DocumentVerificationStatus,
)
from app.onboarding.models import OrganizationApplication, OrganizationDocument
from app.onboarding.service import ApplicationAuthorizationError, NgoOnboardingService
from app.onboarding.storage import (
    MAX_FILE_SIZE_BYTES,
    LocalDiskFileStorage,
    S3CloudflareR2FileStorage,
    StorageValidationError,
)


@pytest.fixture
def temp_storage_dir(tmp_path: Path) -> Path:
    storage_dir = tmp_path / "documents"
    storage_dir.mkdir(parents=True, exist_ok=True)
    return storage_dir


@pytest.fixture
def local_storage(temp_storage_dir: Path) -> LocalDiskFileStorage:
    return LocalDiskFileStorage(base_directory=temp_storage_dir)


@pytest.fixture
def mock_s3_client():
    client = MagicMock()
    client.put_object.return_value = {"ETag": '"etag123"'}
    body_mock = MagicMock()
    body_mock.read.return_value = b"%PDF-1.4 test document content"
    client.get_object.return_value = {"Body": body_mock}
    client.delete_object.return_value = {"DeleteMarker": True}
    client.generate_presigned_url.return_value = (
        "https://r2.cloudflarestorage.com/signed-url"
    )
    return client


@pytest.fixture
def r2_storage(mock_s3_client) -> S3CloudflareR2FileStorage:
    settings = Settings(
        r2_account_id="test-account-id",
        r2_access_key_id="test-key-id",
        r2_secret_access_key="test-secret-key",
        r2_bucket_name="test-unitecare-bucket",
    )
    return S3CloudflareR2FileStorage(settings=settings, s3_client=mock_s3_client)


class TestLocalStoragePathSanitization:
    """Verifies that local filesystem storage rejects directory traversal attacks."""

    def test_unix_traversal_rejected(self, local_storage: LocalDiskFileStorage):
        with pytest.raises(StorageValidationError, match="Path traversal detected"):
            local_storage.read_file("../../../etc/passwd")

    def test_windows_traversal_rejected(self, local_storage: LocalDiskFileStorage):
        with pytest.raises(StorageValidationError, match="Path traversal detected"):
            local_storage.read_file("..\\..\\etc\\passwd")

    def test_embedded_windows_traversal_rejected(
        self, local_storage: LocalDiskFileStorage
    ):
        with pytest.raises(StorageValidationError, match="Path traversal detected"):
            local_storage.read_file("app-id\\..\\..\\secret.txt")

    def test_absolute_path_rejected(self, local_storage: LocalDiskFileStorage):
        with pytest.raises(
            StorageValidationError, match="Absolute paths not permitted"
        ):
            local_storage.read_file("/etc/shadow")

    def test_empty_or_whitespace_path_rejected(
        self, local_storage: LocalDiskFileStorage
    ):
        with pytest.raises(StorageValidationError, match="cannot be empty"):
            local_storage.read_file("   ")

    def test_delete_traversal_returns_false_cleanly(
        self, local_storage: LocalDiskFileStorage
    ):
        assert local_storage.delete_file("../../secret.txt") is False
        assert local_storage.delete_file("..\\..\\secret.txt") is False


class TestLocalStorageFileValidation:
    """Verifies content signatures, size limits, and MIME validation."""

    def test_valid_pdf_saved_and_read(self, local_storage: LocalDiskFileStorage):
        content = b"%PDF-1.4 sample pdf content for testing"
        app_id = uuid4()
        path, _checksum, size = local_storage.save_file(
            content, "certificate.pdf", app_id
        )

        assert path.startswith(f"{app_id}/")
        assert path.endswith(".pdf")
        assert size == len(content)

        read_back = local_storage.read_file(path)
        assert read_back == content

        deleted = local_storage.delete_file(path)
        assert deleted is True

    def test_invalid_pdf_rejected(self, local_storage: LocalDiskFileStorage):
        with pytest.raises(
            StorageValidationError, match="Invalid PDF document content"
        ):
            local_storage.save_file(b"This is not a PDF", "fake.pdf", uuid4())

    def test_valid_png_saved(self, local_storage: LocalDiskFileStorage):
        content = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
        app_id = uuid4()
        path, _checksum, _size = local_storage.save_file(content, "logo.png", app_id)
        assert local_storage.read_file(path) == content

    def test_invalid_png_rejected(self, local_storage: LocalDiskFileStorage):
        with pytest.raises(StorageValidationError, match="Invalid PNG image content"):
            local_storage.save_file(b"bad png content", "fake.png", uuid4())

    def test_valid_jpeg_saved(self, local_storage: LocalDiskFileStorage):
        content = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01"
        app_id = uuid4()
        path, _checksum, _size = local_storage.save_file(content, "photo.jpg", app_id)
        assert local_storage.read_file(path) == content

    def test_oversized_upload_rejected(self, local_storage: LocalDiskFileStorage):
        huge_content = b"%PDF-" + b"0" * (MAX_FILE_SIZE_BYTES + 10)
        with pytest.raises(
            StorageValidationError, match="exceeds maximum permitted limit"
        ):
            local_storage.save_file(huge_content, "huge.pdf", uuid4())

    def test_empty_content_rejected(self, local_storage: LocalDiskFileStorage):
        with pytest.raises(StorageValidationError, match="content cannot be empty"):
            local_storage.save_file(b"", "empty.pdf", uuid4())

    def test_unsupported_extension_rejected(self, local_storage: LocalDiskFileStorage):
        with pytest.raises(StorageValidationError, match="not permitted"):
            local_storage.save_file(b"echo 1", "script.sh", uuid4())


class TestCloudflareR2StorageSecurity:
    """Verifies Cloudflare R2 adapter key sanitization, PUT presigning, and error handling."""

    def test_r2_key_sanitization_traversal_rejected(
        self, r2_storage: S3CloudflareR2FileStorage
    ):
        with pytest.raises(StorageValidationError, match="Path traversal detected"):
            r2_storage.read_file("../../documents/secret.pdf")

        with pytest.raises(StorageValidationError, match="Path traversal detected"):
            r2_storage.read_file("..\\..\\documents\\secret.pdf")

    def test_r2_key_sanitization_absolute_rejected(
        self, r2_storage: S3CloudflareR2FileStorage
    ):
        with pytest.raises(
            StorageValidationError, match="Absolute paths not permitted"
        ):
            r2_storage.read_file("/var/secret.pdf")

    def test_r2_generate_presigned_upload_url_uses_put(
        self, r2_storage: S3CloudflareR2FileStorage, mock_s3_client
    ):
        res = r2_storage.generate_presigned_upload_url(
            "applications/app-1/doc.pdf",
            mime_type="application/pdf",
            expires_in=900,
        )
        assert res is not None
        assert res["method"] == "PUT"
        assert res["headers"] == {"Content-Type": "application/pdf"}
        assert "url" in res

        mock_s3_client.generate_presigned_url.assert_called_once_with(
            "put_object",
            Params={
                "Bucket": "test-unitecare-bucket",
                "Key": "applications/app-1/doc.pdf",
                "ContentType": "application/pdf",
            },
            ExpiresIn=900,
        )

    def test_r2_read_file_not_found_masks_credentials(
        self, r2_storage: S3CloudflareR2FileStorage, mock_s3_client
    ):
        mock_s3_client.get_object.side_effect = ClientError(
            {
                "Error": {
                    "Code": "NoSuchKey",
                    "Message": "The specified key does not exist.",
                }
            },
            "GetObject",
        )
        with pytest.raises(FileNotFoundError, match="not found in R2"):
            r2_storage.read_file("applications/app-1/missing.pdf")


class TestOnboardingCrossOrganizationIsolation:
    """Verifies that applicants cannot access, download, or delete documents belonging to other applicants."""

    def test_cross_tenant_document_download_blocked(
        self, local_storage: LocalDiskFileStorage
    ):
        mock_repo = MagicMock()
        owner_id = uuid4()
        attacker_id = uuid4()
        app_id = uuid4()
        doc_id = uuid4()

        app = OrganizationApplication(
            id=app_id,
            applicant_user_id=owner_id,
            status="draft",
        )
        doc = OrganizationDocument(
            id=doc_id,
            application_id=app_id,
            document_type=DocumentType.REGISTRATION_CERTIFICATE.value,
            file_name="cert.pdf",
            file_size_bytes=100,
            mime_type="application/pdf",
            storage_path=f"{app_id}/doc.pdf",
            checksum_sha256="abc",
            uploaded_by_user_id=owner_id,
            scan_status=DocumentScanStatus.CLEAN.value,
            verification_status=DocumentVerificationStatus.PENDING.value,
        )

        mock_repo.get_application_by_id.return_value = app
        mock_repo.get_document_by_id.return_value = doc

        service = NgoOnboardingService(
            repository=mock_repo,
            storage_service=local_storage,
            duplicate_engine=MagicMock(),
        )

        # Attacker tries to download owner's document
        with pytest.raises(ApplicationAuthorizationError, match="Unauthorized access"):
            service.download_document(
                application_id=app_id,
                document_id=doc_id,
                requesting_user_id=attacker_id,
                is_platform_admin=False,
            )

        # Platform admin CAN download owner's document for review
        local_storage.save_file(
            b"%PDF-1.4 owner certificate content", "cert.pdf", app_id
        )
        # Point doc.storage_path to the saved file
        doc.storage_path = (
            next(iter((local_storage.base_directory / str(app_id)).glob("*.pdf")))
            .relative_to(local_storage.base_directory)
            .as_posix()
        )

        content, filename, _mime = service.download_document(
            application_id=app_id,
            document_id=doc_id,
            requesting_user_id=attacker_id,
            is_platform_admin=True,
        )
        assert content.startswith(b"%PDF-1.4")
        assert filename == "cert.pdf"

    def test_cross_tenant_document_delete_blocked(
        self, local_storage: LocalDiskFileStorage
    ):
        mock_repo = MagicMock()
        owner_id = uuid4()
        attacker_id = uuid4()
        app_id = uuid4()
        doc_id = uuid4()

        app = OrganizationApplication(
            id=app_id,
            applicant_user_id=owner_id,
            status="draft",
        )
        doc = OrganizationDocument(
            id=doc_id,
            application_id=app_id,
            document_type=DocumentType.REGISTRATION_CERTIFICATE.value,
            file_name="cert.pdf",
            file_size_bytes=100,
            mime_type="application/pdf",
            storage_path=f"{app_id}/doc.pdf",
            checksum_sha256="abc",
            uploaded_by_user_id=owner_id,
            scan_status=DocumentScanStatus.CLEAN.value,
            verification_status=DocumentVerificationStatus.PENDING.value,
        )

        mock_repo.get_application_by_id.return_value = app
        mock_repo.get_document_by_id.return_value = doc

        service = NgoOnboardingService(
            repository=mock_repo,
            storage_service=local_storage,
            duplicate_engine=MagicMock(),
        )

        # Attacker tries to delete owner's document
        with pytest.raises(
            ApplicationAuthorizationError, match="permission to delete documents"
        ):
            service.delete_document(
                application_id=app_id,
                document_id=doc_id,
                applicant_user_id=attacker_id,
            )
