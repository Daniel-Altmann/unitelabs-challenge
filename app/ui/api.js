export async function api(path, body, signal) {
  const response = await fetch(`/api${path}`, {
    signal,
    ...(body === undefined ? {} : {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const message = payload?.detail ?? payload?.error;
    throw new Error(typeof message === 'string' ? message : 'The workcell service could not complete this request.');
  }
  if (!payload) throw new Error('The workcell service returned an empty response.');
  return payload;
}
