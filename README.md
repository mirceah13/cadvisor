# CADVisor

**Production-Ready MVP** - SaaS platform for validating building submission packages against standards and regulations.

⚠️ **IMPORTANT DISCLAIMER**: CADVisor provides decision-support suggestions and does not replace certified engineering or legal review. This system is not a legal authority or certified compliance body.

## Features

- 🏗️ **Multi-tenant SaaS** - Organizations, Projects, and Submissions
- 📁 **CAD & Document Analysis** - IFC, DXF, PDF, DOCX support
- 🤖 **AI-Powered Validation** - a versioned rule library plus a hosted model, grounded in the regulations you upload
- 👥 **Human-in-the-Loop** - Review workflow with feedback learning
- 📊 **Compliance Reports** - PDF reports with citations and evidence
- 🔐 **Enterprise Security** - RBAC, audit logs, secure file handling
- 💰 **Subscription Management** - Trial and paid plans with usage limits
- 🌙 **Modern UI** - Dark mode, responsive design, accessibility

## Tech Stack

- **Frontend**: Next.js 16 (App Router), React 19, TypeScript, TailwindCSS, shadcn/ui
- **API**: Python FastAPI
- **Drawing readers**: IfcOpenShell, ezdxf, PyMuPDF (DWG through Autodesk APS or a bundled converter)
- **Database**: PostgreSQL + pgvector
- **Queue**: Celery + Redis
- **Storage**: MinIO (S3-compatible)
- **Model**: OpenAI by default (checks and embeddings); Anthropic or a local Ollama you run yourself are options

## Prerequisites

- Docker Desktop with Docker Compose
- 8GB+ RAM
- 10GB+ free disk space
- An OpenAI API key in `.env` (`OPENAI_API_KEY`). Without one, analyses run on the rule library only.

## Quick Start

### 1. Clone and Setup

```bash
git clone <repo-url>
cd CADVisor
cp .env.example .env
```

### 2. Start All Services

```bash
# Using Docker Compose (recommended)
docker compose up -d

# Or using Make (requires Make for Windows)
make dev
```

This will start:
- **Web UI**: http://localhost:3000
- **API**: http://localhost:8000
- **AI Service**: http://localhost:8001
- **MinIO Console**: http://localhost:9001
- **PostgreSQL**: localhost:5432
- **Redis**: localhost:6379

### 3. Initialize Database

```bash
# Run migrations
docker compose exec api alembic upgrade head

# Seed initial data (demo org + user)
docker compose exec api python scripts/seed.py
```

**Demo Credentials**:
- Email: `admin@cadvisor.local`
- Password: `CADVisor2025!`

### Verify the stack

```bash
make smoke   # end-to-end API + tenant-isolation checks against the running stack
```

Other local URLs: MinIO S3 API on http://localhost:9002, Mailpit (catches all outgoing email,
including verification and password-reset links) on http://localhost:8025.

## Usage Workflow

### Step 1: Create Organization & Project

1. Log in at http://localhost:3000
2. Create or select your Organization
3. Create a new Project (specify building type and jurisdiction)

### Step 2: Upload Knowledge Base (Admin)

1. Navigate to **Knowledge Base** (admin only)
2. Upload building codes, standards, regulations (PDF/DOCX)
3. Tag with jurisdiction, standard code, edition date
4. Trigger ingestion (vectorization happens in background)

### Step 3: Create Submission

1. Open your Project
2. Create new Submission
3. Upload files:
   - **CAD files**: IFC (preferred), DXF
   - **Documents**: PDF, DOCX, TXT
   - **Images**: PNG, JPG (OCR support)

### Step 4: Run Analysis

1. Click **Analyze Submission**
2. System will:
   - Extract CAD structure (floors, spaces, exits, etc.)
   - Parse documents
   - Run compliance checks against KB
   - Generate findings with confidence scores

### Step 5: Human Review

1. Open the analysis run. A reviewer can be assigned there; they are told by email.
2. On each finding: accept, reject or ask for information, with a note.
   Contributors can answer with a comment, which does not change the status.
