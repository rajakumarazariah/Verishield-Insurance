export const API_BASE_CANDIDATES = [
  import.meta.env.VITE_API_BASE_URL,
  "http://127.0.0.1:8001",
  "http://127.0.0.1:8000",
  "",
].filter((value, index, values) => value !== undefined && values.indexOf(value) === index);

export function getCustomerToken() {
  return localStorage.getItem("mrnSessionToken") || "";
}

export function getAdminToken() {
  return localStorage.getItem("mrnAdminToken") || "";
}

export function saveCustomerAuth(token, customer) {
  localStorage.setItem("mrnSessionToken", token);
  localStorage.setItem("mrnCustomer", JSON.stringify(customer));
}

export function clearCustomerAuth() {
  localStorage.removeItem("mrnSessionToken");
  localStorage.removeItem("mrnCustomer");
}

export function saveAdminToken(token) {
  localStorage.setItem("mrnAdminToken", token);
}

export function clearAdminToken() {
  localStorage.removeItem("mrnAdminToken");
}

export async function fetchJson(path, options = {}, auth = "none") {
  let lastError;
  const headers = { ...(options.headers || {}) };

  if (auth === "customer") {
    const token = getCustomerToken();
    if (token) headers.Authorization = `Bearer ${token}`;
  } else if (auth === "admin") {
    const token = getAdminToken();
    if (token) headers.Authorization = `Bearer ${token}`;
  }

  for (const base of API_BASE_CANDIDATES) {
    try {
      const response = await fetch(`${base}${path}`, { ...options, headers });
      const contentType = response.headers.get("content-type") ?? "";

      if (!response.ok || !contentType.includes("application/json")) {
        let detail = "";
        if (contentType.includes("application/json")) {
          const body = await response.json();
          detail = body.detail;
        }
        throw new Error(
          typeof detail === "string"
            ? detail
            : JSON.stringify(detail) || `Invalid API response from ${base || "same origin"}`,
        );
      }

      return { base, data: await response.json() };
    } catch (error) {
      lastError = error;
    }
  }

  throw lastError;
}

/** Fetch a binary resource with admin Bearer token; returns an object URL to open or download. */
export async function fetchAdminBlob(path) {
  const headers = { Authorization: `Bearer ${getAdminToken()}` };
  let lastError;
  for (const base of API_BASE_CANDIDATES) {
    try {
      const response = await fetch(`${base}${path}`, { headers });
      if (!response.ok) {
        let message = response.statusText;
        const ct = response.headers.get("content-type") ?? "";
        if (ct.includes("application/json")) {
          const body = await response.json();
          if (typeof body.detail === "string") {
            message = body.detail;
          }
        } else {
          const text = await response.text();
          if (text) {
            message = text.slice(0, 200);
          }
        }
        throw new Error(message);
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      return {
        url,
        revoke: () => URL.revokeObjectURL(url),
      };
    } catch (error) {
      lastError = error;
    }
  }
  throw lastError;
}

export function fileToUpload(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result);
      resolve({
        filename: file.name,
        content_type: file.type || "application/octet-stream",
        data_base64: result.includes(",") ? result.split(",")[1] : result,
      });
    };
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

export function formatBytes(bytes) {
  if (!bytes) return "0 KB";
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toFixed(1)} KB`;
  return `${(kb / 1024).toFixed(1)} MB`;
}
