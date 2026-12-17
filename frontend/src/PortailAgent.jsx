import { useState } from "react";

import { genererPaireEd25519 } from "./crypto.js";
import { Alert, Badge, Button, Card, CopyButton, Field } from "./Ui.jsx";

// F1 : génération de la paire Ed25519 côté agent, sur son propre poste.
// Seule la clé publique est transmise à l'administrateur ; la graine privée
// ne quitte jamais le navigateur de l'agent.

export default function PortailAgent() {
  const [cles, setCles] = useState(null);
  const [erreur, setErreur] = useState("");
  const [occupe, setOccupe] = useState(false);

  async function generer() {
    setErreur("");
    setOccupe(true);
    try {
      setCles(await genererPaireEd25519());
    } catch (error) {
      setErreur("Génération des clés impossible : " + error.message);
    } finally {
      setOccupe(false);
    }
  }

  return (
    <>
      <div className="page-head">
        <h1 className="page-title">Portail agent</h1>
        <Badge tone="info">F1</Badge>
      </div>

      <div className="stack narrow">
        <Alert tone="info" title="À faire sur votre propre poste">
          Générez votre paire de clés Ed25519 ici, puis communiquez uniquement la
          clé publique à l'administrateur pour votre enrôlement. Votre graine
          privée ne quitte jamais ce navigateur.
        </Alert>

        <Card title="Ma paire Ed25519" icon="key">
          {cles ? (
            <>
              <Badge tone="success">Paire générée sur ce poste</Badge>
              <Field
                label="Clé publique (à transmettre à l'administrateur)"
                htmlFor="clePubliqueAgent"
                hint="Copiez cette valeur dans l'écran Enrôlement de l'administrateur."
              >
                <textarea
                  id="clePubliqueAgent"
                  rows={2}
                  readOnly
                  value={cles.clePublique}
                  className="mono"
                />
              </Field>
              <div className="row-between">
                <span className="muted">Clé publique</span>
                <CopyButton value={cles.clePublique} label="Copier la clé publique" />
              </div>

              <Alert tone="warning" title="Graine privée : à conserver en sécurité">
                Copiez cette graine dans votre gestionnaire de mots de passe ou
                votre coffre chiffré personnel. Ne la transmettez jamais à
                l'administrateur ni par messagerie. En cas de perte, faites
                révoquer votre compte puis ré-enrôlez-vous avec une nouvelle paire.
              </Alert>
              <div className="row-between">
                <code className="jwt">{cles.graine}</code>
                <CopyButton value={cles.graine} label="Copier la graine" />
              </div>
            </>
          ) : (
            <p className="muted">
              Aucune paire générée sur ce poste pour le moment.
            </p>
          )}
          {erreur && <Alert tone="danger">{erreur}</Alert>}
          <div className="row">
            <Button icon="key" onClick={generer} disabled={occupe}>
              {cles ? "Régénérer ma paire" : "Générer ma paire"}
            </Button>
            {cles && (
              <Button
                variant="secondary"
                icon="refresh"
                onClick={() => setCles(null)}
                disabled={occupe}
              >
                Effacer de l'écran
              </Button>
            )}
          </div>
        </Card>
      </div>
    </>
  );
}