3. The bar at the top shows how many findings have a decision.

Whoever started an analysis, and the assigned reviewer, get an email when it
finishes. See [docs/review-workflow.md](docs/review-workflow.md).

### Step 6: Generate Report

1. From Analysis Run page, click **Generate Report**
2. Download PDF with:
   - Executive summary
   - Findings table
   - Detailed evidence
   - Disclaimer section

## CAD File Support

### IFC Files (Recommended)

**Best practice**: Export IFC4 or IFC2x3 from your BIM tool.

**Supported tools**:
- Revit: File → Export → IFC
- ArchiCAD: File → Save As → IFC
- Vectorworks: File → Export → IFC

**What we extract**:
- Building storeys, spaces, zones
- Doors, windows, stairs, ramps
- Fire compartments (IfcZone)
- Property sets (Pset_*)
- Quantities takeoff

### DXF Files

**Best practice**: Export all layers with annotations.

**What we extract**:
- Layers structure
- Dimensions and measurements
- Text annotations (for compliance notes)
- Blocks and symbols
- Basic geometry analysis

### Unsupported Formats

- **ArchiCAD proprietary**: Export to IFC
- **Revit RVT**: Export to IFC

## Architecture

```
┌─────────────┐      ┌─────────────┐      ┌─────────────┐
│   Next.js   │─────▶│   FastAPI   │─────▶│ Hosted model│
│     Web     │      │     API     │      │  (OpenAI)   │
└─────────────┘      └─────────────┘      └─────────────┘
                            │                      │
                            ▼                      ▼
                     ┌─────────────┐      ┌─────────────┐
                     │  PostgreSQL │      │   Celery    │
                     │  + pgvector │      │   Workers   │
                     └─────────────┘      └─────────────┘
                            │
                            ▼
                     ┌─────────────┐
                     │    MinIO    │
                     │  (Storage)  │
                     └─────────────┘
```

## Development

### Project Structure

```
CADVISOR/
├── apps/
│   └── web/                 # Next.js frontend
├── services/
│   └── api/                 # FastAPI API, Celery worker, rule library, evals
├── docs/                    # One page per area, guides, regulations
├── infra/
│   ├── docker/              # Dockerfiles
│   └── deploy/              # Host service definitions
├── scripts/                 # Utility scripts
├── docker-compose.yml       # Local development stack
└── docker-compose.prod.yml  # The production images as one stack
```

### Running Services Individually

```bash
# Frontend (development mode)
cd apps/web
npm install
npm run dev

# API
cd services/api
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# AI Service
cd services/ai
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8001

# Celery Worker
cd services/api
celery -A app.worker worker --loglevel=info
```

### Database Migrations

```bash
# Create new migration
docker compose exec api alembic revision --autogenerate -m "description"

# Apply migrations
docker compose exec api alembic upgrade head

# Rollback
docker compose exec api alembic downgrade -1
```

### Running Tests

```bash
# API tests: on a database of their own (cadvisor_test), never your data; no model is called
docker compose exec -w /app api python -m pytest -q

# Web tests
docker compose exec web npx jest
```

What they cover, how they stay away from real data and what to do when adding an endpoint: [docs/testing.md](docs/testing.md).

### Languages

The app works in English and Romanian: each person picks the language of the screens, and each organization picks the language its findings and reports are written in. See [docs/languages.md](docs/languages.md).

### Audit trail

Every change is recorded with who made it, each analysis keeps what it was given (drawings by hash, building details, rule book versions, regulations), and deleted submissions are kept. What is recorded, who can read it and how to deploy it: [docs/audit-trail.md](docs/audit-trail.md).

## Configuration

### Environment Variables

Key variables in `.env`:

```env
# Database
DATABASE_URL=postgresql://buildguard:password@postgres:5432/buildguard

# Storage
MINIO_ENDPOINT=minio:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin

# Model
LLM_PROVIDER=openai
OPENAI_API_KEY=
EMBEDDING_PROVIDER=openai

# Auth
JWT_SECRET=<generate-strong-secret>
SESSION_SECRET=<generate-strong-secret>

# Feature Flags
ENABLE_EMAIL_VERIFICATION=false
ENABLE_FILE_SCANNING=false  # ClamAV integration
```

