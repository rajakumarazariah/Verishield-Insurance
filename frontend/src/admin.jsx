import React, { useEffect, useState } from "react";
import { clearAdminToken, fetchAdminBlob, fetchJson, getAdminToken, saveAdminToken } from "./api.js";

function AdminApp() {
  const [token, setToken] = useState(() => getAdminToken());
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState("");
  const [loggingIn, setLoggingIn] = useState(false);
  const [tab, setTab] = useState("applications");

  async function handleLogin(event) {
    event.preventDefault();
    setLoginError("");
    setLoggingIn(true);
    try {
      const result = await fetchJson("/api/admin/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password }),
      });
      saveAdminToken(result.data.token);
      setToken(result.data.token);
    } catch (error) {
      setLoginError(error?.message ?? "Login failed.");
    } finally {
      setLoggingIn(false);
    }
  }

  function handleLogout() {
    fetchJson("/api/admin/logout", { method: "POST" }, "admin").catch(() => {});
    clearAdminToken();
    setToken("");
    setPassword("");
  }

  if (!token) {
    return (
      <main className="admin-shell">
        <section className="page-title compact">
          <p className="eyebrow">MRN Insurance</p>
          <h1>Admin review</h1>
          <p>Manual application and claim review. Not linked from the public website.</p>
        </section>
        <form className="form-panel login-panel" onSubmit={handleLogin}>
          <label>
            Admin password
            <input
              onChange={(e) => setPassword(e.target.value)}
              required
              type="password"
              value={password}
            />
          </label>
          {loginError ? <div className="chat-error">{loginError}</div> : null}
          <button className="primary-button" disabled={loggingIn} type="submit">
            Sign in
          </button>
        </form>
      </main>
    );
  }

  return (
    <main className="admin-shell">
      <header className="portal-header">
        <div>
          <p className="eyebrow">MRN Insurance admin</p>
          <h1>Manual review console</h1>
        </div>
        <button className="secondary-button" onClick={handleLogout} type="button">
          Logout
        </button>
      </header>
      <div className="auth-tabs">
        <button className={tab === "applications" ? "active" : ""} onClick={() => setTab("applications")} type="button">
          Applications
        </button>
        <button className={tab === "claims" ? "active" : ""} onClick={() => setTab("claims")} type="button">
          Claims
        </button>
      </div>
      {tab === "applications" ? <ApplicationsReview /> : <ClaimsReview />}
    </main>
  );
}

