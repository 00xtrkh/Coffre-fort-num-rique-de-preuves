import { useEffect, useRef, useState } from "react";

import { decoderChargeJwt, signerCaptures } from "./crypto.js";
import {
  Alert,
  Badge,
  Button,
  Card,
  CopyButton,
  Field,
  Icon,
  IconLink,
} from "./Ui.jsx";

export default function AuthentificationBiometrie({ onSession }) {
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
  const [resultat, setResultat] = useState(null);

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
    setResultat(null);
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
    setResultat(null);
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

      const session = {
        role: corps.role,
        pseudonyme: corps.pseudonyme,
        jeton: corps.jeton,
        expireDans: corps.expire_dans,
        charge: decoderChargeJwt(corps.jeton),
      };
      setResultat(session);
      onSession?.(session);
      setNonce("");
      setDefiEtat("");
    } catch (error) {
      if (requeteEnvoyee) {
        // Le nonce est consommé dès qu'une requête est parvenue au serveur.
        setNonce("");
        setDefiEtat("");
        setErreur(`${error.message} — obtenez un nouveau défi pour réessayer.`);
      } else {
        setErreur(error.message);
      }
    } finally {
      setOccupe(false);
    }
  }

  return (
    <>
      <div className="page-head">
        <h1 className="page-title">Authentification</h1>
        <Badge tone="info">F2</Badge>
      </div>

      <div className="stack narrow">
        <Card title="Agent" icon="user">
            <Field label="Identifiant (UUID)" htmlFor="agentId">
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
                  onChange={(event) => {
                    const fichier = event.target.files?.[0];
                    if (fichier) majVisage(fichier);
                  }}
                />
                <p className="field-hint">
                  Visage net et lumineux, assez proche de la caméra.
                </p>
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
                  onChange={(event) =>
                    setEmpreinte(event.target.files?.[0] || null)
                  }
                />
                <p className="field-hint">
                  Image nette et contrastée (même doigt qu'à l'enrôlement).
                </p>
              </div>
            </div>

            {erreur && <Alert tone="danger">{erreur}</Alert>}

            <Button icon="shield" onClick={authentifier} disabled={occupe || !nonce}>
              Vérifier
            </Button>

            <div className="row">
              <span className="muted">Démo :</span>
              <IconLink href="/demo/visage.png" download>
                visage
              </IconLink>
              <IconLink href="/demo/empreinte.png" download>
                empreinte
              </IconLink>
            </div>
          </Card>

          <Card
            title="Session"
            icon="lock"
            actions={
              resultat ? (
                <Badge tone="success">Active</Badge>
              ) : (
                <Badge tone="neutral">Aucune</Badge>
              )
            }
          >
            {resultat ? (
              <div className="result">
                <dl className="kv">
                  <dt>Rôle</dt>
                  <dd>{resultat.role}</dd>
                  <dt>Agent</dt>
                  <dd>{resultat.pseudonyme}</dd>
                  <dt>Validité</dt>
                  <dd>{resultat.expireDans} s</dd>
                </dl>
                <div className="row-between">
                  <span className="muted">JWT</span>
                  <CopyButton value={resultat.jeton} />
                </div>
                <pre className="jwt">{resultat.jeton}</pre>
                <details className="details">
                  <summary>Charge utile</summary>
                  <pre className="claims">
                    {JSON.stringify(resultat.charge, null, 2)}
                  </pre>
                </details>
              </div>
            ) : (
              <p className="muted">Aucune session active.</p>
            )}
          </Card>
      </div>
    </>
  );
}
