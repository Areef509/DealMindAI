
<div align="center">

# 🧠 DealMind AI

### An AI-Powered Revenue Intelligence & Persistent Deal Memory Platform

Transform customer conversations into structured evidence, persistent business memory, and actionable deal intelligence.

**Powered by FastAPI · React · PostgreSQL · Hindsight · Groq**

</div>

---

## 🚀 What is DealMind AI?

DealMind AI is an intelligent revenue operations platform that connects customer interactions, CRM data, evidence extraction, and persistent AI memory.

It helps revenue teams retain customer context, understand deal progress, retrieve historical knowledge, and make evidence-backed decisions.

**Core capabilities:** Interaction Intelligence · Evidence Extraction · Persistent Memory · Deal Intelligence · Outcome Learning

---

## ⚡ Quick Start

### Clone the repository

```bash
git clone https://github.com/Areef509/DealMindAI.git
cd DealMindAI
```

### Configure environment

```bash
cp .env.example .env
```

Configure your database, JWT, Groq, and Hindsight credentials in `.env`.

### Start PostgreSQL

```bash
docker compose up -d postgres
```

### Install backend dependencies

```bash
python -m venv .venv
pip install -r backend/requirements.txt
```

### Run the backend

```bash
uvicorn backend.app.main:app --reload
```

### Run the frontend

```bash
cd frontend
npm install
npm run dev
```

API documentation: `http://127.0.0.1:8000/docs`

---

# 🏢 Platform Roster

## 🧠 Intelligence

### `backend/app/services/` — AI intelligence and memory services

| Module | Responsibility |
|---|---|
| 🧠 Hindsight Memory | Persistent memory integration |
| 🔍 Evidence Extractor | Extracts structured evidence from interaction content |
| 🔗 Cross-Deal Learning | Learning workflows across deal records |

## 💬 Interaction Management

### `backend/app/api/` — Customer interactions and CRM endpoints

| Module | Responsibility |
|---|---|
| 💬 Interactions | Capture and manage sales interactions |
| 🏢 Accounts | Account management |
| 👤 Contacts | Contact management |
| 🎯 Opportunities | Opportunity management |
| 📄 Evidence | Evidence submission and retrieval |

## 🔎 Evidence Intelligence

### `backend/app/schemas/` — Structured data and validation

| Module | Responsibility |
|---|---|
| 📝 Evidence Schemas | Structured evidence validation |
| 🔗 Interaction Schemas | Interaction request and response models |
| 🎯 Opportunity Schemas | Opportunity data contracts |
| 📊 Outcome Schemas | Deal outcome data contracts |

## 🧠 Persistent Memory

### `backend/app/api/` — Memory operations

| Module | Responsibility |
|---|---|
| 🔍 Memory Recall | Retrieve relevant stored context |
| 🪞 Memory Reflection | Memory reflection workflows |
| 🔄 Memory Synchronisation | Synchronise application data with memory |
| 📚 Outcome Memory Sync | Synchronise outcome-related memory |

## 📈 Revenue Intelligence

### `backend/app/api/` — Deal intelligence and learning

| Module | Responsibility |
|---|---|
| 🎯 Deal Outcomes | Record deal outcomes |
| 📊 Cross-Deal Learning | Cross-deal intelligence endpoints |
| 📥 Historical Import | Import historical outcome records |
| 🔗 Outcome Synchronisation | Maintain outcome memory sync workflows |

## 🔐 Security & Infrastructure

### `backend/app/core/` — Application foundations

| Module | Responsibility |
|---|---|
| 🔑 Authentication | JWT authentication and security |
| 🏢 Tenant Isolation | Tenant-aware data access |
| 🗄️ Database | SQLAlchemy database integration |
| ⚙️ Configuration | Environment-based settings |
| 📋 Logging | Structured application logging |
| 🩺 Health | Application health endpoint |

## 🖥️ Frontend Experience

### `frontend/src/` — Revenue intelligence interface

| Feature | Responsibility |
|---|---|
| 📊 Overview | Revenue intelligence dashboard |
| 🎯 Pipeline | Opportunity pipeline interface |
| 🏢 Accounts | Account management interface |
| 🧠 Intelligence | Deal intelligence interface |
| 💬 Conversations | Customer conversation interface |
| 🔍 Memory | Persistent memory interface |
| 📈 Analytics | Revenue analytics interface |
| 🏆 Outcomes | Deal outcome interface |

