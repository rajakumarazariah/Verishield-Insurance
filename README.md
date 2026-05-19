# VeriShield Insurance (MRN Insurance)

A full-stack insurance portal for **VeriShield Insurance Group**: public marketing site, AI policy assistant, password-protected customer portal, admin review console, document validation, and transactional email notifications.

---

## What this project does

| Area | Description |
|------|-------------|
| **Public website** | Home, policy PDF downloads, and a Gemini-powered chatbot trained on policy text files in `CB_Txt/`. |
| **Customer portal** | Register/login, apply for insurance (with family-member details on family plans), submit claims with uploads, view history. |
| **AI document check** | On application submit, Gemini reviews uploads and stores **ok / not_ok** for admins only; customers see a simple “pending review” message. |
| **Admin console** | Separate `admin.html` (not linked on the public site). Password-protected review of applications and claims; manual approve / reject / need info. |
| **Email** | SMTP notifications on registration, application submit, claim submit, and when an application or claim is **approved**. |

---

## Project structure

```
MRN insurance/
├── backend/
│   ├── main.py              # FastAPI app, DB, auth, APIs, Gemini
│   ├── email_service.py     # smtplib transactional email
│   └── requirements.txt
├── frontend/
│   ├── index.html           # Public React app
│   ├── admin.html           # Admin React app (separate entry)
│   ├── src/
│   │   ├── App.jsx          # Customer-facing UI
│   │   ├── admin.jsx        # Admin review UI
│   │   ├── api.js           # fetch helpers + auth headers
│   │   └── styles.css
│   └── vite.config.js       # Multi-page build (index + admin)
├── CB_Txt/                  # Policy/KYC text for chat + validation
├── PDF/                     # Downloadable policy PDFs
├── company_overview.txt
├── .env                     # Secrets (create from .env.example)
└── .env.example
```

---

## Prerequisites

