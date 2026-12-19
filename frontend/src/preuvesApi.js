const BASE = "/preuves";

async function lireErreur(reponse) {
  const corps = await reponse.json().catch(() => ({}));
  return corps.detail || `Erreur API (${reponse.status})`;
}

function entetes() {
  return {};
}

export const preuvesApi = {
  async lister(session, options = {}, fetchImpl = fetch) {
    if (typeof options === "function") {
      fetchImpl = options;
      options = {};
    }
    const { limit = 50, offset = 0 } = options;
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    const reponse = await fetchImpl(`${BASE}?${params}`, { credentials: "same-origin", headers: entetes(session) });
    if (!reponse.ok) throw new Error(await lireErreur(reponse));
    return reponse.json();
  },

  async deposer(session, dossierId, fichier, fetchImpl = fetch) {
    const formulaire = new FormData();
    formulaire.append("dossier_id", dossierId);
    formulaire.append("fichier", fichier);
    const reponse = await fetchImpl(BASE, {
      method: "POST",
      credentials: "same-origin",
      headers: entetes(session),
      body: formulaire,
    });
    if (!reponse.ok) throw new Error(await lireErreur(reponse));
    return reponse.json();
  },

  async consulter(session, preuveId, fetchImpl = fetch) {
    const reponse = await fetchImpl(`${BASE}/${encodeURIComponent(preuveId)}`, {
      credentials: "same-origin",
      headers: entetes(session),
    });
    if (!reponse.ok) throw new Error(await lireErreur(reponse));
    const disposition = reponse.headers.get("Content-Disposition") || "";
    const encoded = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
    const simple = disposition.match(/filename="?([^";]+)"?/i)?.[1];
    return {
      blob: await reponse.blob(),
      filename: encoded ? decodeURIComponent(encoded) : simple || "preuve.bin",
    };
  },
};
