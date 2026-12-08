const BASE = "/operations-preuves";

async function reponseJson(url, session, options = {}, fetchImpl = fetch) {
  const reponse = await fetchImpl(url, {
    ...options,
    headers: {
      Authorization: `Bearer ${session?.jeton || ""}`,
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...options.headers,
    },
  });
  const corps = await reponse.json().catch(() => ({}));
  if (!reponse.ok) {
    throw new Error(corps.detail || `Erreur API (${reponse.status})`);
  }
  return corps;
}

export const operationsPreuvesApi = {
  tableauDeBord: (session, fetchImpl) =>
    reponseJson(`${BASE}/tableau-de-bord`, session, {}, fetchImpl),
  preuves: (session, fetchImpl) =>
    reponseJson(`${BASE}/preuves`, session, {}, fetchImpl),
  destinataires: (session, fetchImpl) =>
    reponseJson(`${BASE}/destinataires`, session, {}, fetchImpl),
  historique: (session, fetchImpl) =>
    reponseJson(`${BASE}/demandes`, session, {}, fetchImpl),
  enAttente: (session, fetchImpl) =>
    reponseJson(`${BASE}/demandes/en-attente`, session, {}, fetchImpl),
  demanderTransfert: (session, entree, fetchImpl) =>
    reponseJson(
      `${BASE}/transferts`,
      session,
      { method: "POST", body: JSON.stringify(entree) },
      fetchImpl,
    ),
  demanderExport: (session, entree, fetchImpl) =>
    reponseJson(
      `${BASE}/exports`,
      session,
      { method: "POST", body: JSON.stringify(entree) },
      fetchImpl,
    ),
  approuver: (session, id, fetchImpl) =>
    reponseJson(`${BASE}/demandes/${encodeURIComponent(id)}/approbation`, session, { method: "POST" }, fetchImpl),
  refuser: (session, id, motif_refus, fetchImpl) =>
    reponseJson(
      `${BASE}/demandes/${encodeURIComponent(id)}/refus`,
      session,
      { method: "POST", body: JSON.stringify({ motif_refus }) },
      fetchImpl,
    ),
  executerTransfert: (session, id, fetchImpl) =>
    reponseJson(
      `${BASE}/demandes/${encodeURIComponent(id)}/executer-transfert`,
      session,
      { method: "POST" },
      fetchImpl,
    ),
  executerExport: async (session, id, fetchImpl = fetch) => {
    const reponse = await fetchImpl(
      `${BASE}/demandes/${encodeURIComponent(id)}/executer-export`,
      { method: "POST", headers: { Authorization: `Bearer ${session?.jeton || ""}` } },
    );
    if (!reponse.ok) {
      const corps = await reponse.json().catch(() => ({}));
      throw new Error(corps.detail || `Erreur API (${reponse.status})`);
    }
    const entete = reponse.headers.get("Content-Disposition") || "";
    const encoded = entete.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
    const simple = entete.match(/filename="?([^";]+)"?/i)?.[1];
    return {
      blob: await reponse.blob(),
      filename: encoded ? decodeURIComponent(encoded) : simple || "export-preuve.zip",
    };
  },
};
