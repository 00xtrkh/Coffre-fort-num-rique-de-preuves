import { useEffect, useState } from "react";

import { decoderChargeJwt, signerNonce } from "./crypto.js";

export default function ModeDegrade({ jetonAgent }) {
  const [demandeurId, setDemandeurId] = useState("");
  const [motif, setMotif] = useState("Capteur biométrique hors service");
  const [demande, setDemande] = useState(null);
  const [validateurJeton, setValidateurJeton] = useState("");
  const [demandeId, setDemandeId] = useState("");
  const [resultatValidation, setResultatValidation] = useState(null);
  const [graine, setGraine] = useState("");
  const [motDePasse, setMotDePasse] = useState("");
  const [codeTotp, setCodeTotp] = useState("");
  const [nonce, setNonce] = useState("");
  const [session, setSession] = useState(null);
  const [erreur, setErreur] = useState("");
  const [occupe, setOccupe] = useState(false);

  useEffect(() => {
    if (jetonAgent) setValidateurJeton(jetonAgent);
  }, [jetonAgent]);

  async function demander() {
    setErreur("");
    setDemande(null);
    setResultatValidation(null);
    setSession(null);
    setOccupe(true);
    try {
      if (!demandeurId.trim()) throw new Error("Renseignez l'agent demandeur.");
      const reponse = await fetch("/auth/alternatif/demande", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ agent_id: demandeurId.trim(), motif }),
      });
      const corps = await reponse.json();
      if (!reponse.ok) throw new Error(corps.detail || "Demande refusée.");
      setDemande(corps);
      setDemandeId(corps.demande_id);
    } catch (error) {
      setErreur(error.message);
    } finally {
      setOccupe(false);
    }
  }

  async function valider(decision) {
    setErreur("");
    setResultatValidation(null);
    setSession(null);
    setOccupe(true);
    try {
      if (!demandeId.trim()) throw new Error("Renseignez l'identifiant de la demande.");
      if (!validateurJeton.trim()) {
        throw new Error(
          "Renseignez le JWT d'un second agent (obtenu via l'onglet biométrique)."
        );
      }
      const reponse = await fetch(
        `/auth/alternatif/${encodeURIComponent(demandeId.trim())}/valider`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${validateurJeton.trim()}`,
          },
          body: JSON.stringify({ decision }),
        }
      );
      const corps = await reponse.json();
      if (!reponse.ok) throw new Error(corps.detail || "Validation refusée.");
      setResultatValidation(corps);
    } catch (error) {
      setErreur(error.message);
    } finally {
      setOccupe(false);
    }
  }

  async function obtenirDefi() {
    setErreur("");
    setSession(null);
    setOccupe(true);
    try {
      if (!demandeurId.trim()) throw new Error("Renseignez l'agent demandeur.");
      const reponse = await fetch("/auth/defi", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ agent_id: demandeurId.trim() }),
      });
      const corps = await reponse.json();
      if (!reponse.ok) throw new Error(corps.detail || "Défi refusé.");
      setNonce(corps.nonce);
    } catch (error) {
      setErreur(error.message);
    } finally {
      setOccupe(false);
    }
  }

  async function finaliser() {
    setErreur("");
    setSession(null);
    setOccupe(true);
    try {
      if (!demandeurId.trim()) throw new Error("Renseignez l'agent demandeur.");
      if (!demandeId.trim()) throw new Error("Renseignez l'identifiant de la demande.");
      if (!nonce) throw new Error("Obtenez d'abord un défi.");
      if (!graine.trim()) throw new Error("Renseignez la graine Ed25519.");
      if (!motDePasse) throw new Error("Renseignez le mot de passe.");
      if (!codeTotp.trim()) throw new Error("Renseignez le code TOTP.");

      const signature = await signerNonce(nonce, graine);
      const formulaire = new FormData();
      formulaire.append("agent_id", demandeurId.trim());
      formulaire.append("demande_id", demandeId.trim());
      formulaire.append("nonce", nonce);
      formulaire.append("signature", signature);
      formulaire.append("mot_de_passe", motDePasse);
      formulaire.append("code_totp", codeTotp.trim());

      const reponse = await fetch("/auth/alternatif/verifier", {
        method: "POST",
        body: formulaire,
      });
      const corps = await reponse.json();
      if (!reponse.ok) throw new Error(corps.detail || "Accès alternatif refusé.");
      setSession({ ...corps, charge: decoderChargeJwt(corps.jeton) });
      setNonce("");
    } catch (error) {
      setErreur(error.message);
    } finally {
      setOccupe(false);
    }
  }

  return (
    <main>
      <header>
        <h1>Méthode alternative non biométrique (F8)</h1>
        <p className="hint">
          En cas d'incident du capteur, un second agent authentifié par biométrie
          valide la demande. L'agent demandeur prouve ensuite son identité par mot
          de passe (Argon2id) + code TOTP + signature du nonce, et reçoit une
          session courte limitée à la consultation.
        </p>
      </header>

      <section className="carte">
        <h2>1. Demande d'accès dégradé</h2>
        <label htmlFor="demandeurId">Agent demandeur (UUID)</label>
        <input
          id="demandeurId"
          value={demandeurId}
          onChange={(event) => setDemandeurId(event.target.value)}
          placeholder="ex. 6f1c…"
          autoComplete="off"
        />
        <label htmlFor="motif">Motif</label>
        <input
          id="motif"
          value={motif}
          onChange={(event) => setMotif(event.target.value)}
        />
        <button type="button" onClick={demander} disabled={occupe}>
          Créer la demande
        </button>
        {demande && (
          <p className="ok">
            Demande {demande.demande_id} — statut {demande.statut}
          </p>
        )}
      </section>

      <section className="carte">
        <h2>2. Validation par un second agent</h2>
        <p className="hint">
          Le second agent doit d'abord s'authentifier dans l'onglet biométrique ;
          son JWT est repris ici automatiquement.
        </p>
        <label htmlFor="validateurJeton">JWT du second agent</label>
        <textarea
          id="validateurJeton"
          rows={3}
          value={validateurJeton}
          onChange={(event) => setValidateurJeton(event.target.value)}
        />
        <label htmlFor="demandeId">Identifiant de la demande</label>
        <input
          id="demandeId"
          value={demandeId}
          onChange={(event) => setDemandeId(event.target.value)}
        />
        <div className="ligne">
          <button type="button" onClick={() => valider("APPROUVER")} disabled={occupe}>
            Approuver
          </button>
          <button
            type="button"
            className="secondaire"
            onClick={() => valider("REFUSER")}
            disabled={occupe}
          >
            Refuser
          </button>
        </div>
        {resultatValidation && (
          <p className="ok">
            Demande {resultatValidation.demande_id} —{" "}
            {resultatValidation.statut}
          </p>
        )}
      </section>

      <section className="carte">
        <h2>3. Preuve d'identité alternative</h2>
        <label htmlFor="graineAlt">Graine Ed25519 de l'agent demandeur</label>
        <textarea
          id="graineAlt"
          rows={2}
          value={graine}
          onChange={(event) => setGraine(event.target.value)}
        />
        <label htmlFor="motDePasse">Mot de passe</label>
        <input
          id="motDePasse"
          type="password"
          value={motDePasse}
          onChange={(event) => setMotDePasse(event.target.value)}
        />
        <label htmlFor="codeTotp">Code TOTP (6 chiffres)</label>
        <input
          id="codeTotp"
          inputMode="numeric"
          value={codeTotp}
          onChange={(event) => setCodeTotp(event.target.value)}
        />
        <div className="ligne">
          <button type="button" className="secondaire" onClick={obtenirDefi} disabled={occupe}>
            Obtenir un défi
          </button>
          <button type="button" onClick={finaliser} disabled={occupe || !nonce}>
            Ouvrir la session restreinte
          </button>
        </div>
      </section>

      <section className="carte">
        <h2>Résultat</h2>
        {erreur && <p className="ko">Erreur : {erreur}</p>}
        {!erreur && !session && <p className="hint">En attente…</p>}
        {session && (
          <div>
            <p className="ok">
              Session restreinte ouverte — portée {session.portee}.
            </p>
            <p className="ko">
              Consultation uniquement : dépôt, export et transfert interdits.
            </p>
            <p>
              Rôle : <strong>{session.role}</strong> — Pseudonyme :{" "}
              <strong>{session.pseudonyme}</strong>
            </p>
            <label>JWT restreint</label>
            <pre>{session.jeton}</pre>
            <label>Charge utile</label>
            <pre>{JSON.stringify(session.charge, null, 2)}</pre>
          </div>
        )}
      </section>

      <section className="carte">
        <h2>Démonstration</h2>
        <ol className="hint">
          <li>
            <code>docker compose exec backend python -m scripts.creer_agent_demo</code>{" "}
            affiche le mot de passe et le secret TOTP (URI otpauth).
          </li>
          <li>Ajouter le secret dans une application d'authentification.</li>
          <li>
            Se connecter une première fois en biométrie avec un second agent, puis
            revenir ici : son JWT est repris pour valider.
          </li>
          <li>
            Créer la demande, approuver, obtenir un défi, saisir mot de passe +
            code TOTP, puis ouvrir la session restreinte.
          </li>
        </ol>
      </section>
    </main>
  );
}
