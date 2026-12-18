import { useState } from "react";

import { genererPaireEd25519 } from "./crypto.js";
import {
  Alert,
  Badge,
  Button,
  Card,
  CopyButton,
  Field,
  Help,
  PageHeader,
} from "./Ui.jsx";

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
    <div className="narrow stack">
      <PageHeader
        title="Portail agent"
        subtitle="Générez votre paire de clés Ed25519 sur ce poste."
      />

      <Card title="Ma paire Ed25519" icon="key">
        {cles ? (
          <>
            <Badge tone="success">Paire générée sur ce poste</Badge>

            <Field
              label="Clé publique"
              htmlFor="clePubliqueAgent"
              hint="À transmettre à l’administrateur pour votre enrôlement."
              action={<CopyButton value={cles.clePublique} />}
            >
              <textarea
                id="clePubliqueAgent"
                rows={2}
                readOnly
                value={cles.clePublique}
                className="mono"
              />
            </Field>

            <Field
              label="Graine privée"
              htmlFor="graineAgent"
              hint="À conserver dans votre gestionnaire de mots de passe."
              action={<CopyButton value={cles.graine} />}
            >
              <textarea
                id="graineAgent"
                rows={2}
                readOnly
                value={cles.graine}
                className="mono"
              />
            </Field>

            <Alert tone="warning" title="Ne partagez jamais la graine privée">
              Elle signe vos connexions. L’administrateur n’en a pas besoin.
            </Alert>
          </>
        ) : (
          <p className="muted">
            Aucune paire générée sur ce poste pour le moment.
          </p>
        )}

        {erreur && <Alert tone="danger">{erreur}</Alert>}

        <div className="row">
          <Button icon="key" onClick={generer} disabled={occupe}>
            {cles ? "Régénérer la paire" : "Générer ma paire"}
          </Button>
          {cles && (
            <Button
              variant="secondary"
              icon="refresh"
              onClick={() => setCles(null)}
              disabled={occupe}
            >
              Effacer de l’écran
            </Button>
          )}
        </div>

        <Help title="Bon à savoir">
          <p>
            La paire est créée localement dans ce navigateur : rien n’est envoyé
            au serveur.
          </p>
          <p>
            En cas de perte ou de fuite, demandez la révocation de votre compte
            puis ré-enrôlez-vous avec une nouvelle paire.
          </p>
        </Help>
      </Card>
    </div>
  );
}
