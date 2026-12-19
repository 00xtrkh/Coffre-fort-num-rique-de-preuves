async function lire(reponse) {
  const corps = await reponse.json().catch(() => ({}));
  if (!reponse.ok) throw new Error(corps.detail || `Erreur API (${reponse.status})`);
  return corps;
}

function entetes(_session, json = false) {
  return json ? { "Content-Type": "application/json" } : {};
}

export const dossiersApi = {
  lister: async (session, fetchImpl = fetch) =>
    lire(await fetchImpl("/dossiers", { credentials: "same-origin", headers: entetes(session) })),

  creer: async (session, entree, fetchImpl = fetch) =>
    lire(await fetchImpl("/dossiers", {
      method: "POST",
      headers: entetes(session, true),
      body: JSON.stringify(entree),
    })),

  membres: async (session, dossierId, fetchImpl = fetch) =>
    lire(await fetchImpl(`/dossiers/${encodeURIComponent(dossierId)}/membres`, {
      credentials: "same-origin",
      headers: entetes(session),
    })),

  affecterMembre: async (session, dossierId, agentId, fetchImpl = fetch) =>
    lire(await fetchImpl(`/dossiers/${encodeURIComponent(dossierId)}/membres`, {
      method: "POST",
      credentials: "same-origin",
      headers: entetes(session, true),
      body: JSON.stringify({ agent_id: agentId }),
    })),

  retirerMembre: async (session, dossierId, agentId, fetchImpl = fetch) =>
    lire(await fetchImpl(`/dossiers/${encodeURIComponent(dossierId)}/membres/${encodeURIComponent(agentId)}`, {
      method: "DELETE",
      credentials: "same-origin",
      headers: entetes(session),
    })),

  preuvesNonAffectees: async (session, fetchImpl = fetch) =>
    lire(await fetchImpl("/dossiers/non-affectees/preuves", { credentials: "same-origin", headers: entetes(session) })),

  affecterPreuve: async (session, dossierId, preuveId, fetchImpl = fetch) =>
    lire(await fetchImpl(`/dossiers/preuves/${encodeURIComponent(preuveId)}/affectation`, {
      method: "POST",
      credentials: "same-origin",
      headers: entetes(session, true),
      body: JSON.stringify({ dossier_id: dossierId }),
    })),
};
