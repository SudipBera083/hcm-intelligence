# Contributing to HCM Intelligence

Thank you for your interest in contributing to **HCM Intelligence**!

## Development Setup

1. Fork the repository and create a feature branch from `main`.
2. Copy `.env.example` to `.env` (never commit `.env` or real credentials).
3. Follow the backend and frontend setup instructions in [README.md](README.md).

## Code Standards

- **Backend (Python / Django)**:
  - Keep business logic modular in service modules (e.g., `apps/quality/services/`).
  - Enforce organization-level isolation on all tenant-scoped views and queries.
  - Never hardcode secrets, API keys, or Oracle credentials.
  - Add unit/API tests for every new endpoint or engine rule.
- **Frontend (React / TypeScript / Tailwind)**:
  - Maintain strict TypeScript typing (`tsc` must pass with zero errors).
  - Keep UI components reusable and consistent with the existing design system.
- **Data Privacy**:
  - Never commit real employee PII. Always use synthetic `@example.test` records.

## Verification Before Opening a Pull Request

Run both test suites and the frontend production build:

```powershell
# Backend
cd backend
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test

# Frontend
cd frontend
npm test -- --run
npm run build
```

## Pull Request Process

1. Ensure CI passes on your branch.
2. Update `README.md` or `docs/` if your change affects APIs, schemas, or configuration.
3. Provide a concise description of the problem, solution, and test coverage.
