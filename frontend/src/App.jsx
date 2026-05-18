import React, { useEffect, useMemo, useState } from "react";
import {
  API_BASE_CANDIDATES,
  clearCustomerAuth,
  fetchJson,
  fileToUpload,
  formatBytes,
  getCustomerToken,
  saveCustomerAuth,
} from "./api.js";

const productIcons = {
  "Life Insurance": "shield",
  "Health Insurance": "pulse",
  "Motor Insurance": "car",
  "Travel Insurance": "plane",
  "Property & Business Insurance": "building",
};

const portalProducts = [
  "Health Insurance",
  "Family Health Insurance",
  "Motor Insurance",
  "Term Life Insurance",
];

const emptyFamilyMember = { name: "", relationship: "", dob: "" };

function isFamilyProduct(productType) {
  return productType.toLowerCase().includes("family");
}

function isMotorProduct(productType) {
  return productType.toLowerCase().includes("motor");
}

function isHealthOrLifeProduct(productType) {
  const p = productType.toLowerCase();
  return p.includes("health") || p.includes("life") || p.includes("term");
}

function App() {
  const [company, setCompany] = useState(null);
  const [policies, setPolicies] = useState([]);
  const [policiesLoading, setPoliciesLoading] = useState(true);
  const [policiesError, setPoliciesError] = useState("");
  const [apiBase, setApiBase] = useState(API_BASE_CANDIDATES[0] ?? "");
  const [page, setPage] = useState(() => window.location.hash.replace("#", "") || "home");

  useEffect(() => {
    const onHashChange = () => setPage(window.location.hash.replace("#", "") || "home");
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    setPoliciesLoading(true);
    setPoliciesError("");

    Promise.all([fetchJson("/api/company"), fetchJson("/api/policies")])
      .then(([companyResult, policyResult]) => {
        setApiBase(policyResult.base || companyResult.base || "");
        setCompany(companyResult.data);
        setPolicies(policyResult.data.policies ?? []);
        setPoliciesError("");
      })
      .catch((error) => {
        setCompany({
          name: "VeriShield Insurance Group",
          tagline: "Protecting What Matters Most",
          products: [],
          stats: [],
          contact: {},
          regulatory: {},
        });
        setPolicies([]);
        setPoliciesError(error?.message ?? "Unable to load policy documents.");
      })
      .finally(() => setPoliciesLoading(false));
  }, []);

  const policyCount = useMemo(() => policies.length, [policies]);

  if (!company) {
    return <div className="loading">Loading VeriShield...</div>;
  }

  return (
    <div className="app-shell">
      <header className="site-header">
        <a className="brand" href="#home" aria-label="VeriShield home">
          <span className="brand-mark">
            <Icon name="shield" />
          </span>
          <span>
            <strong>VeriShield</strong>
            <small>Insurance Group</small>
          </span>
        </a>
        <nav className="nav-actions" aria-label="Primary navigation">
          <a className={page === "home" ? "active" : ""} href="#home">
            Home
          </a>
          <a className={page === "policies" ? "active" : ""} href="#policies">
            Policies
          </a>
          <a className={page === "chat" ? "active" : ""} href="#chat">
            Chat
          </a>
          <a className={page === "portal" ? "active" : ""} href="#portal">
            Portal
          </a>
        </nav>
      </header>

      {page === "chat" ? (
        <ChatPage />
      ) : page === "policies" ? (
        <PolicyPage
          company={company}
          policies={policies}
          policiesError={policiesError}
          policiesLoading={policiesLoading}
          apiBase={apiBase}
        />
      ) : page === "portal" ? (
        <CustomerPortal />
      ) : (
        <HomePage company={company} policyCount={policyCount} />
      )}
    </div>
  );
}

