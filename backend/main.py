import base64
import json
import logging
import os
import re
import secrets
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from passlib.context import CryptContext
from pydantic import BaseModel, Field

from email_service import (
    notify_application_approved,
    notify_application_rejected,
    notify_application_submitted,
    notify_claim_approved,
    notify_claim_rejected,
    notify_claim_submitted,
    notify_registration,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


BASE_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = BASE_DIR / ".env"
OVERVIEW_FILE = BASE_DIR / "company_overview.txt"
PDF_DIR = BASE_DIR / "PDF"
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"
DEFAULT_CB_TXT_DIR = BASE_DIR / "CB_Txt"
GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

SESSION_SECRET = os.getenv("SESSION_SECRET", "change-me-in-production")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "").strip()
CUSTOMER_SESSION_DAYS = 7
ADMIN_SESSION_HOURS = 8

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def _load_env_file() -> None:
    if not ENV_FILE.exists():
        return

    for raw_line in ENV_FILE.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file()

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "").strip()

CB_TXT_DIR = Path(os.getenv("CB_TXT_FOLDER", str(DEFAULT_CB_TXT_DIR))).expanduser()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")
GEMINI_VALIDATION_MODEL = os.getenv("GEMINI_VALIDATION_MODEL", "gemini-2.5-flash")

app = FastAPI(
    title="VeriShield Insurance API",
    description="Company, policy, customer portal and document validation APIs.",
    version="1.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)


class ChatResponse(BaseModel):
    answer: str
    documents_used: list[str]


class CustomerRegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=180, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    phone: str = Field("", max_length=30)
    address: str = Field(..., min_length=5, max_length=500)
    password: str = Field(..., min_length=8, max_length=128)


class CustomerLoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=180, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(..., min_length=1, max_length=128)


class CustomerResponse(BaseModel):
    id: int
    name: str
    email: str
    phone: str | None = None
    address: str | None = None


class AuthResponse(BaseModel):
    token: str
    customer: CustomerResponse


class CustomerChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)


class UploadedDocument(BaseModel):
    filename: str = Field(..., min_length=1, max_length=180)
    content_type: str = Field("application/octet-stream", max_length=120)
    data_base64: str = Field(..., min_length=1)


class InsuranceApplicationRequest(BaseModel):
    product_type: str = Field(..., min_length=2, max_length=80)
    sum_insured: str = Field("", max_length=80)
    applicant_details: dict[str, Any] = Field(default_factory=dict)
    documents: list[UploadedDocument] = Field(default_factory=list, min_length=1, max_length=8)


class AdminLoginRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=128)


class AdminDecisionRequest(BaseModel):
    status: str = Field(..., pattern="^(approved|rejected|needs_more_info)$")
    admin_notes: str = Field("", max_length=2000)


class ClaimCreateRequest(BaseModel):
    application_id: int | None = None
    claim_type: str = Field(..., min_length=2, max_length=80)
    incident_date: str = Field(..., min_length=4, max_length=20)
    description: str = Field(..., min_length=10, max_length=4000)
    documents: list[UploadedDocument] = Field(default_factory=list, min_length=1, max_length=8)


class ClaimDecisionRequest(BaseModel):
    status: str = Field(
        ...,
        pattern="^(submitted|under_review|approved|rejected|needs_more_info)$",
    )
    admin_notes: str = Field("", max_length=2000)


def _read_overview() -> str:
    if not OVERVIEW_FILE.exists():
        return ""
    text = OVERVIEW_FILE.read_text(encoding="utf-8", errors="replace")
    return _clean_text(text)


def _clean_text(text: str) -> str:
    return (
        text.replace("Ã¢â‚¬â€", "-")
        .replace("Ã¢â‚¬â€œ", "-")
        .replace("Ã¢â€šÂ¹", "Rs.")
        .replace("Ã‚Â©", "(c)")
        .replace("â€¢", "-")
        .replace("â€”", "-")
    )


def _read_policy_documents() -> tuple[str, list[str]]:
    if not CB_TXT_DIR.exists() or not CB_TXT_DIR.is_dir():
        raise HTTPException(status_code=500, detail="CB_Txt folder was not found.")

    documents = []
    names = []
    for path in sorted(CB_TXT_DIR.glob("*.txt")):
        text = _clean_text(path.read_text(encoding="utf-8", errors="replace")).strip()
        if not text:
            continue
        names.append(path.name)
        documents.append(f"### {path.name}\n{text}")

    if not documents:
        raise HTTPException(status_code=500, detail="No text policy documents were found.")

    return "\n\n".join(documents), names


