# Architecture Decision Records (ADRs)

This document records the foundational technical and architectural decisions approved for the UniteCare platform.

---

### ADR 001: Monorepo Architecture with Modular Monolith Backend

- **Status**: Approved
- **Context**: The project coordinates multiple web interfaces, a mobile client, shared libraries, and a backend service developed by a team of beginner developers.
- **Decision**: Adopt a single monorepo structured as a modular monolith.
  - No microservices: Avoid distributed tracing, network partitioning, and multi-service deployment complexity.
  - No Docker: Avoid virtualization/container overhead and complex local networking during development.
  - All applications (`apps/`), shared packages (`packages/`), backend services (`backend/`), and documentation (`docs/`) reside in one repository.
- **Consequences**: Simplified onboarding, unified version control, atomic cross-package changes, and straightforward continuous integration.

---

### ADR 002: Backend Technology Stack

- **Status**: Approved
- **Decision**:
  - **Language**: Python 3.14.10 managed via `uv`.
  - **API Framework**: FastAPI for RESTful APIs and automatic OpenAPI documentation.
  - **Server**: Uvicorn as the ASGI application server.
  - **ORM**: Synchronous SQLAlchemy 2.x with explicit session management for predictable transactional control.
  - **Database Driver**: Psycopg 3 (modern PostgreSQL adapter for Python).
  - **Database Migrations**: Alembic for declarative, version-controlled schema migrations.
  - **Configuration**: Pydantic Settings for type-safe environment variable management.
  - **Code Quality & Testing**: Ruff for fast linting/formatting; pytest and HTTPX for test suites.
- **Consequences**: Standardized, modern Python ecosystem with strong type hinting and robust database tooling.

---

### ADR 003: Database Engine and Configuration

- **Status**: Approved
- **Decision**:
  - **Database Engine**: PostgreSQL 18.6.
  - **Port**: Local server configured on port `5433`.
  - **Access Model**: The database is accessible exclusively to the backend service. Client applications must not connect directly.
- **Consequences**: High performance, transactional integrity, and strong relational data modeling suited for resource allocation and audit tracking.

---

### ADR 004: Frontend Web Architecture

- **Status**: Approved
- **Decision**:
  - **Framework**: Next.js with TypeScript.
  - **Applications**:
    - `apps/platform-admin`: Admin portal for platform management and verification.
    - `apps/ngo-portal`: Portal for NGOs to manage needs, resources, and field coordination.
  - **Workspace Manager**: pnpm workspaces (`pnpm@12.16.1`) for efficient dependency deduplication and package management.
- **Consequences**: Type safety across web applications, fast server-side and client-side rendering capabilities, and clean workspace orchestration.

---

### ADR 005: Mobile Client Architecture

- **Status**: Approved
- **Decision**:
  - **Framework**: Expo React Native with TypeScript.
  - **Application**: `apps/android` for field volunteers and independent reporters.
  - **Build Pipeline**: Expo Application Services (EAS) cloud builds via `eas-cli` (v27.4.1).
- **Consequences**: Rapid cross-platform mobile development without native Android SDK toolchain installation requirements on the shared development server.

---

### ADR 006: Shared TypeScript API Client

- **Status**: Approved
- **Decision**:
  - Maintain a shared package at `packages/api-client`.
  - Encapsulates backend API requests, endpoints, and data interfaces.
  - Consumed directly by `apps/platform-admin`, `apps/ngo-portal`, and `apps/android`.
- **Consequences**: Eliminates code duplication across client applications and guarantees consistent contract types with the FastAPI backend.

---

### ADR 007: Development Environment and Python Isolation

- **Status**: Approved
- **Decision**:
  - All four developers share a single remote Git working tree on Ubuntu 24.04.5 LTS.
  - Shared Python 3.14.10 installation located at `/opt/unitecare/uv/python`.
  - Per-developer virtual environments configured via `/etc/profile.d/unitecare-uv.sh`:
    - `UV_PYTHON_INSTALL_DIR="/opt/unitecare/uv/python"`
    - `UV_PROJECT_ENVIRONMENT="${HOME}/.cache/unitecare/venvs/backend"`
  - Never create a shared `.venv` inside the repository or install packages into the system Python interpreter.
- **Consequences**: Developers share the codebase without stepping on each other's virtual environment state or corrupting system-level packages.
