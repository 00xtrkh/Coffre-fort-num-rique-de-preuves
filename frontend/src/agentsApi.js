// F1 : appels API de l'enrôlement (Nissrin).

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

function entete(session) {
  return { Authorization: `Bearer ${session?.jeton || ""}` };
}

export const agentsApi = {
  lister: async (session, fetchImpl = fetch) =>
    lireReponse(await fetchImpl("/agents", { headers: entete(session) })),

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
        headers: entete(session),
        body: formulaire,
      })
    );
  },
};