def _read_policy_requirements(product_type: str) -> tuple[str, list[str]]:
    policy_content, names = _read_policy_documents()
    product = product_type.lower()
    preferred_names = ["kyc_rules.txt"]
    if "health" in product or "family" in product:
        preferred_names.append("policy_family_health_insurance.txt")
    elif "motor" in product or "vehicle" in product or "car" in product:
        preferred_names.append("policy_motor_insurance.txt")
    elif "life" in product or "term" in product:
        preferred_names.append("policy_term_life_insurance.txt")

    selected = []
    selected_names = []
    for path in sorted(CB_TXT_DIR.glob("*.txt")):
        if path.name not in preferred_names:
            continue
        selected_names.append(path.name)
        selected.append(f"### {path.name}\n{_clean_text(path.read_text(encoding='utf-8', errors='replace')).strip()}")

    return ("\n\n".join(selected) if selected else policy_content), (selected_names or names)


def _build_system_instruction(policy_content: str) -> str:
    return (
        "You are an expert AI assistant for MRN Insurance. Your job is to answer "
        "customer policy questions accurately using ONLY the provided policy documents below.\n\n"
        f"--- START POLICY DOCUMENTS ---\n{policy_content}\n--- END POLICY DOCUMENTS ---\n\n"
        "If the answer cannot be found in the documents, politely state that you do not know."
    )


def _ask_gemini(question: str, system_instruction: str, model: str | None = None, parts: list[dict[str, Any]] | None = None) -> str:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY is not configured in .env.")

    query = urlencode({"key": api_key})
    url = f"{GEMINI_API_URL.format(model=model or GEMINI_MODEL)}?{query}"
    user_parts = parts or [{"text": question}]
    payload = {
        "systemInstruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": "user", "parts": user_parts}],
        "generationConfig": {"temperature": 0.1, "topP": 0.8},
    }
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(request, timeout=90) as response:
            data = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace") or str(error)
        raise HTTPException(status_code=502, detail=f"Gemini API error: {detail}") from error
    except (URLError, TimeoutError) as error:
        raise HTTPException(status_code=502, detail=f"Unable to reach Gemini API: {error}") from error

    response_parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    answer = "\n".join(part.get("text", "") for part in response_parts).strip()
    if not answer:
        raise HTTPException(status_code=502, detail="Gemini returned an empty response.")

    return answer


def _database_url() -> str:
    return os.getenv("NEON_DATABASE_URL") or os.getenv("DATABASE_URL", "")


def _connect_db():
    url = _database_url().strip()
    if not url or "username:password" in url:
        raise HTTPException(status_code=500, detail="NEON_DATABASE_URL or DATABASE_URL is not configured in .env.")
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError as error:
        raise HTTPException(status_code=500, detail="Install backend dependencies: pip install -r backend/requirements.txt") from error

    return psycopg.connect(url, row_factory=dict_row)


