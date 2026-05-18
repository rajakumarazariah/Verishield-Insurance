# VeriShield Insurance Website

FastAPI + React website for VeriShield Insurance Group.

## Environment variables

Add these to `.env` in the project root:

```env
GEMINI_API_KEY=your_real_key_here
NEON_DATABASE_URL=postgresql://...
CB_TXT_FOLDER=C:\path\to\MRN insurance\CB_Txt
SESSION_SECRET=use-a-long-random-string
ADMIN_PASSWORD=your-admin-review-password
```

Optional:

```env
GEMINI_MODEL=gemini-1.5-flash
GEMINI_VALIDATION_MODEL=gemini-2.5-flash
VITE_API_BASE_URL=http://127.0.0.1:8001
```

## Database schema

On startup, the backend creates tables if missing and runs lightweight migrations (`ALTER TABLE ... ADD COLUMN IF NOT EXISTS`) for:

- `customers.password_hash`, `customers.address`
- `claims.customer_id`, `claims.application_id`, and other claim fields

The `claims` table links to customers in two ways:

- **Direct:** `claims.customer_id` → `customers.id`
- **Via application:** `claims.application_id` → `applications.id` → `applications.customer_id`

List and admin queries use both paths so older rows (application-only) still resolve correctly.

If you see `UndefinedColumn` errors for `claims`, **restart the FastAPI server** once so migrations run. If the table was created manually with a different layout, drop and recreate it:

```sql
DROP TABLE IF EXISTS claim_documents;
DROP TABLE IF EXISTS claims;
```

Then restart uvicorn; tables are recreated automatically.

## Run the backend

```powershell
cd "C:\Users\rajsa\OneDrive\Desktop\py--workspace\rasa\MRN insurance\backend"
pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8001
```

## Run the frontend

```powershell
cd "C:\Users\rajsa\OneDrive\Desktop\py--workspace\rasa\MRN insurance\frontend"
npm.cmd install
npm.cmd run dev
```

- Public site: `http://127.0.0.1:5174`
- Admin review (not linked from public nav): `http://127.0.0.1:5174/admin.html`

After `npm run build`, serve from the backend at `http://127.0.0.1:8001/` and `http://127.0.0.1:8001/admin.html`.

## Customer portal

- Register with name, email, phone, address, and password
- Login with email and password
- Apply for insurance (including family members on Family Health Insurance)
- Submit claims with supporting documents

## Admin review

Open `admin.html` directly. Sign in with `ADMIN_PASSWORD` to:

- Review applications with AI document check (ok / not ok) and make manual approve / reject decisions
- Review and update claim statuses

## API overview

| Method | Path | Auth |
|--------|------|------|
| POST | `/api/customer/register` | Public |
| POST | `/api/customer/login` | Public |
| GET | `/api/customer/me` | Customer Bearer |
| POST | `/api/customer/logout` | Customer Bearer |
| POST | `/api/customer/chat` | Customer Bearer |
| POST | `/api/applications` | Customer Bearer |
| GET | `/api/customer/applications` | Customer Bearer |
| POST | `/api/claims` | Customer Bearer |
| GET | `/api/claims` | Customer Bearer |
| POST | `/api/admin/login` | Public |
| GET | `/api/admin/applications` | Admin Bearer |
| PATCH | `/api/admin/applications/{id}` | Admin Bearer |
| GET | `/api/admin/claims` | Admin Bearer |
| PATCH | `/api/admin/claims/{id}` | Admin Bearer |

### Claims data model

| Column | Purpose |
|--------|---------|
| `customer_id` | Owner of the claim (set on every new submission) |
| `application_id` | Optional link to an existing application |
| `claim_type`, `incident_date`, `description` | Claim details |
| `status`, `admin_notes`, `reviewed_at` | Admin workflow |
