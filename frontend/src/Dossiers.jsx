import { useCallback, useEffect, useState } from "react";

import { agentsApi } from "./agentsApi.js";
import { dossiersApi } from "./dossiersApi.js";
import { peutAdministrerAgents } from "./sessionPolicy.js";
import { Alert, Badge, Button, Card, Field, PageHeader } from "./Ui.jsx";

export default function Dossiers({ session }) {
  const admin = peutAdministrerAgents(session);
  const [dossiers, setDossiers] = useState([]);
  const [agents, setAgents] = useState([]);
  const [membres, setMembres] = useState({});
  const [orphelines, setOrphelines] = useState([]);
  const [reference, setReference] = useState("");
  const [intitule, setIntitule] = useState("");
  const [agentId, setAgentId] = useState("");
  const [dossierId, setDossierId] = useState("");
  const [preuveId, setPreuveId] = useState("");
  const [erreur, setErreur] = useState("");
  const [succes, setSucces] = useState("");
  const [occupe, setOccupe] = useState(false);

  const charger = useCallback(async () => {
    setErreur("");
    try {
      const liste = await dossiersApi.lister(session);
      setDossiers(liste);
      setDossierId((current) => liste.some((d) => d.id === current) ? current : (liste[0]?.id || ""));
      if (admin) {
        const [agentsListe, preuvesListe] = await Promise.all([
          agentsApi.lister(session),
          dossiersApi.preuvesNonAffectees(session),
        ]);
        setAgents(agentsListe.filter((a) => a.statut === "ACTIF" && ["DEPOSANT", "ENQUETEUR"].includes(a.role)));
        setOrphelines(preuvesListe);
        setPreuveId((current) => preuvesListe.some((p) => p.id === current) ? current : (preuvesListe[0]?.id || ""));
        const entrees = await Promise.all(liste.map(async (d) => [d.id, await dossiersApi.membres(session, d.id)]));
        setMembres(Object.fromEntries(entrees));
      }
    } catch (e) {
      setErreur(e.message);
    }
  }, [session, admin]);

  useEffect(() => { void charger(); }, [charger]);

  async function agir(operation, message) {
    setErreur("");
    setSucces("");
    setOccupe(true);
    try {
      await operation();
      await charger();
      setSucces(message);
    } catch (e) {
      setErreur(e.message);
    } finally {
      setOccupe(false);
    }
  }

  async function creer(event) {
    event.preventDefault();
    await agir(
      () => dossiersApi.creer(session, { reference: reference.trim(), intitule: intitule.trim() }),
      "Dossier créé. Affectez explicitement les agents autorisés avant d’y déposer des preuves.",
    );
    setReference("");
    setIntitule("");
  }

  if (!admin) {
    return (
      <div className="narrow stack">
        <PageHeader title="Dossiers" subtitle="Vos dossiers explicitement attribués." />
        {erreur && <Alert tone="danger">{erreur}</Alert>}
        {dossiers.length === 0 ? <Alert tone="info">Aucun dossier ne vous est attribué. Contactez un administrateur.</Alert> : (
          <div className="stack">
            {dossiers.map((d) => <Card key={d.id} title={d.reference} subtitle={d.intitule}>
              <Badge tone="success">{d.statut}</Badge>
            </Card>)}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="stack">
      <PageHeader title="Dossiers" subtitle="Créez un périmètre et affectez les agents autorisés. Les anciennes preuves non affectées restent invisibles aux opérateurs." />
      {erreur && <Alert tone="danger" title="Action impossible">{erreur}</Alert>}
      {succes && <Alert tone="success">{succes}</Alert>}
      <Card title="Créer un dossier" icon="folder">
        <form className="f5-form" onSubmit={creer}>
          <Field label="Référence interne" htmlFor="dossier-reference" hint="Évitez les noms de personnes dans la référence.">
            <input id="dossier-reference" value={reference} onChange={(e) => setReference(e.target.value)} maxLength={80} required />
          </Field>
          <Field label="Intitulé" htmlFor="dossier-intitule">
            <input id="dossier-intitule" value={intitule} onChange={(e) => setIntitule(e.target.value)} maxLength={160} required />
          </Field>
          <Button type="submit" disabled={occupe || !reference.trim() || !intitule.trim()}>Créer le dossier</Button>
        </form>
      </Card>

      <Card title="Affecter un agent" icon="user" subtitle="Seuls les agents actifs Déposant/Enquêteur peuvent être ajoutés au périmètre opérationnel.">
        {dossiers.length === 0 ? <p className="muted">Créez d’abord un dossier.</p> : agents.length === 0 ? <p className="muted">Aucun agent opérationnel actif disponible.</p> : (
          <div className="f5-form">
            <Field label="Dossier" htmlFor="affectation-dossier">
              <select id="affectation-dossier" value={dossierId} onChange={(e) => setDossierId(e.target.value)}>
                {dossiers.map((d) => <option key={d.id} value={d.id}>{d.reference} — {d.intitule}</option>)}
              </select>
            </Field>
            <Field label="Agent" htmlFor="affectation-agent">
              <select id="affectation-agent" value={agentId} onChange={(e) => setAgentId(e.target.value)}>
                <option value="">Choisir un agent</option>
                {agents.filter((a) => !(membres[dossierId] || []).some((m) => m.id === a.id)).map((a) => <option key={a.id} value={a.id}>{a.pseudonyme} · {a.role}</option>)}
              </select>
            </Field>
            <Button disabled={occupe || !dossierId || !agentId} onClick={() => agir(() => dossiersApi.affecterMembre(session, dossierId, agentId), "Agent affecté au dossier.")}>Affecter</Button>
          </div>
        )}
      </Card>

      <Card title="Affecter les anciennes preuves" icon="shield" subtitle="Les preuves historiques sans dossier ne sont pas visibles aux opérateurs tant qu’elles ne sont pas classées.">
        {orphelines.length === 0 ? <p className="muted">Aucune preuve historique à classer.</p> : (
          <div className="f5-form">
            <Field label="Preuve non affectée" htmlFor="preuve-orphenline">
              <select id="preuve-orphenline" value={preuveId} onChange={(e) => setPreuveId(e.target.value)}>
                {orphelines.map((p) => <option key={p.id} value={p.id}>{p.nom_fichier} · {p.id.slice(0, 8)}</option>)}
              </select>
            </Field>
            <Field label="Dossier cible" htmlFor="preuve-dossier-cible">
              <select id="preuve-dossier-cible" value={dossierId} onChange={(e) => setDossierId(e.target.value)}>
                {dossiers.map((d) => <option key={d.id} value={d.id}>{d.reference} — {d.intitule}</option>)}
              </select>
            </Field>
            <Button disabled={occupe || !preuveId || !dossierId} onClick={() => agir(() => dossiersApi.affecterPreuve(session, dossierId, preuveId), "Preuve affectée. Vérifiez le détenteur et les membres du dossier.")}>Affecter la preuve</Button>
          </div>
        )}
      </Card>

      <section className="stack">
        <PageHeader title="Dossiers actifs" subtitle="Un agent perd immédiatement l’accès s’il est retiré de l’affectation." />
        {dossiers.map((d) => (
          <Card key={d.id} title={d.reference} subtitle={d.intitule} actions={<Badge tone="success">{d.statut}</Badge>}>
            <div className="stack">
              {(membres[d.id] || []).length === 0 ? <p className="muted">Aucun membre affecté.</p> : (membres[d.id] || []).map((m) => (
                <div className="row-between" key={m.id}>
                  <span>{m.pseudonyme} · {m.role}</span>
                  <Button size="sm" variant="secondary" disabled={occupe} onClick={() => agir(() => dossiersApi.retirerMembre(session, d.id, m.id), "Affectation retirée.")}>Retirer</Button>
                </div>
              ))}
            </div>
          </Card>
        ))}
      </section>
    </div>
  );
}