def _db_fetchone(query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    with _connect_db() as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            return cur.fetchone()


def _db_fetchall(query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with _connect_db() as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            return list(cur.fetchall())


def _db_execute(query: str, params: tuple[Any, ...] = ()) -> None:
    with _connect_db() as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)


def _migrate_columns() -> None:
    migrations = [
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS password_hash TEXT",
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS address TEXT",
        "ALTER TABLE claims ADD COLUMN IF NOT EXISTS user_id INTEGER REFERENCES customers(id) ON DELETE CASCADE",
        "ALTER TABLE claims ADD COLUMN IF NOT EXISTS customer_id INTEGER REFERENCES customers(id) ON DELETE CASCADE",
        "ALTER TABLE claims ADD COLUMN IF NOT EXISTS application_id INTEGER REFERENCES applications(id) ON DELETE SET NULL",
        "ALTER TABLE claims ADD COLUMN IF NOT EXISTS claim_type TEXT",
        "ALTER TABLE claims ADD COLUMN IF NOT EXISTS incident_date TEXT",
        "ALTER TABLE claims ADD COLUMN IF NOT EXISTS description TEXT",
        "ALTER TABLE claims ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'submitted'",
        "ALTER TABLE claims ADD COLUMN IF NOT EXISTS admin_notes TEXT",
        "ALTER TABLE claims ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMPTZ",
        "ALTER TABLE claims ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()",
        "ALTER TABLE claims ADD COLUMN IF NOT EXISTS validation_status TEXT NOT NULL DEFAULT 'pending'",
        "ALTER TABLE claims ADD COLUMN IF NOT EXISTS validation_result JSONB NOT NULL DEFAULT '{}'::jsonb",
        "UPDATE claims SET customer_id = user_id WHERE customer_id IS NULL AND user_id IS NOT NULL",
        "UPDATE claims SET user_id = customer_id WHERE user_id IS NULL AND customer_id IS NOT NULL",
    ]
    for statement in migrations:
        _db_execute(statement)


def _init_db() -> None:
    if not _database_url().strip() or "username:password" in _database_url():
        return

    schema = """
    CREATE TABLE IF NOT EXISTS customers (
      id SERIAL PRIMARY KEY,
      name TEXT NOT NULL,
      email TEXT UNIQUE NOT NULL,
      phone TEXT,
      password_hash TEXT,
      address TEXT,
      created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS customer_sessions (
      token TEXT PRIMARY KEY,
      customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
      expires_at TIMESTAMPTZ NOT NULL,
      created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS admin_sessions (
      token TEXT PRIMARY KEY,
      expires_at TIMESTAMPTZ NOT NULL,
      created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS applications (
      id SERIAL PRIMARY KEY,
      customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
      product_type TEXT NOT NULL,
      sum_insured TEXT,
      applicant_details JSONB NOT NULL DEFAULT '{}'::jsonb,
      status TEXT NOT NULL DEFAULT 'pending_admin_review',
      validation_status TEXT NOT NULL DEFAULT 'pending',
      validation_result JSONB NOT NULL DEFAULT '{}'::jsonb,
      admin_notes TEXT,
      reviewed_at TIMESTAMPTZ,
      created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS application_documents (
      id SERIAL PRIMARY KEY,
      application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
      filename TEXT NOT NULL,
      content_type TEXT NOT NULL,
      content_base64 TEXT NOT NULL,
      created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS claims (
      id SERIAL PRIMARY KEY,
      user_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
      customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
      application_id INTEGER REFERENCES applications(id) ON DELETE SET NULL,
      claim_type TEXT NOT NULL,
      incident_date TEXT NOT NULL,
      description TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'submitted',
      validation_status TEXT NOT NULL DEFAULT 'pending',
      validation_result JSONB NOT NULL DEFAULT '{}'::jsonb,
      admin_notes TEXT,
      reviewed_at TIMESTAMPTZ,
      created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS claim_documents (
      id SERIAL PRIMARY KEY,
      claim_id INTEGER NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
      filename TEXT NOT NULL,
      content_type TEXT NOT NULL,
      content_base64 TEXT NOT NULL,
      created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS chat_messages (
      id SERIAL PRIMARY KEY,
      customer_id INTEGER REFERENCES customers(id) ON DELETE SET NULL,
      role TEXT NOT NULL,
      message TEXT NOT NULL,
      created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """
    for statement in [item.strip() for item in schema.split(";") if item.strip()]:
        _db_execute(statement)
    _migrate_columns()


@app.on_event("startup")
def startup() -> None:
    _init_db()


def _hash_password(password: str) -> str:
    return pwd_context.hash(password)


def _verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)


def _customer_to_response(row: dict[str, Any]) -> CustomerResponse:
    return CustomerResponse(
        id=row["id"],
        name=row["name"],
        email=row["email"],
        phone=row.get("phone"),
        address=row.get("address"),
    )


def _create_customer_session(customer_id: int) -> str:
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(days=CUSTOMER_SESSION_DAYS)
    _db_execute(
        "INSERT INTO customer_sessions (token, customer_id, expires_at) VALUES (%s, %s, %s)",
        (token, customer_id, expires_at),
    )
    return token


def _create_admin_session() -> str:
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=ADMIN_SESSION_HOURS)
    _db_execute(
        "INSERT INTO admin_sessions (token, expires_at) VALUES (%s, %s)",
        (token, expires_at),
    )
    return token


