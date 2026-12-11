import { useEffect, useState } from "react";

import { decoderChargeJwt, signerNonce } from "./crypto.js";
import {
  Alert,
  Badge,
  Button,
  Card,
  CopyButton,
  Field,
  Icon,
  Stepper,
} from "./Ui.jsx";

const ETAPES = ["Demande", "Validation", "Preuve", "Session"];

export default function ModeDegrade({ session, onSession }) {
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
  const [sessionDegradee, setSessionDegradee] = useState(null);
  const [erreur, setErreur] = useState("");
  const [occupe, setOccupe] = useState(false);

  useEffect(() => {
    if (session?.jeton) setValidateurJeton(session.jeton);
  }, [session]);

  const approuvee =
    resultatValidation?.statut === "APPROUVEE" ||
    demande?.statut === "APPROUVEE";
  const etape = sessionDegradee
    ? 3
    : approuvee
      ? 2
      : demande || resultatValidation
        ? 1
        : 0;

  async function demander() {
    setErreur("");
    setDemande(null);
    setResultatValidation(null);
    setSessionDegradee(null);
    setOccupe(true);
    try {
      if (!demandeurId.trim()) throw new Error("Renseignez l'agent.");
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
    setSessionDegradee(null);
    setOccupe(true);
    try {
      if (!demandeId.trim()) throw new Error("Renseignez la demande.");
      if (!validateurJeton.trim()) throw new Error("JWT du second agent requis.");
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
    setSessionDegradee(null);
    setOccupe(true);
    try {
      if (!demandeurId.trim()) throw new Error("Renseignez l'agent.");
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
    setSessionDegradee(null);
    setOccupe(true);
    try {
      if (!demandeurId.trim()) throw new Error("Renseignez l'agent.");
      if (!demandeId.trim()) throw new Error("Renseignez la demande.");
      if (!nonce) throw new Error("Obtenez d'abord un défi.");
      if (!graine.trim()) throw new Error("Graine Ed25519 requise.");
      if (!motDePasse) throw new Error("Mot de passe requis.");
      if (!codeTotp.trim()) throw new Error("Code TOTP requis.");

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
      if (!reponse.ok) throw new Error(corps.detail || "Accès refusé.");
      const sessionLimitee = { ...corps, charge: decoderChargeJwt(corps.jeton) };
      setSessionDegradee(sessionLimitee);
      onSession?.(sessionLimitee);
      setNonce("");
    } catch (error) {
      setErreur(error.message);
    } finally {
      setOccupe(false);
    }
  }

  return (
    <>
      <div className="page-head">
        <h1 className="page-title">Mode dégradé</h1>
        <Badge tone="warning">F8</Badge>
      </div>

      <div className="stack narrow">
        <Stepper steps={ETAPES} current={etape} />
        {erreur && <Alert tone="danger">{erreur}</Alert>}

        <Card
          title="Demande"
          icon="alert"
          actions={<Badge tone={demande ? "info" : "neutral"}>{demande ? demande.statut : "À créer"}</Badge>}
        >
          <div className="capture-grid">
            <Field label="Agent (UUID)" htmlFor="demandeurId">
              <input
                id="demandeurId"
                value={demandeurId}
                onChange={(event) => setDemandeurId(event.target.value)}
                placeholder="6f1c2a…"
                autoComplete="off"
              />
            </Field>
            <Field label="Motif" htmlFor="motif">
              <input
                id="motif"
                value={motif}
                onChange={(event) => setMotif(event.target.value)}
              />
            </Field>
          </div>
          <div className="row-between">
            <Button icon="alert" onClick={demander} disabled={occupe}>
              Créer
            </Button>
            {demande && (
              <span className="row">
                <code className="mono">{demande.demande_id}</code>
                <CopyButton value={demande.demande_id} />
              </span>
            )}
          </div>
        </Card>

        <Card
          title="Validation"
          icon="user"
          actions={
            <Badge
              tone={
                resultatValidation
                  ? resultatValidation.statut === "APPROUVEE"
                    ? "success"
                    : "danger"
                  : "neutral"
              }
            >
              {resultatValidation ? resultatValidation.statut : "En attente"}
            </Badge>
          }
        >
          <Field
            label="JWT du second agent"
            htmlFor="validateurJeton"
            hint="Depuis l'onglet Biométrie."
          >
            <textarea
              id="validateurJeton"
              rows={2}
              value={validateurJeton}
              onChange={(event) => setValidateurJeton(event.target.value)}
              placeholder="eyJhbGciOi…"
            />
          </Field>
          <Field label="Demande" htmlFor="demandeId">
            <input
              id="demandeId"
              value={demandeId}
              onChange={(event) => setDemandeId(event.target.value)}
            />
          </Field>
          <div className="row">
            <Button
              variant="success"
              icon="check"
              onClick={() => valider("APPROUVER")}
              disabled={occupe}
            >
              Approuver
            </Button>
            <Button
              variant="secondary"
              onClick={() => valider("REFUSER")}
              disabled={occupe}
            >
              Refuser
            </Button>
          </div>
        </Card>

        <Card
          title="Preuve"
          icon="key"
          actions={
            <Badge tone={approuvee ? "success" : "warning"}>
              {approuvee ? "Approuvée" : "Validation requise"}
            </Badge>
          }
        >
          <Field label="Graine Ed25519" htmlFor="graineAlt">
            <textarea
              id="graineAlt"
              rows={2}
              value={graine}
              onChange={(event) => setGraine(event.target.value)}
              placeholder="base64 URL-safe"
            />
          </Field>
          <div className="capture-grid">
            <Field label="Mot de passe" htmlFor="motDePasse">
              <input
                id="motDePasse"
                type="password"
                value={motDePasse}
                onChange={(event) => setMotDePasse(event.target.value)}
              />
            </Field>
            <Field label="Code TOTP" htmlFor="codeTotp">
              <input
                id="codeTotp"
                inputMode="numeric"
                autoComplete="one-time-code"
                value={codeTotp}
                onChange={(event) => setCodeTotp(event.target.value)}
              />
            </Field>
          </div>
          <div className="row">
            <Button
              variant="secondary"
              icon="refresh"
              onClick={obtenirDefi}
              disabled={occupe}
            >
              Défi
            </Button>
            <Button icon="lock" onClick={finaliser} disabled={occupe || !nonce}>
              Ouvrir la session
            </Button>
          </div>
        </Card>

        <Card
          title="Session restreinte"
          icon="lock"
          actions={
            <Badge tone={sessionDegradee ? "warning" : "neutral"}>
              {sessionDegradee ? "Restreinte" : "Aucune"}
            </Badge>
          }
        >
          {sessionDegradee ? (
            <div className="result">
              <div className="session-banner">
                <Icon name="alert" size={18} />
                <div>
                  <strong>Consultation uniquement</strong>
                  Dépôt, export et transfert interdits.
                </div>
              </div>
              <dl className="kv">
                <dt>Rôle</dt>
                <dd>{sessionDegradee.role}</dd>
                <dt>Agent</dt>
                <dd>{sessionDegradee.pseudonyme}</dd>
                <dt>Validité</dt>
                <dd>{sessionDegradee.expire_dans} s</dd>
              </dl>
              <div className="row-between">
                <span className="muted">JWT</span>
                <CopyButton value={sessionDegradee.jeton} />
              </div>
              <pre className="jwt">{sessionDegradee.jeton}</pre>
            </div>
          ) : (
            <p className="muted">Aucune session restreinte.</p>
          )}
        </Card>
      </div>
    </>
  );
}