function HomePage({ company, policyCount }) {
  return (
    <main>
      <section className="hero-section">
        <div className="hero-copy">
          <p className="eyebrow">
            <Icon name="check" /> IRDAI registered since {company.founded}
          </p>
          <h1>{company.name}</h1>
          <p className="tagline">{company.tagline}</p>
          <p className="hero-text">{company.mission}</p>
          <div className="hero-actions">
            <a className="primary-button" href="#portal">
              <Icon name="user" />
              Customer portal
            </a>
            <a className="secondary-button" href="#policies">
              View policy documents
            </a>
            <a className="secondary-button" href="#chat">
              Ask policy assistant
            </a>
          </div>
        </div>
        <div className="assurance-panel" aria-label="Insurance assurance highlights">
          <div className="shield-visual">
            <Icon name="shield" />
          </div>
          <div>
            <span>{policyCount}</span>
            <p>downloadable policy documents available now</p>
          </div>
        </div>
      </section>

      <section className="stats-band" aria-label="Company statistics">
        {company.stats.map((stat) => (
          <div className="stat-item" key={stat.label}>
            <strong>{stat.value}</strong>
            <span>{stat.label}</span>
          </div>
        ))}
      </section>

      <section className="content-section">
        <div className="section-heading">
          <p className="eyebrow">
            <Icon name="spark" /> Coverage portfolio
          </p>
          <h2>Protection for individuals, families and businesses.</h2>
        </div>
        <div className="product-grid">
          {company.products.map((product) => {
            const productIcon = productIcons[product] ?? "shield";
            return (
              <article className="product-card" key={product}>
                <Icon name={productIcon} />
                <h3>{product}</h3>
                <p>Clear coverage options with digital claims support and compliance-first operations.</p>
              </article>
            );
          })}
        </div>
      </section>

      <section className="info-band">
        <div>
          <p className="eyebrow">
            <Icon name="users" /> Customer care
          </p>
          <h2>24x7 support for claims, renewals and policy questions.</h2>
        </div>
        <div className="contact-list">
          <span>{company.contact.phone}</span>
          <span>{company.contact.email}</span>
          <span>{company.contact.whatsapp}</span>
        </div>
      </section>
    </main>
  );
}

function PolicyPage({ company, policies, policiesError, policiesLoading, apiBase }) {
  return (
    <main>
      <section className="page-title">
        <p className="eyebrow">
          <Icon name="home" /> Policy centre
        </p>
        <h1>Download policy details documents</h1>
        <p>
          Review VeriShield policy documents, KYC rules and product terms directly from the official document library.
        </p>
      </section>

      <section className="policy-list" aria-label="Available policy documents">
        {policiesLoading ? (
          <div className="empty-state">Loading policy documents...</div>
        ) : policiesError ? (
          <div className="empty-state">
            Policy documents could not be loaded. Make sure the FastAPI backend is running.
          </div>
        ) : policies.length === 0 ? (
          <div className="empty-state">No PDF documents were returned by the backend.</div>
        ) : (
          policies.map((policy) => (
            <article className="policy-row" key={policy.filename}>
              <div>
                <h2>{policy.title}</h2>
                <p>{formatBytes(policy.size_bytes)} PDF document</p>
              </div>
              <a className="download-button" href={`${apiBase}${policy.download_url}`}>
                <Icon name="download" />
                Download
              </a>
            </article>
          ))
        )}
      </section>

      <section className="regulatory-band">
        <div>
          <strong>{company.regulatory.authority} Registered</strong>
          <span>Registration: {company.regulatory.registration_number}</span>
        </div>
        <div>
          <strong>Corporate Identity</strong>
          <span>CIN: {company.regulatory.cin}</span>
        </div>
      </section>
    </main>
  );
}

function ChatPage() {
  return (
    <main>
      <section className="chat-layout">
        <div className="chat-intro">
          <p className="eyebrow">
            <Icon name="message" /> MRN policy assistant
          </p>
          <h1>Ask questions from the policy documents</h1>
          <p>
            Answers are generated from the text files in the configured CB_Txt folder. When the documents do not contain
            an answer, the assistant is instructed to say it does not know.
          </p>
        </div>
        <ChatPanel endpoint="/api/chat" />
      </section>
    </main>
  );
}