def _parse_bearer(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid authorization header.")
    return authorization[7:].strip()


def _get_customer_session(token: str) -> dict[str, Any]:
    row = _db_fetchone(
        """
        SELECT c.id, c.name, c.email, c.phone, c.address
        FROM customer_sessions s
        JOIN customers c ON c.id = s.customer_id
        WHERE s.token = %s AND s.expires_at > NOW()
        """,
        (token,),
    )
    if not row:
        raise HTTPException(status_code=401, detail="Session expired or invalid. Please log in again.")
    return row


def _verify_admin_session(token: str) -> None:
    row = _db_fetchone(
        "SELECT token FROM admin_sessions WHERE token = %s AND expires_at > NOW()",
        (token,),
    )
    if not row:
        raise HTTPException(status_code=401, detail="Admin session expired or invalid.")


def get_current_customer(authorization: Annotated[str | None, Header()] = None) -> dict[str, Any]:
    token = _parse_bearer(authorization)
    return _get_customer_session(token)


def get_admin_session(authorization: Annotated[str | None, Header()] = None) -> None:
    token = _parse_bearer(authorization)
    _verify_admin_session(token)


def _policy_title(filename: str) -> str:
    stem = Path(filename).stem
    title = stem.replace("policy_", "").replace("_", " ").replace("-", " ")
    return title.title()


def _list_policies() -> list[dict[str, str | int]]:
    if not PDF_DIR.exists():
        return []

    policies = []
    for path in sorted(PDF_DIR.glob("*.pdf")):
        policies.append(
            {
                "filename": path.name,
                "title": _policy_title(path.name),
                "size_bytes": path.stat().st_size,
                "download_url": f"/api/policies/{path.name}/download",
            }
        )
    return policies


def _user_parts_for_documents(prompt: str, documents: list[UploadedDocument]) -> list[dict[str, Any]]:
    parts: list[dict[str, Any]] = [{"text": prompt}]
    for document in documents:
        parts.append({"text": f"Uploaded document: {document.filename} ({document.content_type})"})
        parts.append(
            {
                "inlineData": {
                    "mimeType": document.content_type or "application/octet-stream",
                    "data": document.data_base64,
                }
            }
        )
    return parts


def _json_from_model_text(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if match:
        cleaned = match.group(0)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return {
            "document_check": "not_ok",
            "summary": "Gemini did not return strict JSON. Manual review required.",
        }


def _validate_documents_with_gemini(application: InsuranceApplicationRequest) -> tuple[dict[str, Any], list[str]]:
    requirements, document_names = _read_policy_requirements(application.product_type)
    system_instruction = (
        "You are a strict insurance document validation reviewer for MRN Insurance. "
        "Validate uploaded customer documents against the supplied policy and KYC requirements. "
        "Use the uploaded files as evidence. Return only JSON with keys: document_check and summary. "
        "document_check must be exactly ok or not_ok. "
        "summary must be 1-3 sentences explaining the decision for an admin reviewer."
    )
    prompt = (
        f"Product type: {application.product_type}\n"
        f"Requested sum insured: {application.sum_insured or 'not provided'}\n"
        f"Applicant details JSON: {json.dumps(application.applicant_details, ensure_ascii=True)}\n\n"
        f"Policy and KYC requirements:\n{requirements}\n\n"
        "Validate these uploads for identity, address, DOB when required, product-specific requirements, "
        "expiry dates, consistency with applicant details and missing/unclear evidence."
    )
    parts = _user_parts_for_documents(prompt, application.documents)

    answer = _ask_gemini(prompt, system_instruction, model=GEMINI_VALIDATION_MODEL, parts=parts)
    result = _json_from_model_text(answer)
    check = str(result.get("document_check", "not_ok")).lower()
    if check not in {"ok", "not_ok"}:
        result["document_check"] = "not_ok"
    else:
        result["document_check"] = check
    if not result.get("summary"):
        result["summary"] = "Document validation completed."
    return result, document_names


def _validate_claim_documents_with_gemini(
    documents: list[UploadedDocument],
    claim_type: str,
    incident_date: str,
    description: str,
    product_type: str | None,
) -> tuple[dict[str, Any], list[str]]:
    if product_type:
        requirements, document_names = _read_policy_requirements(product_type)
    else:
        requirements, document_names = _read_policy_documents()
    system_instruction = (
        "You are a strict insurance document validation reviewer for MRN Insurance. "
        "Validate uploaded claim evidence documents against the supplied policy requirements and claim context. "
        "Use the uploaded files as evidence. Return only JSON with keys: document_check and summary. "
        "document_check must be exactly ok or not_ok. "
        "summary must be 1-3 sentences explaining the decision for an admin reviewer."
    )
    prompt = (
        f"Claim type: {claim_type}\n"
        f"Incident date: {incident_date}\n"
        f"Claim description: {description}\n"
        f"Linked insurance product (if any): {product_type or 'none — use general policy requirements'}\n\n"
        f"Policy and documentation requirements:\n{requirements}\n\n"
        "Validate whether the uploads reasonably support this claim: expected evidence types (bills, reports, photos, "
        "ID, policy copy where relevant), legibility, consistency with dates and claim description, and obvious gaps."
    )
    parts = _user_parts_for_documents(prompt, documents)
    answer = _ask_gemini(prompt, system_instruction, model=GEMINI_VALIDATION_MODEL, parts=parts)
    result = _json_from_model_text(answer)
    check = str(result.get("document_check", "not_ok")).lower()
    if check not in {"ok", "not_ok"}:
        result["document_check"] = "not_ok"
    else:
        result["document_check"] = check
    if not result.get("summary"):
        result["summary"] = "Document validation completed."
    return result, document_names


def _assert_valid_uploads(documents: list[UploadedDocument]) -> None:
    total_bytes = 0
    for document in documents:
        try:
            decoded = base64.b64decode(document.data_base64, validate=True)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=f"{document.filename} is not valid base64.") from error
        total_bytes += len(decoded)
        if len(decoded) > 8 * 1024 * 1024:
            raise HTTPException(status_code=400, detail=f"{document.filename} is larger than 8 MB.")
    if total_bytes > 20 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Total uploaded documents must be under 20 MB.")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/company")
