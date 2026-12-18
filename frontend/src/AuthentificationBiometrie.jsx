import { useEffect, useRef, useState } from "react";

import { decoderChargeJwt, signerCaptures } from "./crypto.js";
import { etatApresEchecVerification } from "./verificationPolicy.js";
import {
  Alert,
  Badge,
  Button,
  Card,
  CopyButton,
  Field,
  Help,
  Icon,
  IconLink,
  PageHeader,
} from "./Ui.jsx";

export default function AuthentificationBiometrie({ session, onSession }) {
  const [agentId, setAgentId] = useState("");
  const [graine, setGraine] = useState("");
  const [nonce, setNonce] = useState("");
  const [defiEtat, setDefiEtat] = useState("");
  const [visage, setVisage] = useState(null);
  const [apercuVisage, setApercuVisage] = useState("");
  const [empreinte, setEmpreinte] = useState(null);
  const [cameraActive, setCameraActive] = useState(false);
  const [occupe, setOccupe] = useState(false);
  const [erreur, setErreur] = useState("");

  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const fluxRef = useRef(null);
  const apercuRef = useRef("");

  useEffect(() => {
    return () => {
      fluxRef.current?.getTracks().forEach((piste) => piste.stop());
      if (apercuRef.current) URL.revokeObjectURL(apercuRef.current);
    };
  }, []);

  function majVisage(fichier) {
    setVisage(fichier);
    if (apercuRef.current) URL.revokeObjectURL(apercuRef.current);
    const url = URL.createObjectURL(fichier);
    apercuRef.current = url;
    setApercuVisage(url);
  }

  async function obtenirDefi() {
    setErreur("");
    setDefiEtat("…");
    setOccupe(true);
    try {
      if (!agentId.trim()) throw new Error("Renseignez l'identifiant de l'agent.");
      const reponse = await fetch("/auth/defi", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ agent_id: agentId.trim() }),
      });
      const corps = await reponse.json();
      if (!reponse.ok) throw new Error(corps.detail || "Défi refusé.");
      setNonce(corps.nonce);
      setDefiEtat("Défi reçu · 60 s");
    } catch (error) {
      setDefiEtat("");
      setNonce("");
      setErreur(error.message);
    } finally {
      setOccupe(false);
    }
  }

  async function activerCamera() {
    setErreur("");
    try {
      const flux = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 1280 }, height: { ideal: 720 } },
      });
      fluxRef.current = flux;
      if (videoRef.current) {
        videoRef.current.srcObject = flux;
        await videoRef.current.play();
      }
      setCameraActive(true);
    } catch (error) {
      setErreur("Caméra indisponible : " + error.message);
    }
  }

  function capturerVisage() {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas || !video.videoWidth || !video.videoHeight) return;
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob((blob) => {
      if (blob) {
        majVisage(new File([blob], "visage.png", { type: "image/png" }));
      }
    }, "image/png");
  }

  async function authentifier() {
    setErreur("");
    setOccupe(true);
    let requeteEnvoyee = false;
    try {
      if (!nonce) throw new Error("Obtenez d'abord un défi.");
      if (!visage) throw new Error("Fournissez une capture du visage.");
      if (!empreinte) throw new Error("Fournissez une image d'empreinte.");
      if (!graine.trim()) throw new Error("Renseignez la graine Ed25519.");

      const visageOctets = new Uint8Array(await visage.arrayBuffer());
      const empreinteOctets = new Uint8Array(await empreinte.arrayBuffer());
      const signature = await signerCaptures(
        nonce,
        visageOctets,
        empreinteOctets,
        graine
      );

      const formulaire = new FormData();
      formulaire.append("agent_id", agentId.trim());
      formulaire.append("nonce", nonce);
      formulaire.append("signature", signature);
      formulaire.append("visage", visage);
      formulaire.append("empreinte", empreinte);

      requeteEnvoyee = true;
      const reponse = await fetch("/auth/verifier", {
        method: "POST",
        body: formulaire,
      });
      const corps = await reponse.json();
      if (!reponse.ok) throw new Error(corps.detail || "Authentification refusée.");

      const nouvelleSession = {
        role: corps.role,
        pseudonyme: corps.pseudonyme,
        jeton: corps.jeton,
        expireDans: corps.expire_dans,
        charge: decoderChargeJwt(corps.jeton),
      };
      onSession?.(nouvelleSession);
      setNonce("");
      setDefiEtat("");
    } catch (error) {
      const etat = etatApresEchecVerification({
        message: error.message,
        requeteEnvoyee,
      });
      if (etat.effacerDefi) {
        // Le nonce est consommé dès qu'une requête est parvenue au serveur.
        setNonce("");
        setDefiEtat("");
      }
      setErreur(etat.erreur);
    } finally {
      setOccupe(false);
    }
  }

  return (
    <div className="stack">
      <PageHeader
        title="Authentification"
        subtitle="Connectez-vous avec votre identifiant agent, votre graine et vos captures."
      />

      <div className="grid-auth">
        <div className="stack">
          <Card title="Identité" icon="user">
            <Field label="Identifiant agent" htmlFor="agentId">
              <input
                id="agentId"
                value={agentId}
                onChange={(event) => setAgentId(event.target.value)}
                placeholder="6f1c2a…"
                autoComplete="off"
              />
            </Field>

            <Field label="Graine Ed25519" htmlFor="graine">
              <textarea
                id="graine"
                rows={2}
                value={graine}
                onChange={(event) => setGraine(event.target.value)}
                placeholder="base64 URL-safe"
              />
            </Field>

            <div className="row-between">
              <Button
                variant="secondary"
                icon="refresh"
                onClick={obtenirDefi}
                disabled={occupe}
              >
                Défi
              </Button>
              {defiEtat && (
                <Badge tone={nonce ? "success" : "neutral"}>{defiEtat}</Badge>
              )}
            </div>
          </Card>

          <Card title="Captures" icon="scan">
            <div className="capture-grid">
              <div className={`capture-tile ${visage ? "fourni" : ""}`}>
                <label>Visage</label>
                <div className="capture-preview">
                  <video ref={videoRef} autoPlay playsInline muted hidden={!cameraActive} />
                  {!cameraActive && apercuVisage && (
                    <img src={apercuVisage} alt="Visage" />
                  )}
                  {!cameraActive && !apercuVisage && (
                    <div className="placeholder">
                      <Icon name="scan" size={26} />
                    </div>
                  )}
                </div>
                <canvas ref={canvasRef} hidden />
                <div className="row">
                  <Button variant="secondary" size="sm" onClick={activerCamera}>
                    Caméra
                  </Button>
                  <Button size="sm" onClick={capturerVisage} disabled={!cameraActive}>
                    Capturer
                  </Button>
                </div>
                <input
                  type="file"
                  accept="image/*"
                  aria-label="Importer une capture du visage"
                  onChange={(event) => {
                    const fichier = event.target.files?.[0];
                    if (fichier) majVisage(fichier);
                  }}
                />
                <p className="field-hint">Visage de face, bien éclairé.</p>
              </div>

              <div className={`capture-tile ${empreinte ? "fourni" : ""}`}>
                <label>Empreinte</label>
                <div className="capture-preview">
                  <div className="placeholder">
                    <Icon name="fingerprint" size={30} />
                  </div>
                </div>
                <input
                  type="file"
                  accept="image/*"
                  aria-label="Importer une image d’empreinte"
                  onChange={(event) =>
                    setEmpreinte(event.target.files?.[0] || null)
                  }
                />
                <p className="field-hint">Image nette et contrastée.</p>
              </div>
            </div>

            {erreur && <Alert tone="danger">{erreur}</Alert>}

            <Button icon="shield" onClick={authentifier} disabled={occupe || !nonce}>
              Vérifier
            </Button>

            <details className="details">
              <summary>Captures de démonstration</summary>
              <div className="row demo-links">
                <IconLink href="/demo/visage.png" download>
                  visage.png
                </IconLink>
                <IconLink href="/demo/empreinte.png" download>
                  empreinte.png
                </IconLink>
              </div>
            </details>
          </Card>
        </div>

        <div className="stack">
          <Card
            title="Session"
            icon="lock"
            actions={
              session?.jeton ? (
                <Badge tone="success">Active</Badge>
              ) : (
                <Badge tone="neutral">Aucune</Badge>
              )
            }
          >
            {session?.jeton ? (
              <div className="result">
                <dl className="kv">
                  <dt>Rôle</dt>
                  <dd>{session.role}</dd>
                  <dt>Agent</dt>
                  <dd>{session.pseudonyme}</dd>
                  <dt>Validité</dt>
                  <dd>{session.expireDans} s</dd>
                </dl>
                <details className="details">
                  <summary>Jeton et charge utile</summary>
                  <div className="row-between details-row">
                    <span className="muted">JWT</span>
                    <CopyButton value={session.jeton} />
                  </div>
                  <pre className="jwt">{session.jeton}</pre>
                  <pre className="claims">
                    {JSON.stringify(session.charge, null, 2)}
                  </pre>
                </details>
              </div>
            ) : (
              <p className="muted">Aucune session active.</p>
            )}
          </Card>

          <Help title="À propos de la connexion">
            <p>
              Le défi est signé localement avec votre graine Ed25519, puis
              vérifié avec vos captures.
            </p>
            <p>
              La graine et les images ne sont pas enregistrées par le navigateur.
            </p>
          </Help>
        </div>
      </div>
    </div>
  );
}
