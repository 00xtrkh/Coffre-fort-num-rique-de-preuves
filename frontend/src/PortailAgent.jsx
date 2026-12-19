import { useState } from "react";

import { associerCleAgent, genererPaireEd25519 } from "./crypto.js";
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
  const [agentId, setAgentId] = useState("");
  const [liee, setLiee] = useState(false);
  const [erreur, setErreur] = useState("");
  const [occupe, setOccupe] = useState(false);

  async function generer() {
    setErreur("");
    setOccupe(true);
    try {
      setCles(await genererPaireEd25519());
      setLiee(false);
      setAgentId("");
    } catch (error) {
      setErreur(`Génération ou stockage sécurisé impossible : ${error.message}`);
    } finally {
      setOccupe(false);
    }
  }

  async function associer() {
    setErreur("");
    setOccupe(true);
    try {
      if (!cles?.keyId) throw new Error("Générez d’abord une paire.");
      if (!agentId.trim()) throw new Error("Saisissez l’identifiant d’agent communiqué après l’enrôlement.");
      await associerCleAgent(agentId.trim(), cles.keyId);
      setLiee(true);
    } catch (error) {
      setErreur(error.message);
    } finally {
      setOccupe(false);
    }
  }

  return (
    <div className="narrow stack">
      <PageHeader
        title="Portail agent"
        subtitle="La clé privée est générée et conservée non-exportable dans le stockage local du navigateur."
      />

      <Card title="Clé d’authentification" icon="key">
        {cles ? (
          <>
            <Badge tone={liee ? "success" : "warning"}>
              {liee ? `Associée à l’agent ${agentId}` : "En attente de l’identifiant d’agent"}
            </Badge>
            <Field
              label="Clé publique Ed25519"
              htmlFor="clePubliqueAgent"
              hint="Transmettez uniquement cette clé à l’administrateur pour l’enrôlement."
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
            <Field label="Identifiant agent après enrôlement" htmlFor="agentIdKey">
              <input
                id="agentIdKey"
                value={agentId}
                onChange={(event) => { setAgentId(event.target.value); setLiee(false); }}
                autoComplete="off"
                placeholder="UUID fourni par l’administrateur"
              />
            </Field>
            <Button onClick={associer} disabled={occupe || !agentId.trim()}>
              Lier la clé à cet agent
            </Button>
            <Alert tone="warning" title="Clé liée à ce profil de navigateur">
              La clé privée ne peut pas être exportée ni copiée. Si ce navigateur est perdu ou réinitialisé, l’administrateur doit révoquer l’agent et l’enrôler avec une nouvelle clé. Ne liez pas une clé sur un poste partagé.
            </Alert>
          </>
        ) : (
          <p className="muted">Aucune paire locale générée.</p>
        )}

        {erreur && <Alert tone="danger">{erreur}</Alert>}

        <div className="row">
          <Button icon="key" onClick={generer} disabled={occupe}>
            {cles ? "Générer une nouvelle paire" : "Générer ma paire"}
          </Button>
          {cles && (
            <Button
              variant="secondary"
              onClick={() => { setCles(null); setLiee(false); setAgentId(""); }}
              disabled={occupe}
            >
              Effacer de l’écran
            </Button>
          )}
        </div>

        <Help title="Limites de ce prototype">
          <p>
            WebCrypto garde la clé non-exportable dans le profil du navigateur; cela ne protège pas contre un poste compromis ou un script malveillant de la même origine.
          </p>
          <p>
            Prévoir un authenticator matériel et une procédure de récupération contrôlée avant tout usage opérationnel.
          </p>
        </Help>
      </Card>
    </div>
  );
}
