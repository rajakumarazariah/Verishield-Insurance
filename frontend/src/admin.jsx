import React, { useEffect, useState } from "react";
import { clearAdminToken, fetchJson, getAdminToken, saveAdminToken } from "./api.js";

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

function DocumentCheckSummary({ validation }) {
  if (!validation) return null;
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
            <p>{claim.description}</p>
            <div className="admin-meta">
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