- **Python 3.10+**
- **Node.js 18+** (for the React frontend)
- **PostgreSQL** (e.g. [Neon](https://neon.tech) — connection string in `.env`)
- **Google Gemini API key** (chat + document validation)
- **SMTP account** (Gmail App Password, SendGrid SMTP, etc.) for email

---

## Configuration

Copy the example env file and edit values:

```powershell
copy .env.example .env
```

### Required variables

| Variable | Purpose |
|----------|---------|
| `GEMINI_API_KEY` | Google AI API key for chat and validation |
| `NEON_DATABASE_URL` or `DATABASE_URL` | PostgreSQL connection string |
| `SESSION_SECRET` | Long random string (session hardening) |
| `ADMIN_PASSWORD` | Password for `admin.html` login |
| `CB_TXT_FOLDER` | Absolute path to the `CB_Txt` directory |

### Email (SMTP)

| Variable | Purpose | Example |
|----------|---------|---------|
| `EMAIL_ENABLED` | Turn email on/off | `true` |
| `SMTP_HOST` | Mail server hostname | `smtp.gmail.com` |
| `SMTP_PORT` | Usually `587` (TLS) | `587` |
| `SMTP_USER` | SMTP login username | `you@gmail.com` |
| `SMTP_PASSWORD` | SMTP password or app password | *(see provider docs)* |
| `SMTP_FROM_EMAIL` | “From” address | `you@gmail.com` |
| `SMTP_FROM_NAME` | Display name | `VeriShield Insurance` |
| `SMTP_USE_TLS` | Use STARTTLS | `true` |

**Gmail:** enable 2FA, then create an [App Password](https://myaccount.google.com/apppasswords) and use it as `SMTP_PASSWORD`.

If SMTP is missing or `EMAIL_ENABLED=false`, the API still works; emails are skipped and a warning is logged.

### Optional

| Variable | Default |
|----------|---------|
| `GEMINI_MODEL` | `gemini-1.5-flash` |
| `GEMINI_VALIDATION_MODEL` | `gemini-2.5-flash` |
| `VITE_API_BASE_URL` | `http://127.0.0.1:8001` |

---

## Run locally

### 1. Backend

```powershell
cd backend
pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8001 --reload
```

On startup the app creates tables and runs column migrations automatically.

### 2. Frontend (development)

```powershell
cd frontend
npm install
npm run dev
```

| URL | Page |
|-----|------|
| http://127.0.0.1:5174 | Public site |
| http://127.0.0.1:5174/#portal | Customer portal |
| http://127.0.0.1:5174/admin.html | Admin review |

### 3. Production-style (single server)

```powershell
cd frontend
npm run build
cd ..\backend
python -m uvicorn main:app --host 127.0.0.1 --port 8001
```

Open http://127.0.0.1:8001/ and http://127.0.0.1:8001/admin.html (serves `frontend/dist`).

---

## User flows

### Customer

1. **Register** — name, email, phone, address, password → welcome email.
2. **Login** — email + password → Bearer token stored in browser (`mrnSessionToken`).
3. **Apply** — product, details, KYC uploads → confirmation email; status `pending_admin_review`.
4. **Submit claim** — type, date, description, documents → confirmation email.
5. **History** — applications and claims show admin status (not raw AI validation).

### Admin

1. Open **admin.html** (bookmark only; no public nav link).
2. Sign in with `ADMIN_PASSWORD`.
3. **Applications** — see AI document check (ok / not ok + summary), applicant JSON, approve / reject / need info.
4. **Claims** — review submissions, set status; **approved** sends an approval email to the customer.

---

## Email notifications

Implemented in [`backend/email_service.py`](backend/email_service.py) using Python’s **`smtplib`** (no extra packages).

| Event | Trigger | Email subject (example) |
|-------|---------|---------------------------|
| Registration | `POST /api/customer/register` | Welcome to VeriShield Insurance |
| Application submitted | `POST /api/applications` | Application #123 received — Health Insurance |
| Claim submitted | `POST /api/claims` | Claim #45 submitted — Health |
| Application approved | Admin sets status to `approved` | Application #123 approved — … |
| Claim approved | Admin sets status to `approved` | Claim #45 approved — … |

Emails are sent **after** the database action succeeds. Failures are logged but do not block the HTTP response.

---

## Database

PostgreSQL tables (created on startup):

- `customers`, `customer_sessions` — accounts and login tokens  
- `applications`, `application_documents` — insurance applications  
- `claims`, `claim_documents` — claims (linked via `customer_id` and/or `application_id`)  
- `admin_sessions` — admin tokens  
- `chat_messages` — optional customer chat history  

**Claims migrations:** older databases may lack `customer_id` / `application_id` on `claims`. Restart the backend once to apply `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`. If problems persist:

```sql
DROP TABLE IF EXISTS claim_documents;
DROP TABLE IF EXISTS claims;
```

Then restart uvicorn.

---

## API reference

### Public

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/health` | Health check |
| GET | `/api/company` | Company info |
| GET | `/api/policies` | PDF list |
| GET | `/api/policies/{file}/download` | Download PDF |
| POST | `/api/chat` | Policy Q&A (no login) |

### Customer (header: `Authorization: Bearer <token>`)

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/customer/register` | Create account |
| POST | `/api/customer/login` | Login |
| GET | `/api/customer/me` | Profile |
| POST | `/api/customer/logout` | End session |
| POST | `/api/customer/chat` | Logged-in policy chat |
| POST | `/api/applications` | Submit application + uploads |
| GET | `/api/customer/applications` | List my applications |
| POST | `/api/claims` | Submit claim + uploads |
| GET | `/api/claims` | List my claims |

### Admin (header: `Authorization: Bearer <admin_token>`)

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/admin/login` | Body: `{ "password": "..." }` |
| GET | `/api/admin/applications` | All applications |
| PATCH | `/api/admin/applications/{id}` | Decision + notes |
| GET | `/api/admin/claims` | All claims |
| PATCH | `/api/admin/claims/{id}` | Update claim status |

---

## Security notes

- Customer passwords are **bcrypt**-hashed; API uses opaque session tokens (not JWT in cookies).
- Admin uses a single shared password from `.env` — suitable for demos; production should use per-user admin accounts and HTTPS.
- Never commit `.env` or real SMTP/Gemini keys to git.
- Document uploads are stored as base64 in PostgreSQL (demo-friendly; large production systems would use object storage).

---

## Troubleshooting

| Problem | What to try |
|---------|-------------|
| `UndefinedColumn` on `claims` | Restart backend; see database section above |
| Chat/validation errors | Check `GEMINI_API_KEY` and `CB_TXT_FOLDER` |
| Emails not sent | Set `EMAIL_ENABLED=true`, verify SMTP vars; check backend logs |
| Gmail blocks login | Use an App Password, not your normal Gmail password |
| Frontend can’t reach API | Set `VITE_API_BASE_URL=http://127.0.0.1:8001` and rebuild |
| 401 on portal actions | Log in again; token may have expired (7 days) |

---

## License / attribution

Demo insurance portal for VeriShield / MRN Insurance. Policy text and PDFs are local fixtures for RAG and validation.