function AdminDocumentsList({ listPath, filePathPrefix, title = "Uploaded documents" }) {
  const [documents, setDocuments] = useState([]);
  const [error, setError] = useState("");
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const response = await fetchJson(listPath, {}, "admin");
        if (!cancelled) {
          setDocuments(response.data.documents ?? []);
        }
      } catch (loadError) {
        if (!cancelled) {
          setError(loadError?.message ?? "Could not load documents.");
        }
      } finally {
        if (!cancelled) {
          setLoaded(true);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [listPath]);

  async function viewDocument(documentId) {
    try {
      const { url, revoke } = await fetchAdminBlob(`${filePathPrefix}/${documentId}/file`);
      const opened = window.open(url, "_blank", "noopener,noreferrer");
      if (!opened) {
        revoke();
        window.alert("Pop-up blocked. Allow pop-ups to view the document.");
        return;
      }
      window.setTimeout(revoke, 120_000);
    } catch (viewError) {
      window.alert(viewError?.message ?? "Unable to open document.");
    }
  }

  if (!loaded) {
    return <p className="admin-doc-loading">Loading documents…</p>;
  }
  if (error) {
    return <div className="chat-error">{error}</div>;
  }
  if (!documents.length) {
    return null;
  }

  return (
    <div className="admin-uploaded-docs">
      <strong>{title}</strong>
      <ul className="admin-doc-list">
        {documents.map((doc) => (
          <li key={doc.id}>
            <button className="linkish-button" onClick={() => viewDocument(doc.id)} type="button">
              {doc.filename}
            </button>
            <span className="admin-doc-muted"> · {doc.content_type}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function DocumentCheckSummary({ validation }) {
  if (!validation || typeof validation !== "object") return null;
  const hasSignal =
    Boolean(validation.summary) ||
    validation.document_check != null ||
    validation.status != null;
  if (!hasSignal && Object.keys(validation).length === 0) return null;
  const check = validation.document_check || validation.status || "not_ok";
  const label = check === "ok" ? "ok" : "not_ok";
  return (
    <section className="validation-panel">
      <div className="validation-heading">
        <h3>Document check (AI)</h3>
        <StatusPill status={label} />
      </div>
      <p>{validation.summary || "No summary provided."}</p>
    </section>
  );
}

function ApplicationsReview() {
  const [applications, setApplications] = useState([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadApplications();
  }, []);

  async function loadApplications() {
    setLoading(true);
    setError("");
    try {
      const response = await fetchJson("/api/admin/applications", {}, "admin");
      setApplications(response.data.applications ?? []);
    } catch (loadError) {
      setError(loadError?.message ?? "Unable to load applications.");
    } finally {
      setLoading(false);
    }
  }

  async function decide(applicationId, status) {
    const admin_notes = window.prompt(
      "Admin notes",
      status === "approved" ? "Approved after manual document review." : "",
    );
    if (admin_notes === null) return;
    try {
      await fetchJson(
        `/api/admin/applications/${applicationId}`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ status, admin_notes }),
        },
        "admin",
      );
      await loadApplications();
    } catch (decisionError) {
      setError(decisionError?.message ?? "Unable to update application.");
    }
  }

  return (
    <section className="admin-list">
      {error ? <div className="chat-error">{error}</div> : null}
      {loading ? (
        <div className="empty-state">Loading applications...</div>
      ) : applications.length ? (
        applications.map((application) => (
          <article className="admin-card" key={application.id}>
            <div className="admin-card-head">
              <div>
                <h2>{application.product_type}</h2>
                <p>
                  {application.customer_name} · {application.customer_email}
                </p>
              </div>
              <StatusPill status={application.validation_status} />
            </div>
            <DocumentCheckSummary validation={application.validation_result} />
            <AdminDocumentsList
              filePathPrefix="/api/admin/application-documents"
              listPath={`/api/admin/applications/${application.id}/documents`}
            />
            <ApplicantDetails details={application.applicant_details} />
            <div className="admin-meta">
              <span>{application.document_count} uploaded documents</span>
              <span>Status: {application.status}</span>
              {application.admin_notes ? <span>Notes: {application.admin_notes}</span> : null}
            </div>
            <div className="admin-actions">
              <button className="primary-button" onClick={() => decide(application.id, "approved")} type="button">
                Approve
              </button>
              <button
                className="secondary-button"
                onClick={() => decide(application.id, "needs_more_info")}
                type="button"
              >
                Need info
              </button>
              <button className="danger-button" onClick={() => decide(application.id, "rejected")} type="button">
                Reject
              </button>
            </div>
          </article>
        ))
      ) : (
        <div className="empty-state">No customer applications found.</div>
      )}
    </section>
  );
}

function ApplicantDetails({ details: rawDetails }) {
  let details = rawDetails;
  if (typeof details === "string") {
    try {
      details = JSON.parse(details);
    } catch {
      return null;
    }
  }
  if (!details || typeof details !== "object") return null;
  const members = details.family_members;
  return (
    <div className="applicant-details">
      <strong>Applicant details</strong>
      <ul>
        {details.dob ? <li>DOB: {details.dob}</li> : null}
        {details.address ? <li>Address: {details.address}</li> : null}
        {details.nominee ? <li>Nominee: {details.nominee}</li> : null}
        {details.vehicle_number ? <li>Vehicle: {details.vehicle_number}</li> : null}
        {details.medical_history ? <li>Medical history: {details.medical_history}</li> : null}
      </ul>
      {members?.length ? (
        <div>
          <strong>Family members</strong>
          <ul>
            {members.map((member, index) => (
              <li key={`fm-${index}`}>
                {member.name} ({member.relationship}) — DOB {member.dob}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

function claimAiDocStatusLabel(claim) {
  let v = claim.validation_result;
  if (typeof v === "string") {
    try {
      v = JSON.parse(v);
    } catch {
      return "—";
    }
  }
  if (!v || typeof v !== "object") return "—";
  const hasSignal = Boolean(v.summary) || v.document_check != null || v.status != null;
  if (!hasSignal) return "—";
  return claim.validation_status ?? "—";
}

function ClaimsReview() {
  const [claims, setClaims] = useState([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadClaims();
  }, []);

  async function loadClaims() {
    setLoading(true);
    setError("");
    try {
      const response = await fetchJson("/api/admin/claims", {}, "admin");
      setClaims(response.data.claims ?? []);
    } catch (loadError) {
      setError(loadError?.message ?? "Unable to load claims.");
    } finally {
      setLoading(false);
    }
  }

  async function updateClaim(claimId, status) {
    const admin_notes = window.prompt("Admin notes", "");
    if (admin_notes === null) return;
    try {
      await fetchJson(
        `/api/admin/claims/${claimId}`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ status, admin_notes }),
        },
        "admin",
      );
      await loadClaims();
    } catch (decisionError) {
      setError(decisionError?.message ?? "Unable to update claim.");
    }
  }

  return (
    <section className="admin-list">
      {error ? <div className="chat-error">{error}</div> : null}
      {loading ? (
        <div className="empty-state">Loading claims...</div>
      ) : claims.length ? (
        claims.map((claim) => (
          <article className="admin-card" key={claim.id}>
            <div className="admin-card-head">
              <div>
                <h2>
                  {claim.claim_type} claim #{claim.id}
                </h2>
                <p>
                  {claim.customer_name} · {claim.customer_email}
                </p>
              </div>
              <StatusPill status={claim.status} />
            </div>
            <DocumentCheckSummary validation={claim.validation_result} />
            <p>{claim.description}</p>
            <AdminDocumentsList
              filePathPrefix="/api/admin/claim-documents"
              listPath={`/api/admin/claims/${claim.id}/documents`}
            />
            <div className="admin-meta">
              <span>AI doc check: {claimAiDocStatusLabel(claim)}</span>
              <span>Incident: {claim.incident_date}</span>
              {claim.application_id ? <span>Application #{claim.application_id}</span> : null}
              <span>{claim.document_count} documents</span>
              {claim.admin_notes ? <span>Notes: {claim.admin_notes}</span> : null}
            </div>
            <div className="admin-actions">
              <button className="secondary-button" onClick={() => updateClaim(claim.id, "under_review")} type="button">
                Under review
              </button>
              <button className="primary-button" onClick={() => updateClaim(claim.id, "approved")} type="button">
                Approve
              </button>
              <button className="secondary-button" onClick={() => updateClaim(claim.id, "needs_more_info")} type="button">
                Need info
              </button>
              <button className="danger-button" onClick={() => updateClaim(claim.id, "rejected")} type="button">
                Reject
              </button>
            </div>
          </article>
        ))
      ) : (
        <div className="empty-state">No claims submitted yet.</div>
      )}
    </section>
  );
}

function StatusPill({ status }) {
  return <span className={`status-pill ${(status || "pending").replaceAll("_", "-")}`}>{status || "pending"}</span>;
}

export default AdminApp;
