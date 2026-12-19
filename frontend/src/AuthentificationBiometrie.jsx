import { useEffect, useRef, useState } from "react";

import { signerCaptures } from "./crypto.js";

const DEMO_ENABLED = import.meta.env.DEV || import.meta.env.VITE_DEMO_ENABLED === "true";
import { etatApresEchecVerification } from "./verificationPolicy.js";
import {
  Alert,
  Badge,
  Button,
  Card,
  Field,
  Help,
  Icon,
  IconLink,
  PageHeader,
} from "./Ui.jsx";

export default function AuthentificationBiometrie({ session, onSession }) {
  const [agentId, setAgentId] = useState("");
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

      const visageOctets = new Uint8Array(await visage.arrayBuffer());
      const empreinteOctets = new Uint8Array(await empreinte.arrayBuffer());
      const signature = await signerCaptures(
        nonce,
        visageOctets,
        empreinteOctets,
        agentId.trim()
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
        active: true,
        role: corps.role,
        pseudonyme: corps.pseudonyme,
        agentId: corps.agent_id,
        portee: corps.portee,
        expireDans: corps.expire_dans,
        expireA: corps.expire_a,
        charge: {
          sub: corps.agent_id,
          role: corps.role,
          portee: corps.portee,
          exp: Math.floor(new Date(corps.expire_a).getTime() / 1000),
        },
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
        subtitle="Connectez-vous avec votre identifiant agent, la clé locale non-exportable et vos captures."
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

            {DEMO_ENABLED && (
              <details className="details">
                <summary>Captures de démonstration (jeu de recherche)</summary>
                <div className="row demo-links">
                  <IconLink href="/demo/visage.png" download>visage.png</IconLink>
                  <IconLink href="/demo/empreinte.png" download>empreinte.png</IconLink>
                </div>
                <p className="field-hint">Données publiques de démonstration uniquement; ne pas les associer à un compte réel.</p>
              </details>
            )}
          </Card>
        </div>

        <div className="stack">
          <Card
            title="Session"
            icon="lock"
            actions={
              session?.active ? (
                <Badge tone="success">Active</Badge>
              ) : (
                <Badge tone="neutral">Aucune</Badge>
              )
            }
          >
            {session?.active ? (
              <div className="result">
                <dl className="kv">
                  <dt>Rôle</dt>
                  <dd>{session.role}</dd>
                  <dt>Agent</dt>
                  <dd>{session.pseudonyme}</dd>
                  <dt>Portée</dt>
                  <dd>{session.portee}</dd>
                  <dt>Expire à</dt>
                  <dd>{new Date(session.expireA).toLocaleTimeString()}</dd>
                </dl>
                <Alert tone="info">Le jeton de session est conservé dans un cookie HttpOnly et n’est pas affiché ni copiable depuis la page.</Alert>
              </div>
            ) : (
              <p className="muted">Aucune session active.</p>
            )}
          </Card>

          <Help title="À propos de la connexion">
            <p>
              Le défi et les empreintes des captures sont signés localement avec la clé non-exportable de ce navigateur.
            </p>
            <p>
              Les captures ne sont pas sauvegardées par l’application; la clé reste dans IndexedDB du profil navigateur. Elle n’est pas synchronisée ni récupérable par le serveur.
            </p>
          </Help>
        </div>
      </div>
    </div>
  );
}