function CustomerPortal() {
  const [customer, setCustomer] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem("mrnCustomer") || "null");
    } catch {
      return null;
    }
  });
  const [authMode, setAuthMode] = useState("login");
  const [registerForm, setRegisterForm] = useState({
    name: "",
    email: "",
    phone: "",
    address: "",
    password: "",
    confirmPassword: "",
  });
  const [loginForm, setLoginForm] = useState({ email: "", password: "" });
  const [authError, setAuthError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (!customer || !getCustomerToken()) return;
    fetchJson("/api/customer/me", {}, "customer")
      .then((result) => setCustomer(result.data))
      .catch(() => {
        clearCustomerAuth();
        setCustomer(null);
      });
  }, []);

  async function handleRegister(event) {
    event.preventDefault();
    setAuthError("");
    if (registerForm.password !== registerForm.confirmPassword) {
      setAuthError("Passwords do not match.");
      return;
    }
    setIsSubmitting(true);
    try {
      const result = await fetchJson(
        "/api/customer/register",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: registerForm.name,
            email: registerForm.email,
            phone: registerForm.phone,
            address: registerForm.address,
            password: registerForm.password,
          }),
        },
        "none",
      );
      saveCustomerAuth(result.data.token, result.data.customer);
      setCustomer(result.data.customer);
    } catch (error) {
      setAuthError(error?.message ?? "Unable to register.");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleLogin(event) {
    event.preventDefault();
    setAuthError("");
    setIsSubmitting(true);
    try {
      const result = await fetchJson(
        "/api/customer/login",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(loginForm),
        },
        "none",
      );
      saveCustomerAuth(result.data.token, result.data.customer);
      setCustomer(result.data.customer);
    } catch (error) {
      setAuthError(error?.message ?? "Unable to login.");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleLogout() {
    try {
      await fetchJson("/api/customer/logout", { method: "POST" }, "customer");
    } catch {
      // ignore
    }
    clearCustomerAuth();
    setCustomer(null);
  }

  if (!customer || !getCustomerToken()) {
    return (
      <main className="portal-shell">
        <section className="page-title compact">
          <p className="eyebrow">
            <Icon name="user" /> Customer portal
          </p>
          <h1>Create an account or sign in</h1>
        </section>
        <div className="auth-tabs">
          <button
            className={authMode === "login" ? "active" : ""}
            onClick={() => setAuthMode("login")}
            type="button"
          >
            Login
          </button>
          <button
            className={authMode === "register" ? "active" : ""}
            onClick={() => setAuthMode("register")}
            type="button"
          >
            Register
          </button>
        </div>
        {authMode === "register" ? (
          <form className="form-panel login-panel" onSubmit={handleRegister}>
            <label>
              Full name
              <input
                onChange={(e) => setRegisterForm({ ...registerForm, name: e.target.value })}
                required
                value={registerForm.name}
              />
            </label>
            <label>
              Email
              <input
                onChange={(e) => setRegisterForm({ ...registerForm, email: e.target.value })}
                required
                type="email"
                value={registerForm.email}
              />
            </label>
            <label>
              Phone
              <input
                onChange={(e) => setRegisterForm({ ...registerForm, phone: e.target.value })}
                value={registerForm.phone}
              />
            </label>
            <label>
              Address
              <textarea
                onChange={(e) => setRegisterForm({ ...registerForm, address: e.target.value })}
                required
                rows={3}
                value={registerForm.address}
              />
            </label>
            <label>
              Password
              <input
                onChange={(e) => setRegisterForm({ ...registerForm, password: e.target.value })}
                required
                type="password"
                value={registerForm.password}
              />
            </label>
            <label>
              Confirm password
              <input
                onChange={(e) => setRegisterForm({ ...registerForm, confirmPassword: e.target.value })}
                required
                type="password"
                value={registerForm.confirmPassword}
              />
            </label>
            {authError ? <div className="chat-error">{authError}</div> : null}
            <button className="primary-button" disabled={isSubmitting} type="submit">
              <Icon name="user" />
              Register
            </button>
          </form>
        ) : (
          <form className="form-panel login-panel" onSubmit={handleLogin}>
            <label>
              Email
              <input
                onChange={(e) => setLoginForm({ ...loginForm, email: e.target.value })}
                required
                type="email"
                value={loginForm.email}
              />
            </label>
            <label>
              Password
              <input
                onChange={(e) => setLoginForm({ ...loginForm, password: e.target.value })}
                required
                type="password"
                value={loginForm.password}
              />
            </label>
            {authError ? <div className="chat-error">{authError}</div> : null}
            <button className="primary-button" disabled={isSubmitting} type="submit">
              <Icon name="login" />
              Login
            </button>
          </form>
        )}
      </main>
    );
  }

  return (
    <main className="portal-shell">
      <section className="portal-header">
        <div>
          <p className="eyebrow">
            <Icon name="user" /> Customer portal
          </p>
          <h1>Welcome, {customer.name}</h1>
          {customer.address ? <p className="portal-address">{customer.address}</p> : null}
        </div>
        <button className="secondary-button" onClick={handleLogout} type="button">
          Logout
        </button>
      </section>
      <section className="portal-grid">
        <div className="portal-column">
          <h2>AI application assistant</h2>
          <ChatPanel endpoint="/api/customer/chat" useAuth />
        </div>
        <ApplicationForm customer={customer} />
      </section>
      <ClaimsPanel customer={customer} />
    </main>
  );
}

function ChatPanel({ endpoint, useAuth = false }) {
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      text: "Hello. Ask me about MRN Insurance policy terms, KYC rules, claims, exclusions or coverage from the document library.",
    },
  ]);
  const [question, setQuestion] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    const trimmedQuestion = question.trim();
    if (!trimmedQuestion || isSending) return;

    setQuestion("");
    setError("");
    setIsSending(true);
    setMessages((current) => [...current, { role: "user", text: trimmedQuestion }]);

    try {
      const result = await fetchJson(
        endpoint,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question: trimmedQuestion }),
        },
        useAuth ? "customer" : "none",
      );
      setMessages((current) => [
        ...current,
        {
          role: "assistant",
          text: result.data.answer,
          documents: result.data.documents_used ?? [],
        },
      ]);
    } catch (chatError) {
      setError(chatError?.message ?? "Unable to contact the policy assistant.");
      setMessages((current) => [
        ...current,
        {
          role: "assistant",
          text: "I could not answer that right now. Please check that the backend is running and you are logged in.",
        },
      ]);
    } finally {
      setIsSending(false);
    }
  }

  return (
    <section className="chat-panel" aria-label="Policy chatbot">
      <div className="message-list">
        {messages.map((message, index) => (
          <article className={`message-bubble ${message.role}`} key={`${message.role}-${index}`}>
            <span>{message.role === "user" ? "You" : "MRN Assistant"}</span>
            <p>{message.text}</p>
            {message.documents?.length ? <small>Documents loaded: {message.documents.join(", ")}</small> : null}
          </article>
        ))}
        {isSending ? (
          <article className="message-bubble assistant">
            <span>MRN Assistant</span>
            <p>Checking the policy documents...</p>
          </article>
        ) : null}
      </div>
      {error ? <div className="chat-error">{error}</div> : null}
      <form className="chat-form" onSubmit={handleSubmit}>
        <textarea
          aria-label="Ask a policy question"
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Example: Which documents do I need for health insurance?"
          rows="3"
          value={question}
        />
        <button className="primary-button" disabled={isSending || !question.trim()} type="submit">
          <Icon name="send" />
          Ask
        </button>
      </form>
    </section>
  );
}