def company() -> dict[str, object]:
    return {
        "name": "VeriShield Insurance Group",
        "tagline": "Protecting What Matters Most",
        "founded": "2005",
        "headquarters": "Mumbai, India",
        "mission": "Transparent, affordable and reliable insurance backed by swift claims processing.",
        "stats": [
            {"label": "Policyholders", "value": "2.5M+"},
            {"label": "Claim Settlement Ratio", "value": "98.2%"},
            {"label": "Average Claim Settlement", "value": "5.8 days"},
            {"label": "Network Hospitals", "value": "12,000+"},
        ],
        "products": [
            "Life Insurance",
            "Health Insurance",
            "Motor Insurance",
            "Travel Insurance",
            "Property & Business Insurance",
        ],
        "contact": {
            "phone": "1800-209-8745",
            "email": "support@verishield.in",
            "whatsapp": "+91-98765-43210",
            "website": "www.verishield.in",
        },
        "regulatory": {
            "authority": "IRDAI",
            "registration_number": "IRDAI/REG/2005/VIG-104",
            "cin": "L66010MH2005PLC298741",
        },
        "overview_text": _read_overview(),
    }


@app.get("/api/policies")
def policies() -> dict[str, list[dict[str, str | int]]]:
    return {"policies": _list_policies()}


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    policy_content, document_names = _read_policy_documents()
    answer = _ask_gemini(request.question.strip(), _build_system_instruction(policy_content))
    return ChatResponse(answer=answer, documents_used=document_names)


@app.post("/api/customer/register", response_model=AuthResponse)
def customer_register(request: CustomerRegisterRequest) -> AuthResponse:
    email = request.email.lower().strip()
    existing = _db_fetchone("SELECT id, password_hash FROM customers WHERE email = %s", (email,))
    if existing and existing.get("password_hash"):
        raise HTTPException(status_code=409, detail="An account with this email already exists. Please log in.")

    password_hash = _hash_password(request.password)
    if existing:
        row = _db_fetchone(
            """
            UPDATE customers
            SET name = %s, phone = %s, address = %s, password_hash = %s
            WHERE email = %s
            RETURNING id, name, email, phone, address
            """,
            (
                request.name.strip(),
                request.phone.strip() or None,
                request.address.strip(),
                password_hash,
                email,
            ),
        )
    else:
        row = _db_fetchone(
            """
            INSERT INTO customers (name, email, phone, address, password_hash)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id, name, email, phone, address
            """,
            (
                request.name.strip(),
                email,
                request.phone.strip() or None,
                request.address.strip(),
                password_hash,
            ),
        )

    if not row:
        raise HTTPException(status_code=500, detail="Unable to register customer.")
    token = _create_customer_session(row["id"])
    notify_registration(row["name"], row["email"])
    return AuthResponse(token=token, customer=_customer_to_response(row))


