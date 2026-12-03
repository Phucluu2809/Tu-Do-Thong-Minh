let sessionToken = null;

export async function token() { return sessionToken; }

export async function login(email, password) {
  const response = await fetch('/api/auth/login', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({email, password}),
    cache: 'no-store',
    signal: AbortSignal.timeout(15000),
  });
  const result = await response.json();
  if (!response.ok || !result.token) {
    throw new Error(result.detail || 'Không đăng nhập được.');
  }
  sessionToken = result.token;
}

export function setDemoToken(value) { sessionToken = value; }
export async function logout() { sessionToken = null; }