function ApplicationForm({ customer }) {
  const [form, setForm] = useState({
    product_type: "Health Insurance",
    sum_insured: "1000000",
    dob: "",
    address: customer.address || "",
    nominee: "",
    vehicle_number: "",
    medical_history: "",
    family_members: [{ ...emptyFamilyMember }],
  });
  const [files, setFiles] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [submitMessage, setSubmitMessage] = useState("");
  const [error, setError] = useState("");
  const [applications, setApplications] = useState([]);

  useEffect(() => {
    loadApplications();
  }, [customer.id]);

  async function loadApplications() {
    try {
      const response = await fetchJson("/api/customer/applications", {}, "customer");
      setApplications(response.data.applications ?? []);
    } catch {
      setApplications([]);
    }
  }

  function updateFamilyMember(index, field, value) {
    setForm((current) => {
      const members = [...current.family_members];
      members[index] = { ...members[index], [field]: value };
      return { ...current, family_members: members };
    });
  }

  function addFamilyMember() {
    setForm((current) => ({
      ...current,
      family_members: [...current.family_members, { ...emptyFamilyMember }],
    }));
  }

  function removeFamilyMember(index) {
    setForm((current) => ({
      ...current,
      family_members: current.family_members.filter((_, i) => i !== index),
    }));
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setSubmitMessage("");
    setSubmitting(true);
    try {
      const documents = await Promise.all([...files].map(fileToUpload));
      const familyMembers = isFamilyProduct(form.product_type)
        ? form.family_members.filter((m) => m.name.trim())
        : undefined;

      const response = await fetchJson(
        "/api/applications",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            product_type: form.product_type,
            sum_insured: form.sum_insured,
            applicant_details: {
              name: customer.name,
              email: customer.email,
              phone: customer.phone,
              dob: form.dob,
              address: form.address,
              nominee: form.nominee,
              vehicle_number: isMotorProduct(form.product_type) ? form.vehicle_number : undefined,
              medical_history: isHealthOrLifeProduct(form.product_type) ? form.medical_history : undefined,
              family_members: familyMembers,
            },
            documents,
          }),
        },
        "customer",
      );
      setSubmitMessage(response.data.message || "Application received and pending manual review.");
      setFiles([]);
      await loadApplications();
    } catch (submitError) {
      setError(submitError?.message ?? "Unable to submit application.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="portal-column">
      <h2>Apply for insurance</h2>
      <form className="form-panel" onSubmit={handleSubmit}>
        <label>
          Product
          <select value={form.product_type} onChange={(e) => setForm({ ...form, product_type: e.target.value })}>
            {portalProducts.map((product) => (
              <option key={product}>{product}</option>
            ))}
          </select>
        </label>
        <label>
          Sum insured
          <input value={form.sum_insured} onChange={(e) => setForm({ ...form, sum_insured: e.target.value })} />
        </label>
        <label>
          Date of birth
          <input type="date" value={form.dob} onChange={(e) => setForm({ ...form, dob: e.target.value })} required />
        </label>
        <label>
          Address
          <textarea value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} required />
        </label>
        <label>
          Nominee
          <input value={form.nominee} onChange={(e) => setForm({ ...form, nominee: e.target.value })} />
        </label>
        {isMotorProduct(form.product_type) ? (
          <label>
            Vehicle number
            <input
              value={form.vehicle_number}
              onChange={(e) => setForm({ ...form, vehicle_number: e.target.value })}
            />
          </label>
        ) : null}
        {isHealthOrLifeProduct(form.product_type) ? (
          <label>
            Medical history
            <textarea
              value={form.medical_history}
              onChange={(e) => setForm({ ...form, medical_history: e.target.value })}
            />
          </label>
        ) : null}
        {isFamilyProduct(form.product_type) ? (
          <fieldset className="family-members-fieldset">
            <legend>Family members</legend>
            {form.family_members.map((member, index) => (
              <div className="family-member-row" key={`member-${index}`}>
                <label>
                  Name
                  <input
                    onChange={(e) => updateFamilyMember(index, "name", e.target.value)}
                    required
                    value={member.name}
                  />
                </label>
                <label>
                  Relationship
                  <input
                    onChange={(e) => updateFamilyMember(index, "relationship", e.target.value)}
                    placeholder="Spouse, Child, Parent"
                    required
                    value={member.relationship}
                  />
                </label>
                <label>
                  Date of birth
                  <input
                    onChange={(e) => updateFamilyMember(index, "dob", e.target.value)}
                    required
                    type="date"
                    value={member.dob}
                  />
                </label>
                {form.family_members.length > 1 ? (
                  <button className="text-button" onClick={() => removeFamilyMember(index)} type="button">
                    Remove
                  </button>
                ) : null}
              </div>
            ))}
            <button className="secondary-button" onClick={addFamilyMember} type="button">
              Add family member
            </button>
          </fieldset>
        ) : null}
        <label>
          Upload KYC and product documents
          <input
            accept=".pdf,.png,.jpg,.jpeg,.webp,.txt"
            multiple
            onChange={(e) => setFiles(e.target.files)}
            required
            type="file"
          />
        </label>
        {error ? <div className="chat-error">{error}</div> : null}
        {submitMessage ? <div className="success-banner">{submitMessage}</div> : null}
        <button className="primary-button" disabled={submitting || !files.length} type="submit">
          <Icon name="upload" />
          {submitting ? "Submitting..." : "Submit application"}
        </button>
      </form>
      <section className="history-panel">
        <h3>Application history</h3>
        {applications.length ? (
          applications.map((application) => (
            <article className="history-row" key={application.id}>
              <div>
                <strong>{application.product_type}</strong>
                <span>{application.status}</span>
                {application.admin_notes ? <small>{application.admin_notes}</small> : null}
              </div>
              <StatusPill status={application.status} />
            </article>
          ))
        ) : (
          <p>No applications yet.</p>
        )}
      </section>
    </div>
  );
}

