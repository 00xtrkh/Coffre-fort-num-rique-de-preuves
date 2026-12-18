import { useCallback, useEffect, useRef, useState } from "react";

import { agentsApi } from "./agentsApi.js";
import { peutAdministrerAgents } from "./sessionPolicy.js";
import { Alert, Badge, Button, Card, CopyButton, Field, Icon } from "./Ui.jsx";

// F1 : enrôlement d'un agent ; F7 : suspension, réactivation, révocation (Nissrin).

const ROLES = ["DEPOSANT", "ENQUETEUR", "AUDITEUR", "ADMINISTRATEUR"];
const MAX_CAPTURES = 3;

const TONS_STATUT = {
  ACTIF: "success",
  EN_ENROLEMENT: "info",
  SUSPENDU: "warning",
  REVOQUE: "danger",
};

export default function Enrolement({ session }) {
  const [pseudonyme, setPseudonyme] = useState("");
  const [role, setRole] = useState("ENQUETEUR");
  const [dateFin, setDateFin] = useState("");
  const [visages, setVisages] = useState([]);
  const [empreintes, setEmpreintes] = useState([]);
  const [clePublique, setClePublique] = useState("");
  const [cameraActive, setCameraActive] = useState(false);
  const [occupe, setOccupe] = useState(false);
  const [erreur, setErreur] = useState("");
  const [resultat, setResultat] = useState(null);
  const [agents, setAgents] = useState([]);
  const [aConfirmer, setAConfirmer] = useState(null);
  const [messageStatut, setMessageStatut] = useState(null);

  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const fluxRef = useRef(null);

  const estAdmin = peutAdministrerAgents(session);

  const chargerAgents = useCallback(async () => {
    if (!estAdmin) return;
    try {
      setAgents(await agentsApi.lister(session));
    } catch (error) {
      setErreur(error.message);
    }
  }, [estAdmin, session]);

  useEffect(() => {
    chargerAgents();
  }, [chargerAgents]);

  useEffect(() => () => fluxRef.current?.getTracks().forEach((p) => p.stop()), []);

  function ajouter(liste, setListe, fichiers) {
    const nouveaux = [...liste, ...fichiers].slice(0, MAX_CAPTURES);
    setListe(nouveaux);
  }

  async function activerCamera() {
    setErreur("");
    try {
      const flux = await navigator.mediaDevices.getUserMedia({ video: true });
      fluxRef.current = flux;
      videoRef.current.srcObject = flux;
      await videoRef.current.play();
      setCameraActive(true);
    } catch (error) {
      setErreur("Caméra indisponible : " + error.message);
    }
  }

  function capturerVisage() {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob((blob) => {
      if (blob) {
        const nom = `visage-${visages.length + 1}.png`;
        ajouter(visages, setVisages, [new File([blob], nom, { type: "image/png" })]);
      }
    }, "image/png");
  }

  async function importerClePublique(fichier) {
    setErreur("");
    if (!fichier) return;
    try {
      setClePublique((await fichier.text()).trim());
    } catch (error) {
      setErreur("Lecture de la clé publique impossible : " + error.message);
    }
  }

  function reinitialiser() {
    setPseudonyme("");
    setDateFin("");
    setVisages([]);
    setEmpreintes([]);
    setClePublique("");
  }

  async function enroler() {
    setErreur("");
    setResultat(null);
    setOccupe(true);
    try {
      if (!pseudonyme.trim()) throw new Error("Renseignez un pseudonyme.");
      if (visages.length === 0) throw new Error("Ajoutez au moins une capture du visage.");
      if (empreintes.length === 0) throw new Error("Ajoutez au moins une image d'empreinte.");
      if (!clePublique.trim()) {
        throw new Error("Collez la clé publique Ed25519 fournie par l'agent.");
      }

      const agent = await agentsApi.enroler(session, {
        pseudonyme: pseudonyme.trim(),
        role,
        dateFin,
        clePublique: clePublique.trim(),
        visages,
        empreintes,
      });
      setResultat(agent);
      reinitialiser();
      chargerAgents();
    } catch (error) {
      setErreur(error.message);
    } finally {
      setOccupe(false);
    }
  }

  async function changerStatut(agent, action) {
    setErreur("");
    setMessageStatut(null);
    setOccupe(true);
    try {
      const reponse = await agentsApi[action](session, agent.id);
      let texte = `${agent.pseudonyme} : ${reponse.statut}.`;
      if (action === "revoquer") {
        const nombre = reponse.preuves_a_reaffecter?.length || 0;
        texte +=
          nombre > 0
            ? ` ${nombre} preuve(s) détenue(s) à réaffecter par un transfert (F5).`
            : " Aucune preuve détenue.";
      }
      setMessageStatut({ ton: action === "reactiver" ? "success" : "warning", texte });
      setAConfirmer(null);
      chargerAgents();
    } catch (error) {
      setErreur(error.message);
    } finally {
      setOccupe(false);
    }
  }

  function actionsAgent(agent) {
    if (agent.id === session?.charge?.sub) {
      return <span className="muted">Vous</span>;
    }
    if (agent.statut === "REVOQUE") {
      return <span className="muted">Définitif</span>;
    }
    if (aConfirmer === agent.id) {
      return (
        <div className="row">
          <Button size="sm" variant="danger" onClick={() => changerStatut(agent, "revoquer")} disabled={occupe}>
            Confirmer la révocation
          </Button>
          <Button size="sm" variant="secondary" onClick={() => setAConfirmer(null)}>
            Annuler
          </Button>
        </div>
      );
    }
    return (
      <div className="row">
        {agent.statut === "ACTIF" && (
          <Button size="sm" variant="secondary" onClick={() => changerStatut(agent, "suspendre")} disabled={occupe}>
            Suspendre
          </Button>
        )}
        {agent.statut === "SUSPENDU" && (
          <Button size="sm" variant="secondary" onClick={() => changerStatut(agent, "reactiver")} disabled={occupe}>
            Réactiver
          </Button>
        )}
        <Button size="sm" variant="danger" onClick={() => setAConfirmer(agent.id)} disabled={occupe}>
          Révoquer
        </Button>
      </div>
    );
  }

  if (!estAdmin) {
    return (
      <>
        <div className="page-head">
          <h1 className="page-title">Enrôlement</h1>
          <Badge tone="info">F1</Badge>
        </div>
        <div className="stack narrow">
          <Alert tone="warning" title="Accès réservé">
            Authentifiez-vous (onglet Biométrie) avec un compte ADMINISTRATEUR
            de portée complète pour enrôler un agent.
          </Alert>
        </div>
      </>
    );
  }

  return (
    <>
      <div className="page-head">
        <h1 className="page-title">Enrôlement</h1>
        <Badge tone="info">F1</Badge>
      </div>

      <div className="stack narrow">
        <Card title="Nouvel agent" icon="user">
          <Field label="Pseudonyme" htmlFor="pseudonyme" hint="Jamais le nom réel (pseudonymisation).">
            <input
              id="pseudonyme"
              value={pseudonyme}
              onChange={(event) => setPseudonyme(event.target.value)}
              placeholder="enqueteur-07"
              autoComplete="off"
            />
          </Field>
          <Field label="Rôle" htmlFor="role">
            <select id="role" value={role} onChange={(event) => setRole(event.target.value)}>
              {ROLES.map((nom) => (
                <option key={nom} value={nom}>
                  {nom}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Fin d'habilitation (facultatif)" htmlFor="dateFin">
            <input
              id="dateFin"
              type="date"
              value={dateFin}
              onChange={(event) => setDateFin(event.target.value)}
            />
          </Field>
        </Card>

        <Card title={`Captures (1 à ${MAX_CAPTURES} par modalité)`} icon="scan">
          <div className="capture-grid">
            <div className={`capture-tile ${visages.length ? "fourni" : ""}`}>
              <label>Visage · {visages.length}/{MAX_CAPTURES}</label>
              <div className="capture-preview">
                <video ref={videoRef} autoPlay playsInline muted hidden={!cameraActive} />
                {!cameraActive && (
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
                <Button
                  size="sm"
                  onClick={capturerVisage}
                  disabled={!cameraActive || visages.length >= MAX_CAPTURES}
                >
                  Capturer
                </Button>
              </div>
              <input
                type="file"
                accept="image/*"
                multiple
                onChange={(event) => ajouter(visages, setVisages, [...event.target.files])}
              />
            </div>

            <div className={`capture-tile ${empreintes.length ? "fourni" : ""}`}>
              <label>Empreinte · {empreintes.length}/{MAX_CAPTURES}</label>
              <div className="capture-preview">
                <div className="placeholder">
                  <Icon name="fingerprint" size={30} />
                </div>
              </div>
              <input
                type="file"
                accept="image/*"
                multiple
                onChange={(event) => ajouter(empreintes, setEmpreintes, [...event.target.files])}
              />
            </div>
          </div>
          {(visages.length > 0 || empreintes.length > 0) && (
            <Button
              variant="secondary"
              size="sm"
              icon="refresh"
              onClick={() => {
                setVisages([]);
                setEmpreintes([]);
              }}
            >
              Effacer les captures
            </Button>
          )}
          <p className="muted">
            Les images sont envoyées une seule fois : le serveur n'en garde que les
            gabarits chiffrés.
          </p>
        </Card>

        <Card title="Clé publique de l'agent" icon="key">
          <Field
            label="Clé publique Ed25519"
            htmlFor="clePublique"
            hint="Générée par l'agent dans l'onglet « Portail agent » sur son propre poste. Seule cette clé publique est transmise à l'administrateur."
          >
            <textarea
              id="clePublique"
              rows={2}
              value={clePublique}
              onChange={(event) => setClePublique(event.target.value)}
              placeholder="base64 URL-safe (32 octets)"
              className="mono"
            />
          </Field>
          <Field label="Ou importer un fichier texte" htmlFor="fichierClePublique">
            <input
              id="fichierClePublique"
              type="file"
              accept=".txt,text/plain"
              onChange={(event) => importerClePublique(event.target.files?.[0])}
            />
          </Field>
        </Card>

        {erreur && <Alert tone="danger">{erreur}</Alert>}

        <Button icon="shield" onClick={enroler} disabled={occupe}>
          {occupe ? "Enrôlement…" : "Enrôler l'agent"}
        </Button>

        {resultat && (
          <Card title="Agent enrôlé" icon="check" actions={<Badge tone="success">{resultat.statut}</Badge>}>
            <dl className="kv">
              <dt>Pseudonyme</dt>
              <dd>{resultat.pseudonyme}</dd>
              <dt>Rôle</dt>
              <dd>{resultat.role}</dd>
              <dt>Identifiant</dt>
              <dd>
                <code>{resultat.id}</code> <CopyButton value={resultat.id} />
              </dd>
            </dl>
            <Alert tone="info" title="Identifiant à remettre à l'agent">
              Communiquez cet identifiant à l'agent. Il s'authentifiera avec la
              graine privée conservée sur son propre poste (onglet Biométrie) ;
              l'administrateur ne la voit jamais et n'en conserve aucune copie.
            </Alert>
          </Card>
        )}

        <Card
          title="Agents"
          icon="user"
          actions={
            <Button variant="secondary" size="sm" icon="refresh" onClick={chargerAgents}>
              Actualiser
            </Button>
          }
        >
          {messageStatut && <Alert tone={messageStatut.ton}>{messageStatut.texte}</Alert>}
          {agents.length === 0 ? (
            <p className="muted">Aucun agent.</p>
          ) : (
            <table className="table-agents">
              <thead>
                <tr>
                  <th>Pseudonyme</th>
                  <th>Rôle</th>
                  <th>Statut</th>
                  <th>Actions (F7)</th>
                </tr>
              </thead>
              <tbody>
                {agents.map((agent) => (
                  <tr key={agent.id}>
                    <td title={agent.id}>{agent.pseudonyme}</td>
                    <td>{agent.role}</td>
                    <td>
                      <Badge tone={TONS_STATUT[agent.statut] || "neutral"}>{agent.statut}</Badge>
                    </td>
                    <td>{actionsAgent(agent)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>
    </>
  );
}
