import { useState } from "react";

export default function Preuves({ jetonAgent }) {
  const [fichier, setFichier] = useState(null);
  const [recu, setRecu] = useState(null);
  const [preuveId, setPreuveId] = useState("");
  const [telechargement, setTelechargement] = useState(null);
  const [message, setMessage] = useState("");
  const [erreur, setErreur] = useState("");
  const [occupe, setOccupe] = useState(false);

  function entetes() {
    return { Authorization: `Bearer ${jetonAgent}` };
  }

  async function deposer() {
    setMessage("");
    setErreur("");
    setRecu(null);
    setOccupe(true);
    try {
      if (!fichier) throw new Error("Sélectionnez une preuve.");
      const formulaire = new FormData();
      formulaire.append("fichier", fichier);
      const reponse = await fetch("/preuves", {
        method: "POST",
        headers: entetes(),
        body: formulaire,
      });
      const corps = await reponse.json();
      if (!reponse.ok) throw new Error(corps.detail || "Dépôt refusé.");
      setRecu(corps);
      setPreuveId(corps.id);
      setMessage("Preuve déposée et chiffrée.");
    } catch (error) {
      setErreur(error.message);
    } finally {
      setOccupe(false);
    }
  }

  async function consulter() {
    setMessage("");
    setErreur("");
    setTelechargement(null);
    setOccupe(true);
    try {
      if (!preuveId.trim()) throw new Error("Renseignez l'identifiant de la preuve.");
      const reponse = await fetch(`/preuves/${encodeURIComponent(preuveId.trim())}`, {
        headers: entetes(),
      });
      if (reponse.status === 409) {
        const corps = await reponse.json();
        throw new Error(corps.detail || "ALERTE_INTEGRITE");
      }
      if (!reponse.ok) {
        const corps = await reponse.json();
        throw new Error(corps.detail || "Consultation refusée.");
      }
      const blob = await reponse.blob();
      const url = URL.createObjectURL(blob);
      setTelechargement({ url, nom: reponse.headers.get("content-disposition") || "preuve" });
      setMessage("Intégrité vérifiée : la preuve peut être téléchargée.");
    } catch (error) {
      setErreur(error.message);
    } finally {
      setOccupe(false);
    }
  }

  return (
    <main>
      <header>
        <h1>Preuves judiciaires (F3/F4)</h1>
        <p className="hint">
          Le dépôt calcule un SHA-256 et chiffre le fichier. La consultation
          vérifie l'intégrité avant de servir le contenu.
        </p>
      </header>

      <section className="carte">
        <h2>F3 — Déposer une preuve</h2>
        <label htmlFor="preuveFichier">Fichier de preuve</label>
        <input
          id="preuveFichier"
          type="file"
          onChange={(event) => setFichier(event.target.files?.[0] || null)}
        />
        <button type="button" onClick={deposer} disabled={occupe}>
          Déposer et chiffrer
        </button>
        {recu && (
          <div className="ok">
            <p>Preuve créée : {recu.id}</p>
            <p>SHA-256 : {recu.hash_sha256}</p>
          </div>
        )}
      </section>

      <section className="carte">
        <h2>F4 — Consulter une preuve</h2>
        <label htmlFor="preuveId">Identifiant de la preuve</label>
        <input
          id="preuveId"
          value={preuveId}
          onChange={(event) => setPreuveId(event.target.value)}
          placeholder="UUID reçu après le dépôt"
        />
        <button type="button" onClick={consulter} disabled={occupe}>
          Vérifier et consulter
        </button>
        {telechargement && (
          <p className="ok">
            <a href={telechargement.url} download={telechargement.nom}>
              Télécharger la preuve vérifiée
            </a>
          </p>
        )}
      </section>

      {message && <p className="ok">{message}</p>}
      {erreur && <p className="ko">Erreur : {erreur}</p>}
    </main>
  );
}