function ClaimsPanel({ customer }) {
  const [form, setForm] = useState({
    claim_type: "Health",
    incident_date: "",
    description: "",
    application_id: "",
  });
  const [files, setFiles] = useState([]);
  const [claims, setClaims] = useState([]);
  const [applications, setApplications] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    loadClaims();
    loadApplications();
  }, [customer.id]);

  async function loadClaims() {
    try {
      const response = await fetchJson("/api/claims", {}, "customer");
      setClaims(response.data.claims ?? []);
    } catch {
      setClaims([]);
    }
  }

  async function loadApplications() {
    try {
      const response = await fetchJson("/api/customer/applications", {}, "customer");
      setApplications(response.data.applications ?? []);
    } catch {
      setApplications([]);
    }
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setMessage("");
    setSubmitting(true);
    try {
      const documents = await Promise.all([...files].map(fileToUpload));
      const response = await fetchJson(
        "/api/claims",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            claim_type: form.claim_type,
            incident_date: form.incident_date,
            description: form.description,
            application_id: form.application_id ? Number(form.application_id) : null,
            documents,
          }),
        },
        "customer",
      );
      setMessage(response.data.message || "Claim submitted successfully.");
      setForm({ claim_type: "Health", incident_date: "", description: "", application_id: "" });
      setFiles([]);
      await loadClaims();
    } catch (submitError) {
      setError(submitError?.message ?? "Unable to submit claim.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="claims-section portal-column">
      <h2>Submit a claim</h2>
      <form className="form-panel" onSubmit={handleSubmit}>
        <label>
          Claim type
          <select value={form.claim_type} onChange={(e) => setForm({ ...form, claim_type: e.target.value })}>
            <option>Health</option>
            <option>Motor</option>
            <option>Life</option>
            <option>Travel</option>
            <option>Other</option>
          </select>
        </label>
        <label>
          Incident date
          <input
            onChange={(e) => setForm({ ...form, incident_date: e.target.value })}
            required
            type="date"
            value={form.incident_date}
          />
        </label>
        <label>
          Link to application (optional)
          <select
            onChange={(e) => setForm({ ...form, application_id: e.target.value })}
            value={form.application_id}
          >
            <option value="">None</option>
            {applications.map((app) => (
              <option key={app.id} value={app.id}>
                #{app.id} — {app.product_type}
              </option>
            ))}
          </select>
        </label>
        <label>
          Description
          <textarea
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            required
            rows={4}
            value={form.description}
          />
        </label>
        <label>
          Supporting documents
          <input
            accept=".pdf,.png,.jpg,.jpeg,.webp,.txt"
            multiple
            onChange={(e) => setFiles(e.target.files)}
            required
            type="file"
          />
        </label>
        {error ? <div className="chat-error">{error}</div> : null}
        {message ? <div className="success-banner">{message}</div> : null}
        <button className="primary-button" disabled={submitting || !files.length} type="submit">
          Submit claim
        </button>
      </form>
      <section className="history-panel">
        <h3>Claim history</h3>
        {claims.length ? (
          claims.map((claim) => (
            <article className="history-row" key={claim.id}>
              <div>
                <strong>{claim.claim_type}</strong>
                <span>{claim.incident_date}</span>
                {claim.admin_notes ? <small>{claim.admin_notes}</small> : null}
              </div>
              <StatusPill status={claim.status} />
            </article>
          ))
        ) : (
          <p>No claims submitted yet.</p>
        )}
      </section>
    </section>
  );
}

