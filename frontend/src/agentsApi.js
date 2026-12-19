// F1 (enrôlement) et F7 (suspension, réactivation, révocation) — Nissrin.

async function lireReponse(reponse) {
  const corps = await reponse.json().catch(() => ({}));
  if (!reponse.ok) {
    const detail = Array.isArray(corps.detail)
      ? corps.detail.map((erreur) => erreur.msg).join(" ; ")
      : corps.detail;
    throw new Error(detail || `Erreur API (${reponse.status})`);
  }
  return corps;
}

function entete() {
  return {};
}

async function changerStatut(session, agentId, action, fetchImpl) {
  return lireReponse(
    await fetchImpl(`/agents/${encodeURIComponent(agentId)}/${action}`, {
      method: "POST",
      credentials: "same-origin",
      headers: entete(session),
    })
  );
}

export const agentsApi = {
  suspendre: (session, agentId, fetchImpl = fetch) =>
    changerStatut(session, agentId, "suspension", fetchImpl),
  reactiver: (session, agentId, fetchImpl = fetch) =>
    changerStatut(session, agentId, "reactivation", fetchImpl),
  revoquer: (session, agentId, fetchImpl = fetch) =>
    changerStatut(session, agentId, "revocation", fetchImpl),

  lister: async (session, fetchImpl = fetch) =>
    lireReponse(await fetchImpl("/agents", { credentials: "same-origin", headers: entete(session) })),

  enroler: async (session, entree, fetchImpl = fetch) => {
    const formulaire = new FormData();
    formulaire.append("pseudonyme", entree.pseudonyme);
    formulaire.append("role", entree.role);
    formulaire.append("cle_publique", entree.clePublique);
    if (entree.dateFin) formulaire.append("date_fin_habilitation", entree.dateFin);
    entree.visages.forEach((fichier) => formulaire.append("visages", fichier));
    entree.empreintes.forEach((fichier) => formulaire.append("empreintes", fichier));
    return lireReponse(
      await fetchImpl("/agents", {
        method: "POST",
        credentials: "same-origin",
        headers: entete(session),
        body: formulaire,
      })
    );
  },
};
