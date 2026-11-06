# Architecture Overview

UniteCare is a social-impact platform designed to connect NGOs, volunteers, independent field reporters, and donors to coordinate community needs, resources, and assistance.

This document outlines the technical architecture, directory structure, and foundational design principles of the UniteCare platform.

## 1. Monorepo Structure

The project is organized as a unified monorepo managed with **pnpm workspaces** for TypeScript/JavaScript packages and **uv** for the Python backend:

```text
UniteCare/
├── apps/
│   ├── platform-admin/   # Next.js web portal for platform administrators
│   ├── ngo-portal/       # Next.js web portal for participating NGOs
│   └── android/          # Expo React Native Android app for volunteers and field reporters
├── backend/
│   ├── app/              # FastAPI application modules and domain logic
│   ├── migrations/       # Alembic database migration scripts
│   └── tests/            # pytest test suite
├── packages/
│   └── api-client/       # Shared TypeScript API client library
└── docs/
    ├── architecture/     # System architecture and technical overviews
    ├── api-contracts/    # OpenAPI specifications and endpoint contracts
    └── decisions/        # Architecture Decision Records (ADRs)
```

## 2. Modular Monolith Architecture

UniteCare is built as a **modular monolith** rather than a set of distributed microservices:

- **Single Deployable Backend**: A central backend service encapsulates all domain modules while preserving clean internal boundaries.
- **Simplicity and Reliability**: Eliminates distributed systems pitfalls (network partitions, distributed transactions, service discovery overhead) and avoids containerization/Docker overhead during development.
- **Shared Type Definitions**: Shared contracts and types ensure consistency across web, mobile, and backend codebases.
- **Developer Experience**: A unified repository enables atomic updates, streamlined dependency management, and easier onboarding for beginner developers.

## 3. Central FastAPI Backend

The backend is developed with **Python 3.14.10** and the **FastAPI** web framework:

- **FastAPI**: Provides fast, type-safe REST API endpoints with automatic OpenAPI documentation.
- **Uvicorn**: High-performance ASGI server hosting the FastAPI application.
- **Synchronous SQLAlchemy 2.x**: Robust ORM with synchronous database sessions for clear, predictable transactional workflows.
- **Psycopg 3**: Modern PostgreSQL database driver for Python.
- **Alembic**: Database migration tool for managing schema evolution.
- **Pydantic Settings**: Strongly typed, environment-based configuration management.
- **Quality Tooling**: **Ruff** for linting and code formatting; **pytest** and **httpx** for automated unit and integration testing.

## 4. PostgreSQL Database

Data persistence is managed by **PostgreSQL 18.6**:

- **Port**: Local database server runs on port `5433`.
- **Relational Integrity**: Strong transactional ACID guarantees for managing resource allocation, volunteer requests, and audit logs.
- **Controlled Migrations**: All schema modifications are tracked and applied sequentially via Alembic.

## 5. Web Applications (Next.js)

Two specialized web applications are located in `apps/`:

- **Platform Admin (`apps/platform-admin`)**:
  - Administrative console for platform operators.
  - Manages platform-wide settings, user verification, compliance, and reporting oversight.
  - Built with Next.js and TypeScript.
- **NGO Portal (`apps/ngo-portal`)**:
  - Dedicated portal for registered NGOs and community coordinators.
  - Enables publishing community needs, tracking volunteer fulfillment, managing supplies, and communicating with donors.
  - Built with Next.js and TypeScript.

Both applications leverage **pnpm workspaces** to share common tooling and libraries.

## 6. Mobile Application (Expo Android)

The mobile client is located in `apps/android`:

- **Expo React Native**: Cross-platform mobile framework using TypeScript.
- **Target Audience**: Field volunteers and independent reporters operating on the ground.
- **Capabilities**: Capturing on-site needs, submitting field reports with location data, and confirming assistance delivery.
- **Build System**: Expo Application Services (EAS) cloud builds with EAS CLI.

## 7. Shared API-Client Package

The shared library is located in `packages/api-client`:

- Implemented in TypeScript.
- Consumed by `apps/platform-admin`, `apps/ngo-portal`, and `apps/android`.
- Wraps backend REST endpoints in strongly typed client methods to ensure compile-time contract safety and eliminate duplicated request logic.

## 8. Client-Server Separation

A strict boundary is maintained between client applications and the backend:

- **Strict API Boundary**: All client applications (Next.js web apps and Expo mobile app) interact with the platform exclusively through RESTful HTTP/JSON APIs exposed by the central backend.
- **No Direct Database Access**: Database credentials and connection pools remain strictly isolated within the backend service.
- **Centralized Business Rules**: Authentication, authorization, input validation, and business logic are enforced centrally by the FastAPI service.