### Customization

- **LLM Model**: Change `DEFAULT_LLM_MODEL` in `.env`
- **Chunking Strategy**: Edit `services/ai/app/config.py`
- **Rules Engine**: Admin UI → Rules → Edit JSON
- **Jurisdiction Profiles**: Database seeding script

## Security

### Authentication
- Argon2 password hashing
- JWT tokens with refresh rotation
- CSRF protection
- Rate limiting on auth endpoints

### File Security
- Pre-signed URLs with short TTL (15 minutes)
- SHA-256 checksum verification
- MIME type validation
- Size limits per plan tier
- Optional virus scanning (ClamAV hook)

### Multi-Tenancy
- Organization-level data isolation
- Row-level security checks in queries
- RBAC enforcement at API layer

### Audit Logging
All sensitive actions logged:
- Authentication events
- File uploads/downloads
- Analysis runs
- Reviewer actions
- Admin rule changes

## Billing & Subscriptions

### Plans

- **Trial**: 14 days, 3 projects, 10 submissions
- **Pro**: $99/month, 20 projects, 100 submissions
- **Team**: $299/month, unlimited projects, 500 submissions
- **Enterprise**: Custom pricing

### Usage Limits

Enforced per plan:
- Max projects per org
- Max submissions per month
- Max file size (50MB → 2GB)
- Max analysis runs per day

### Mock Billing (Local Dev)

For development, a `MockBillingProvider` is used. To simulate upgrades:

```bash
# Upgrade org to Pro plan
curl -X POST http://localhost:8000/api/billing/mock/upgrade-plan \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"plan": "pro"}'
```

## Production

Nothing is deployed yet, but a release can be rehearsed on your machine:

```bash
scripts/prod_check.sh
```

It builds the production images, starts them as their own stack with throwaway
secrets and empty data, checks the product end to end and removes the stack
again. CI runs it on every pull request.

```bash
scripts/backup.sh                         # database + stored files, into backups/
scripts/verify_backup.sh backups/<time>   # proves the backup restores
```

Settings, health checks, backups, deleted-data retention and what is still to
decide before a first deployment: [docs/PRODUCTION.md](docs/PRODUCTION.md).

## Troubleshooting

### Slow Analysis

- Check Celery worker logs: `docker compose logs -f celery-worker`
- Increase worker concurrency: `CELERY_WORKERS=4` in `.env`

### Upload Fails

- Check MinIO is running: `docker compose ps minio`
- Verify bucket exists: MinIO console at http://localhost:9001
- Check file size limits in `.env`

### Database Connection Issues

```bash
# Check PostgreSQL logs
docker compose logs postgres

# Recreate database
docker compose down -v
docker compose up -d postgres
docker compose exec api alembic upgrade head
```

## Roadmap

- [ ] ArchiCAD IFC auto-export integration
- [ ] Real-time collaboration (WebSocket)
- [ ] LoRA fine-tuning from feedback dataset
- [ ] Mobile app (React Native)
- [ ] Advanced BIM clash detection
- [ ] 3D visualization of findings
- [ ] Stripe billing integration
- [ ] Email notifications
- [ ] Webhooks API
- [ ] Multi-language support

## Contributing

1. Fork the repository
2. Create feature branch: `git checkout -b feature/amazing-feature`
3. Commit changes: `git commit -m 'Add amazing feature'`
4. Push to branch: `git push origin feature/amazing-feature`
5. Open Pull Request

### Code Standards

- **Python**: Black formatter, isort, flake8, mypy
- **TypeScript**: ESLint, Prettier
- **Commits**: Conventional Commits format

## License

Proprietary - All rights reserved

## Support

- Documentation: [docs/](docs/)
- Issues: GitHub Issues
- Email: support@buildguard.example

---

Built with ❤️ for the construction industry by CADVisor
