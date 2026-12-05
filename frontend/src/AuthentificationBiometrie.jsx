import { useEffect, useRef, useState } from "react";

import { decoderChargeJwt, signerCaptures } from "./crypto.js";

const MESSAGE_GENERIQUE =
  "Le visage est comparé par InsightFace/ArcFace et l'empreinte par OpenCV (Gabor + ORB). Pour un résultat déterministe, réutilisez les mêmes fichiers qu'à l'enrôlement.";

export default function AuthentificationBiometrie({ onJeton }) {
  const [agentId, setAgentId] = useState("");
  const [graine, setGraine] = useState("");
  const [nonce, setNonce] = useState("");
  const [defiEtat, setDefiEtat] = useState("");
  const [visage, setVisage] = useState(null);
  const [empreinte, setEmpreinte] = useState(null);
  const [cameraActive, setCameraActive] = useState(false);
  const [occupe, setOccupe] = useState(false);
  const [erreur, setErreur] = useState("");
  const [resultat, setResultat] = useState(null);

  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const fluxRef = useRef(null);

  useEffect(() => {
    return () => {
      fluxRef.current?.getTracks().forEach((piste) => piste.stop());
    };
  }, []);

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
      setDefiEtat("Nonce reçu, valable 60 secondes.");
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
      const flux = await navigator.mediaDevices.getUserMedia({ video: true });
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
    if (!video || !canvas) return;
    canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob((blob) => {
      if (blob) {
        setVisage(new File([blob], "visage.png", { type: "image/png" }));
      }
    }, "image/png");
  }

  async function authentifier() {
    setErreur("");
    setResultat(null);
    setOccupe(true);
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

      const reponse = await fetch("/auth/verifier", {
        method: "POST",
        body: formulaire,
      });
      const corps = await reponse.json();
      if (!reponse.ok) throw new Error(corps.detail || "Authentification refusée.");

      setResultat({
        role: corps.role,
        pseudonyme: corps.pseudonyme,
        jeton: corps.jeton,
        charge: decoderChargeJwt(corps.jeton),
      });
      onJeton?.(corps.jeton);
      setNonce("");
      setDefiEtat("");
    } catch (error) {
      setErreur(error.message);
    } finally {
      setOccupe(false);
    }
  }

  return (
    <main>
      <header>
        <h1>Authentification biométrique (F2)</h1>
        <p className="hint">
          Défi-réponse : le serveur émet un nonce à usage unique, le navigateur
          signe <code>nonce | SHA-256(visage) | SHA-256(empreinte)</code> avec la
          clé Ed25519 de l'agent. Les scores sont fusionnés puis un JWT court est
          émis.
        </p>
      </header>

      <section className="carte">
        <h2>Agent</h2>
        <label htmlFor="agentId">Identifiant de l'agent (UUID)</label>
        <input
          id="agentId"
          value={agentId}
          onChange={(event) => setAgentId(event.target.value)}
          placeholder="ex. 6f1c…"
          autoComplete="off"
        />

        <label htmlFor="graine">Graine privée Ed25519 (base64 URL-safe)</label>
        <textarea
          id="graine"
          rows={2}
          value={graine}
          onChange={(event) => setGraine(event.target.value)}
          placeholder="imprimée par scripts/creer_agent_demo.py"
        />

        <button type="button" onClick={obtenirDefi} disabled={occupe}>
          1. Obtenir un défi
        </button>
        <span className="hint"> {defiEtat}</span>
      </section>

      <section className="carte">
        <h2>Captures</h2>
        <div className="grille">
          <div>
            <label>Visage (caméra)</label>
            <video ref={videoRef} className="apercu" autoPlay playsInline muted />
            <canvas ref={canvasRef} width={256} height={256} hidden />
            <div className="ligne">
              <button type="button" className="secondaire" onClick={activerCamera}>
                Activer la caméra
              </button>
              <button type="button" onClick={capturerVisage} disabled={!cameraActive}>
                Capturer
              </button>
            </div>
            <label htmlFor="visageFichier">ou fichier visage</label>
            <input
              id="visageFichier"
              type="file"
              accept="image/*"
              onChange={(event) => setVisage(event.target.files?.[0] || null)}
            />
            <p className="hint">
              {visage ? `Visage prêt : ${visage.name}` : "Aucune capture"}
            </p>
          </div>

          <div>
            <label htmlFor="empreinteFichier">Empreinte (image)</label>
            <input
              id="empreinteFichier"
              type="file"
              accept="image/*"
              onChange={(event) => setEmpreinte(event.target.files?.[0] || null)}
            />
            <p className="hint">
              {empreinte
                ? `Empreinte prête : ${empreinte.name}`
                : "Aucun fichier"}
            </p>
          </div>
        </div>

        <button type="button" onClick={authentifier} disabled={occupe || !nonce}>
          2. S'authentifier
        </button>
      </section>

      <section className="carte">
        <h2>Résultat</h2>
        {erreur && <p className="ko">Erreur : {erreur}</p>}
        {!erreur && !resultat && <p className="hint">En attente…</p>}
        {resultat && (
          <div>
            <p className="ok">Authentification réussie.</p>
            <p>
              Rôle : <strong>{resultat.role}</strong> — Pseudonyme :{" "}
              <strong>{resultat.pseudonyme}</strong>
            </p>
            <label>JWT</label>
            <pre>{resultat.jeton}</pre>
            <label>Charge utile</label>
            <pre>{JSON.stringify(resultat.charge, null, 2)}</pre>
          </div>
        )}
      </section>

      <section className="carte">
        <h2>Démonstration rapide</h2>
        <ol className="hint">
          <li>
            Dans le conteneur :{" "}
            <code>docker compose exec backend python -m scripts.creer_agent_demo</code>
          </li>
          <li>Copier l'agent_id, la graine et les identifiants alternatifs imprimés.</li>
          <li>
            Télécharger et réutiliser les images démo :{" "}
            <a href="/demo/visage.png" download>
              visage.png
            </a>{" "}
            ·{" "}
            <a href="/demo/empreinte.png" download>
              empreinte.png
            </a>
          </li>
          <li>Obtenir un défi, choisir ces deux fichiers, puis s'authentifier.</li>
        </ol>
        <p className="hint">
          Images réelles : LFW (visage) et SOCOFing (empreinte), voir
          frontend/DATASETS.md.
        </p>
        <p className="hint">{MESSAGE_GENERIQUE}</p>
      </section>
    </main>
  );
}
