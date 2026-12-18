async function reponseJson(url, session, fetchImpl = fetch) {
  const response = await fetchImpl(url, {
    method: "GET",
    headers: { Authorization: `Bearer ${session?.jeton || ""}` },
  });
  const donnees = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(donnees.detail || `Erreur API (${response.status})`);
  }
  return donnees;
}

export function verifierJournal(session, fetchImpl) {
  return reponseJson("/audit/verification", session, fetchImpl);
}

export function listerEntreesAudit(
  session,
  { limit = 50, offset = 0 } = {},
  fetchImpl,
) {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return reponseJson(`/audit/entrees?${query}`, session, fetchImpl);
}