function StatusPill({ status }) {
  return <span className={`status-pill ${(status || "pending").replaceAll("_", "-")}`}>{status || "pending"}</span>;
}

function Icon({ name }) {
  const icons = {
    shield: "M12 3l7 3v5c0 5-3.2 8.6-7 10-3.8-1.4-7-5-7-10V6l7-3z",
    check: "M5 12l4 4 10-10",
    spark: "M12 3l1.8 5.1L19 10l-5.2 1.9L12 17l-1.8-5.1L5 10l5.2-1.9L12 3z",
    pulse: "M3 12h4l2-5 4 10 2-5h6",
    car: "M5 15h14l-2-6H7l-2 6zM7 18h.1M17 18h.1",
    plane: "M3 11l18-7-7 18-4-8-7-3z",
    building: "M5 21V5h10v16M15 9h4v12M8 9h2M8 13h2M8 17h2",
    users: "M8 12a4 4 0 100-8 4 4 0 000 8zM2 21a6 6 0 0112 0M17 11a3 3 0 100-6M15 21a5 5 0 015-5",
    home: "M3 11l9-7 9 7v10h-6v-6H9v6H3V11z",
    download: "M12 3v12M7 10l5 5 5-5M5 21h14",
    message: "M21 15a4 4 0 01-4 4H8l-5 3V7a4 4 0 014-4h10a4 4 0 014 4v8z",
    send: "M22 2L11 13M22 2l-7 20-4-9-9-4 20-7z",
    user: "M20 21a8 8 0 10-16 0M12 11a4 4 0 100-8 4 4 0 000 8z",
    login: "M15 3h4a2 2 0 012 2v14a2 2 0 01-2 2h-4M10 17l5-5-5-5M15 12H3",
    upload: "M12 16V4M7 9l5-5 5 5M5 20h14",
  };

  return (
    <svg className={`icon icon-${name}`} viewBox="0 0 24 24" aria-hidden="true">
      <path d={icons[name] ?? icons.shield} />
    </svg>
  );
}

export default App;