@app.post("/api/customer/login", response_model=AuthResponse)
def customer_login(request: CustomerLoginRequest) -> AuthResponse:
    email = request.email.lower().strip()
    row = _db_fetchone(
        "SELECT id, name, email, phone, address, password_hash FROM customers WHERE email = %s",
        (email,),
    )
    if not row or not row.get("password_hash"):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not _verify_password(request.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = _create_customer_session(row["id"])
    return AuthResponse(token=token, customer=_customer_to_response(row))


@app.get("/api/customer/me", response_model=CustomerResponse)
def customer_me(customer: Annotated[dict[str, Any], Depends(get_current_customer)]) -> CustomerResponse:
    return _customer_to_response(customer)


@app.post("/api/customer/logout")
def customer_logout(
    customer: Annotated[dict[str, Any], Depends(get_current_customer)],
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, str]:
    token = _parse_bearer(authorization)
    _db_execute("DELETE FROM customer_sessions WHERE token = %s", (token,))
    return {"message": "Logged out."}


@app.post("/api/customer/chat", response_model=ChatResponse)
def customer_chat(
    request: CustomerChatRequest,
    customer: Annotated[dict[str, Any], Depends(get_current_customer)],
) -> ChatResponse:
    policy_content, document_names = _read_policy_documents()
    system = _build_system_instruction(policy_content) + "\n\nHelp the logged-in customer with application guidance."
    _db_execute(
        "INSERT INTO chat_messages (customer_id, role, message) VALUES (%s, %s, %s)",
        (customer["id"], "user", request.question.strip()),
    )
    answer = _ask_gemini(request.question.strip(), system)
    _db_execute(
        "INSERT INTO chat_messages (customer_id, role, message) VALUES (%s, %s, %s)",
        (customer["id"], "assistant", answer),
    )
    return ChatResponse(answer=answer, documents_used=document_names)


@app.post("/api/applications")
def create_application(
    request: InsuranceApplicationRequest,
    customer: Annotated[dict[str, Any], Depends(get_current_customer)],
) -> dict[str, Any]:
    _assert_valid_uploads(request.documents)

    validation_result, _documents_used = _validate_documents_with_gemini(request)
    validation_status = str(validation_result.get("document_check", "not_ok"))

    application = _db_fetchone(
        """
        INSERT INTO applications
          (customer_id, product_type, sum_insured, applicant_details, status, validation_status, validation_result)
        VALUES (%s, %s, %s, %s::jsonb, %s, %s, %s::jsonb)
        RETURNING id, customer_id, product_type, sum_insured, status, created_at
        """,
        (
            customer["id"],
            request.product_type,
            request.sum_insured,
            json.dumps(request.applicant_details),
            "pending_admin_review",
            validation_status,
            json.dumps(validation_result),
        ),
    )
    if not application:
        raise HTTPException(status_code=500, detail="Unable to save application.")

    for document in request.documents:
        _db_execute(
            """
            INSERT INTO application_documents (application_id, filename, content_type, content_base64)
            VALUES (%s, %s, %s, %s)
            """,
            (application["id"], document.filename, document.content_type, document.data_base64),
        )

    notify_application_submitted(
        customer["name"],
        customer["email"],
        application["id"],
        request.product_type,
    )

    return {
        "application": application,
        "message": "Application received and pending manual review.",
    }


@app.get("/api/customer/applications")
def customer_applications(customer: Annotated[dict[str, Any], Depends(get_current_customer)]) -> dict[str, Any]:
    rows = _db_fetchall(
        """
        SELECT id, product_type, sum_insured, status, admin_notes, reviewed_at, created_at
        FROM applications
        WHERE customer_id = %s
        ORDER BY created_at DESC
        """,
        (customer["id"],),
    )
    return {"applications": rows}


@app.post("/api/claims")
def create_claim(
    request: ClaimCreateRequest,
    customer: Annotated[dict[str, Any], Depends(get_current_customer)],
) -> dict[str, Any]:
    _assert_valid_uploads(request.documents)

    linked_product_type: str | None = None
    if request.application_id is not None:
        app_row = _db_fetchone(
            "SELECT id, product_type FROM applications WHERE id = %s AND customer_id = %s",
            (request.application_id, customer["id"]),
        )
        if not app_row:
            raise HTTPException(status_code=404, detail="Linked application not found.")
        linked_product_type = app_row.get("product_type")

    validation_result, _documents_used = _validate_claim_documents_with_gemini(
        request.documents,
        request.claim_type.strip(),
        request.incident_date.strip(),
        request.description.strip(),
        linked_product_type,
    )
    validation_status = str(validation_result.get("document_check", "not_ok"))

    claim = _db_fetchone(
        """
        INSERT INTO claims (
          user_id, customer_id, application_id, claim_type, incident_date, description,
          validation_status, validation_result
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
        RETURNING id, customer_id, application_id, claim_type, incident_date, description, status, validation_status, created_at
        """,
        (
            customer["id"],
            customer["id"],
            request.application_id,
            request.claim_type.strip(),
            request.incident_date.strip(),
            request.description.strip(),
            validation_status,
            json.dumps(validation_result),
        ),
    )
    if not claim:
        raise HTTPException(status_code=500, detail="Unable to save claim.")

    for document in request.documents:
        _db_execute(
            """
            INSERT INTO claim_documents (claim_id, filename, content_type, content_base64)
            VALUES (%s, %s, %s, %s)
            """,
            (claim["id"], document.filename, document.content_type, document.data_base64),
        )

    notify_claim_submitted(
        customer["name"],
        customer["email"],
        claim["id"],
        claim["claim_type"],
        claim["incident_date"],
    )

    return {"claim": claim, "message": "Claim submitted successfully."}


@app.get("/api/claims")
def list_customer_claims(customer: Annotated[dict[str, Any], Depends(get_current_customer)]) -> dict[str, Any]:
    customer_id = customer["id"]
    rows = _db_fetchall(
        """
        SELECT cl.id, cl.application_id, cl.claim_type, cl.incident_date, cl.description,
               cl.status, cl.admin_notes, cl.reviewed_at, cl.created_at,
               cl.validation_status, cl.validation_result,
               COUNT(doc.id) AS document_count
        FROM claims cl
        LEFT JOIN applications a ON a.id = cl.application_id
        LEFT JOIN claim_documents doc ON doc.claim_id = cl.id
        WHERE COALESCE(cl.customer_id, cl.user_id) = %s OR a.customer_id = %s
        GROUP BY cl.id
        ORDER BY cl.created_at DESC
        """,
        (customer_id, customer_id),
    )
    return {"claims": rows}


@app.post("/api/admin/login")
def admin_login(request: AdminLoginRequest) -> dict[str, str]:
    if not ADMIN_PASSWORD:
        raise HTTPException(status_code=500, detail="ADMIN_PASSWORD is not configured in .env.")
    if request.password != ADMIN_PASSWORD:
        raise HTTPException(status_code=401, detail="Invalid admin password.")
    token = _create_admin_session()
    return {"token": token}


@app.post("/api/admin/logout")
def admin_logout(_admin: Annotated[None, Depends(get_admin_session)], authorization: Annotated[str | None, Header()] = None) -> dict[str, str]:
    token = _parse_bearer(authorization)
    _db_execute("DELETE FROM admin_sessions WHERE token = %s", (token,))
    return {"message": "Admin logged out."}


@app.get("/api/admin/applications")
def admin_applications(_admin: Annotated[None, Depends(get_admin_session)]) -> dict[str, Any]:
    rows = _db_fetchall(
        """
        SELECT
          a.id, a.product_type, a.sum_insured, a.applicant_details, a.status,
          a.validation_status, a.validation_result,
          a.admin_notes, a.reviewed_at, a.created_at,
          c.name AS customer_name, c.email AS customer_email,
          COUNT(d.id) AS document_count
        FROM applications a
        JOIN customers c ON c.id = a.customer_id
        LEFT JOIN application_documents d ON d.application_id = a.id
        GROUP BY a.id, c.name, c.email
        ORDER BY a.created_at DESC
        """
    )
    return {"applications": rows}


@app.patch("/api/admin/applications/{application_id}")
def update_admin_decision(
    application_id: int,
    request: AdminDecisionRequest,
    _admin: Annotated[None, Depends(get_admin_session)],
) -> dict[str, Any]:
    row = _db_fetchone(
        """
        UPDATE applications
        SET status = %s, admin_notes = %s, reviewed_at = %s
        WHERE id = %s
        RETURNING id, status, admin_notes, reviewed_at
        """,
        (request.status, request.admin_notes.strip(), datetime.now(timezone.utc), application_id),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Application not found.")

    if request.status in {"approved", "rejected"}:
        customer_row = _db_fetchone(
            """
            SELECT c.name, c.email, a.product_type
            FROM applications a
            JOIN customers c ON c.id = a.customer_id
            WHERE a.id = %s
            """,
            (application_id,),
        )
        if customer_row:
            if request.status == "approved":
                notify_application_approved(
                    customer_row["name"],
                    customer_row["email"],
                    application_id,
                    customer_row["product_type"],
                    request.admin_notes,
                )
            else:
                notify_application_rejected(
                    customer_row["name"],
                    customer_row["email"],
                    application_id,
                    customer_row["product_type"],
                    request.admin_notes,
                )

    return {"application": row}


@app.get("/api/admin/claims")
def admin_claims(_admin: Annotated[None, Depends(get_admin_session)]) -> dict[str, Any]:
    rows = _db_fetchall(
        """
        SELECT
          cl.id, cl.application_id, cl.claim_type, cl.incident_date, cl.description,
          cl.status, cl.admin_notes, cl.reviewed_at, cl.created_at,
          cl.validation_status, cl.validation_result,
          cu.name AS customer_name, cu.email AS customer_email,
          COUNT(doc.id) AS document_count
        FROM claims cl
        LEFT JOIN applications a ON a.id = cl.application_id
        LEFT JOIN customers cu ON cu.id = COALESCE(cl.customer_id, cl.user_id, a.customer_id)
        LEFT JOIN claim_documents doc ON doc.claim_id = cl.id
        GROUP BY cl.id, cl.application_id, cl.claim_type, cl.incident_date, cl.description,
                 cl.status, cl.admin_notes, cl.reviewed_at, cl.created_at,
                 cl.validation_status, cl.validation_result, cu.name, cu.email
        ORDER BY cl.created_at DESC
        """
    )
    return {"claims": rows}


@app.patch("/api/admin/claims/{claim_id}")
def update_claim_decision(
    claim_id: int,
    request: ClaimDecisionRequest,
    _admin: Annotated[None, Depends(get_admin_session)],
) -> dict[str, Any]:
    row = _db_fetchone(
        """
        UPDATE claims
        SET status = %s, admin_notes = %s, reviewed_at = %s
        WHERE id = %s
        RETURNING id, status, admin_notes, reviewed_at
        """,
        (request.status, request.admin_notes.strip(), datetime.now(timezone.utc), claim_id),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Claim not found.")

    if request.status in {"approved", "rejected"}:
        customer_row = _db_fetchone(
            """
            SELECT cu.name, cu.email, cl.claim_type
            FROM claims cl
            LEFT JOIN applications a ON a.id = cl.application_id
            LEFT JOIN customers cu ON cu.id = COALESCE(cl.customer_id, cl.user_id, a.customer_id)
            WHERE cl.id = %s
            """,
            (claim_id,),
        )
        if customer_row and customer_row.get("email"):
            if request.status == "approved":
                notify_claim_approved(
                    customer_row["name"],
                    customer_row["email"],
                    claim_id,
                    customer_row["claim_type"],
                    request.admin_notes,
                )
            else:
                notify_claim_rejected(
                    customer_row["name"],
                    customer_row["email"],
                    claim_id,
                    customer_row["claim_type"],
                    request.admin_notes,
                )

    return {"claim": row}


@app.get("/api/admin/applications/{application_id}/documents")
def admin_application_documents(
    application_id: int,
    _admin: Annotated[None, Depends(get_admin_session)],
) -> dict[str, Any]:
    exists = _db_fetchone("SELECT id FROM applications WHERE id = %s", (application_id,))
    if not exists:
        raise HTTPException(status_code=404, detail="Application not found.")
    rows = _db_fetchall(
        """
        SELECT id, filename, content_type, created_at
        FROM application_documents
        WHERE application_id = %s
        ORDER BY id
        """,
        (application_id,),
    )
    return {"documents": rows}


@app.get("/api/admin/application-documents/{document_id}/file")
def admin_application_document_file(
    document_id: int,
    _admin: Annotated[None, Depends(get_admin_session)],
) -> Response:
    row = _db_fetchone(
        """
        SELECT filename, content_type, content_base64
        FROM application_documents
        WHERE id = %s
        """,
        (document_id,),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Document not found.")
    try:
        data = base64.b64decode(row["content_base64"], validate=True)
    except ValueError as error:
        raise HTTPException(status_code=500, detail="Stored document is corrupted.") from error
    media = row["content_type"] or "application/octet-stream"
    filename = row["filename"] or "document"
    encoded = urllib.parse.quote(filename)
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f"inline; filename*=UTF-8''{encoded}"},
    )


@app.get("/api/admin/claims/{claim_id}/documents")
def admin_claim_documents_list(
    claim_id: int,
    _admin: Annotated[None, Depends(get_admin_session)],
) -> dict[str, Any]:
    exists = _db_fetchone("SELECT id FROM claims WHERE id = %s", (claim_id,))
    if not exists:
        raise HTTPException(status_code=404, detail="Claim not found.")
    rows = _db_fetchall(
        """
        SELECT id, filename, content_type, created_at
        FROM claim_documents
        WHERE claim_id = %s
        ORDER BY id
        """,
        (claim_id,),
    )
    return {"documents": rows}


@app.get("/api/admin/claim-documents/{document_id}/file")
def admin_claim_document_file(
    document_id: int,
    _admin: Annotated[None, Depends(get_admin_session)],
) -> Response:
    row = _db_fetchone(
        """
        SELECT filename, content_type, content_base64
        FROM claim_documents
        WHERE id = %s
        """,
        (document_id,),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Document not found.")
    try:
        data = base64.b64decode(row["content_base64"], validate=True)
    except ValueError as error:
        raise HTTPException(status_code=500, detail="Stored document is corrupted.") from error
    media = row["content_type"] or "application/octet-stream"
    filename = row["filename"] or "document"
    encoded = urllib.parse.quote(filename)
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f"inline; filename*=UTF-8''{encoded}"},
    )


@app.get("/api/policies/{filename}/download")
def download_policy(filename: str) -> FileResponse:
    requested = PDF_DIR / Path(filename).name
    if requested.suffix.lower() != ".pdf" or not requested.exists():
        raise HTTPException(status_code=404, detail="Policy document not found")

    return FileResponse(
        requested,
        media_type="application/pdf",
        filename=requested.name,
    )


if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