## 🧪 Testing & Quality

### `backend/tests/` — Backend validation

| Test Area | Responsibility |
|---|---|
| 🔍 Evidence API | Evidence workflow tests |
| ⚡ Concurrency | Evidence concurrency validation |
| 📥 Historical Import | Historical outcome import tests |

## 🛠️ Developer Utilities

### `scripts/` — Development and data utilities

| Script | Responsibility |
|---|---|
| 📥 Historical Preparation | Prepare CRM historical import data |
| 👤 User Provisioning | Provision development users |
| 🔑 Password Reset | Reset development user passwords |

---

# 🔄 How DealMind AI Works

```mermaid
flowchart TD
    A[Customer Conversations] --> B[Interaction Capture]
    B --> C[AI Evidence Extraction]
    C --> D[Structured Deal Evidence]
    D --> E[Persistent Memory Sync]
    E --> F[Hindsight Memory]
    F --> G[Memory Recall]
    G --> H[Deal Intelligence]
    H --> I[Human Review]
    I --> J[Deal Outcomes]
    J --> K[Cross-Deal Learning]
```

| Stage | Description |
|---|---|
| 01 · Capture | Collect customer interaction information |
| 02 · Extract | Identify structured deal evidence |
| 03 · Store | Persist evidence and deal context |
| 04 · Remember | Synchronise relevant knowledge with Hindsight |
| 05 · Recall | Retrieve historical customer and deal context |
| 06 · Understand | Support evidence-backed deal intelligence |
| 07 · Learn | Build toward outcome-driven cross-deal learning |

---

# ⚙️ Technology Stack

| Layer | Technologies |
|---|---|
| 🖥️ Frontend | React 19, TypeScript, Vite |
| 🎨 UI | Framer Motion, Lucide React, Recharts |
| ⚡ Backend | Python, FastAPI, Uvicorn |
| 🗄️ Database | PostgreSQL, SQLAlchemy |
| 🔄 Migrations | Alembic |
| 🔐 Authentication | JWT, Argon2 |
| 🧠 Memory | Hindsight |
| 🤖 AI Provider | Groq |
| 🐳 Infrastructure | Docker Compose |
| 🧪 Testing | Pytest, pytest-asyncio |
| 📦 HTTP | HTTPX |

---

# 📁 Repository Structure

```text
DealMindAI/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── repositories/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── workers/
│   │
│   ├── migrations/
│   ├── tests/
│   └── requirements.txt
│
├── frontend/
│   ├── public/
│   └── src/
│
├── scripts/
│
├── .env.example
├── .gitignore
├── alembic.ini
├── docker-compose.yml
└── README.md
```

---

# 🔒 Engineering Principles

| Principle | Description |
|---|---|
| 🛡️ Security First | Protect credentials and tenant data |
| 🔎 Evidence First | Ground intelligence in traceable information |
| 🧠 Persistent Context | Preserve relevant customer knowledge |
| 👥 Human Oversight | Keep consequential decisions reviewable |
| ⚙️ Reliability | Design repeatable and recoverable workflows |
| 📊 Continuous Learning | Build intelligence from recorded outcomes |

---

# 🗺️ Roadmap

- [ ] Complete end-to-end deal intelligence workflows.
- [ ] Validate live Hindsight memory integration.
- [ ] Improve evidence-grounded sales briefings.
- [ ] Expand tenant-isolation and integration testing.
- [ ] Mature outcome-driven cross-deal learning.
- [ ] Add deployment and operational documentation.
- [ ] Add application screenshots and demonstrations.

---

# 🚧 Development Status

DealMind AI is actively under development.

The repository currently includes backend API foundations, CRM and evidence workflows, persistent memory integration surfaces, database migrations, frontend foundations, and supporting tests.

Full production readiness and end-to-end validation of all workflows remain ongoing.

---

# 🤝 Contributing

Contributions, suggestions, and improvements are welcome.

1. Fork the repository.
2. Create a feature branch.
3. Implement and test your changes.
4. Submit a pull request.

---

<div align="center">

### 🧠 DealMind AI

**Remember Every Interaction. Understand Every Deal.**

Built for evidence-backed revenue intelligence.

</div>
