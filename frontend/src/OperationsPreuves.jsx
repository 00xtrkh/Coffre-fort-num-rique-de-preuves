import { useCallback, useEffect, useState } from "react";

import { operationsPreuvesApi as api } from "./operationsPreuvesApi.js";
import {
  peutAccederF5,
  peutDeciderF5,
  peutDemanderF5,
  peutLireGlobalementF5,
} from "./operationsPreuvesPolicy.js";
import { Alert, Badge, Button, Card, Field, Icon, PageHeader, Stepper } from "./Ui.jsx";

const ONGLETS = [
  ["accueil", "Tableau de bord"],
  ["demande", "Nouvelle demande"],
  ["validation", "Validations"],
  ["historique", "Historique"],
];

const LIBELLES_STATUT = {
  EN_ATTENTE: ["En attente", "warning"],
  APPROUVEE: ["Approuvée", "success"],
  REFUSEE: ["Refusée", "danger"],
  EXECUTEE: ["Exécutée", "info"],
  EXPIREE: ["Expirée", "neutral"],
  ECHEC: ["Échec", "danger"],
};

function DateCourte({ valeur }) {
  return valeur ? new Date(valeur).toLocaleString() : "—";
}

function BadgeStatut({ statut }) {
  const [texte, ton] = LIBELLES_STATUT[statut] || [statut || "Inconnu", "neutral"];
  return <Badge tone={ton}>{texte}</Badge>;
}

function DemandeCard({ demande, session, executer, traiter, occupe }) {
  const [motifRefus, setMotifRefus] = useState("");
  const operateur = peutDemanderF5(session?.role);
  const estDemandeur = operateur && demande.demandeur_id === session?.charge?.sub;
  const peutDecider = peutDeciderF5(session?.role);
  const type = demande.type_demande === "TRANSFERT" ? "Transfert" : "Export";

  return (
    <article className="f5-request">
      <div className="f5-request-head">
        <div>
          <strong>{type} · {demande.nom_fichier || demande.preuve_id}</strong>
          <p className="muted">
            Demandeur : {demande.demandeur || "Agent inconnu"} · créée <DateCourte valeur={demande.date_demande} />
          </p>
        </div>
        <BadgeStatut statut={demande.statut} />
      </div>
      <dl className="f5-details">
        <dt>Motif</dt><dd>{demande.motif || "—"}</dd>
        {demande.type_demande === "TRANSFERT" && <><dt>Destinataire</dt><dd>{demande.destinataire || "Agent inconnu"}</dd></>}
        <dt>Approbateur</dt><dd>{demande.validateur || "—"}</dd>
        <dt>Échéance</dt><dd><DateCourte valeur={demande.expire_a} /></dd>
        {demande.motif_refus && <><dt>Refus</dt><dd>{demande.motif_refus}</dd></>}
        {demande.motif_echec && <><dt>Échec</dt><dd>{demande.motif_echec}</dd></>}
      </dl>

      {peutDecider && !estDemandeur && demande.statut === "EN_ATTENTE" && (
        <div className="f5-actions">
          <Field label="Motif du refus" htmlFor={`refus-${demande.id}`}>
            <input
              id={`refus-${demande.id}`}
              value={motifRefus}
              maxLength={500}
              onChange={(event) => setMotifRefus(event.target.value)}
              placeholder="Obligatoire pour refuser"
            />
          </Field>
          <div className="row">
            <Button variant="success" icon="check" disabled={occupe} onClick={() => traiter(demande.id, "APPROUVER")}>
              Approuver
            </Button>
            <Button variant="secondary" disabled={occupe || !motifRefus.trim()} onClick={() => traiter(demande.id, "REFUSER", motifRefus)}>
              Refuser
            </Button>
          </div>
        </div>
      )}

      {estDemandeur && demande.statut === "APPROUVEE" && (
        <div className="row">
          <Button icon={demande.type_demande === "EXPORT" ? "download" : "activity"} disabled={occupe} onClick={() => executer(demande)}>
            {demande.type_demande === "EXPORT" ? "Télécharger l’export vérifié" : "Exécuter le transfert"}
          </Button>
        </div>
      )}
      {estDemandeur && demande.statut === "EN_ATTENTE" && (
        <p className="muted">Exécutable après approbation par un autre agent.</p>
      )}
      <div className="f5-card-foot">
        <span className="muted">ID · {demande.id}</span>
        {demande.date_execution && <span className="muted">Exécutée <DateCourte valeur={demande.date_execution} /></span>}
      </div>
    </article>
  );
}

export default function OperationsPreuves({ session }) {
  const [onglet, setOnglet] = useState("accueil");
  const [tableau, setTableau] = useState(null);
  const [preuves, setPreuves] = useState([]);
  const [destinataires, setDestinataires] = useState([]);
  const [demandes, setDemandes] = useState([]);
  const [enAttente, setEnAttente] = useState([]);
  const [type, setType] = useState("TRANSFERT");
  const [preuveId, setPreuveId] = useState("");
  const [destinataireId, setDestinataireId] = useState("");
  const [motif, setMotif] = useState("");
  const [confirmation, setConfirmation] = useState(false);
  const [erreur, setErreur] = useState("");
  const [succes, setSucces] = useState("");
  const [chargement, setChargement] = useState(false);
  const [initialisation, setInitialisation] = useState(false);

  const accesF5 = peutAccederF5(session);
  const roleOperation = peutDemanderF5(session?.role);
  const roleDemande = peutDemanderF5(session?.role);
  const roleDecision = peutDeciderF5(session?.role);
  const roleLectureFile = peutLireGlobalementF5(session?.role);

  const charger = useCallback(async () => {
    if (!accesF5) return;
    const resultat = await Promise.all([
      api.tableauDeBord(session),
      api.historique(session),
      roleOperation ? api.preuves(session) : Promise.resolve([]),
      roleDecision || roleLectureFile ? api.enAttente(session) : Promise.resolve([]),
    ]);
    setTableau(resultat[0]);
    setDemandes(resultat[1]);
    setPreuves(resultat[2]);
    setEnAttente(resultat[3]);
    setPreuveId((courant) => resultat[2].some((p) => p.id === courant) ? courant : (resultat[2][0]?.id || ""));
  }, [accesF5, roleOperation, roleDecision, roleLectureFile, session]);

  useEffect(() => {
    let actif = true;
    const preuve = preuves.find((p) => p.id === preuveId);
    if (!roleOperation || !preuve?.dossier_id) {
      setDestinataires([]);
      setDestinataireId("");
      return () => { actif = false; };
    }
    api.destinataires(session, preuve.dossier_id)
      .then((liste) => {
        if (!actif) return;
        setDestinataires(liste);
        setDestinataireId((courant) => liste.some((a) => a.id === courant) ? courant : (liste[0]?.id || ""));
      })
      .catch((e) => { if (actif) setErreur(e.message); });
    return () => { actif = false; };
  }, [session, roleOperation, preuves, preuveId]);

  useEffect(() => {
    let actif = true;
    if (accesF5) {
      setInitialisation(true);
      setErreur("");
      charger()
        .catch((e) => { if (actif) setErreur(e.message); })
        .finally(() => { if (actif) setInitialisation(false); });
    } else {
      setInitialisation(false);
    }
    return () => { actif = false; };
  }, [charger, accesF5]);

  async function action(operation, message) {
    setErreur("");
    setSucces("");
    setChargement(true);
    try {
      await operation();
      await charger();
      setSucces(message);
    } catch (e) {
      setErreur(e.message);
    } finally {
      setChargement(false);
    }
  }

  async function creer(event) {
    event.preventDefault();
    if (!preuveId) return setErreur("Aucune preuve disponible pour cette opération.");
    if (!motif.trim()) return setErreur("Le motif est obligatoire.");
    if (!confirmation) return setErreur("Confirmez la création de cette demande.");
    if (type === "TRANSFERT" && !destinataireId) return setErreur("Choisissez un destinataire.");
    await action(async () => {
      const entree = { preuve_id: preuveId, motif: motif.trim() };
      if (type === "TRANSFERT") {
        entree.destinataire_id = destinataireId;
        await api.demanderTransfert(session, entree);
      } else {
        await api.demanderExport(session, entree);
      }
      setMotif("");
      setConfirmation(false);
      setOnglet("historique");
    }, "Demande enregistrée. Elle attend la décision d’un autre agent.");
  }

  async function traiter(id, decision, motifRefus) {
    await action(
      () => decision === "APPROUVER"
        ? api.approuver(session, id)
        : api.refuser(session, id, motifRefus.trim()),
      decision === "APPROUVER" ? "Demande approuvée." : "Demande refusée avec son motif.",
    );
  }

  async function executer(demande) {
    if (demande.type_demande === "TRANSFERT") {
      await action(
        () => api.executerTransfert(session, demande.id),
        "Transfert effectué et inscrit au journal d’audit.",
      );
      return;
    }
    await action(async () => {
      const { blob, filename } = await api.executerExport(session, demande.id);
      const url = URL.createObjectURL(blob);
      const lien = document.createElement("a");
      lien.href = url;
      lien.download = filename;
      document.body.appendChild(lien);
      lien.click();
      lien.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    }, "Export vérifié téléchargé. Aucune copie en clair n’est conservée par le serveur.");
  }

  return (
    <div className="stack">
      <PageHeader
        title="Transfert et export"
        subtitle="Chaque opération est approuvée par un autre agent avant exécution."
      />

      {!accesF5 ? (
        <Alert tone="warning" title="Session complète requise">
          Connectez-vous depuis Biométrie avec une session complète.
        </Alert>
      ) : (
        <div className="stack">
          <nav className="f5-tabs" aria-label="Sections">
            {ONGLETS.map(([id, libelle]) => (
              <button key={id} type="button" className={onglet === id ? "actif" : ""} onClick={() => setOnglet(id)}>
                {libelle}{id === "validation" && enAttente.length > 0 ? ` (${enAttente.length})` : ""}
              </button>
            ))}
          </nav>

          {erreur && <Alert tone="danger" title="Opération impossible">{erreur}</Alert>}
          {succes && <Alert tone="success">{succes}</Alert>}
          {initialisation && <p className="muted">Chargement des demandes…</p>}

          {!initialisation && onglet === "accueil" && (
            <>
              <div className="f5-stats">
                {[
                  ["Demandes en attente", "en_attente", "warning"],
                  ["Approuvées à exécuter", "approuvees", "success"],
                  ["Opérations exécutées", "executees", "info"],
                  ["Refusées, expirées ou en échec", "refusees_expirees_echecs", "danger"],
                ].map(([label, key, tone]) => (
                  <Card key={key} className="f5-stat-card">
                    <span className="muted">{label}</span>
                    <strong className={`f5-stat f5-stat-${tone}`}>{tableau ? tableau[key] : "—"}</strong>
                  </Card>
                ))}
              </div>
              <Card title="Parcours sécurisé" icon="shield">
                <Stepper steps={["Demande", "Approbation tierce", "Exécution contrôlée", "Trace d’audit"]} current={tableau?.en_attente ? 1 : 0} />
                <p className="muted">
                  L’approbation et l’exécution sont séparées. L’export est vérifié
                  puis téléchargé sans copie serveur.
                </p>
                <div className="row">
                  <Button icon="activity" onClick={() => setOnglet("demande")} disabled={!roleDemande}>
                    Créer une demande
                  </Button>
                  {(roleDecision || roleLectureFile) && (
                    <Button variant="secondary" onClick={() => setOnglet("validation")}>
                      Voir les validations
                    </Button>
                  )}
                </div>
              </Card>
            </>
          )}

          {!initialisation && onglet === "demande" && (
            <Card title="Nouvelle demande" icon="lock">
              {!roleDemande ? (
                <Alert tone="warning">
                  Votre rôle ne permet pas de créer une demande.
                </Alert>
              ) : preuves.length === 0 ? (
                <Alert tone="info">Aucune preuve intégrée ne vous appartient.</Alert>
              ) : (
                <form className="f5-form" onSubmit={creer}>
                  <Field label="Opération" htmlFor="f5-type">
                    <select id="f5-type" value={type} onChange={(event) => { setType(event.target.value); setConfirmation(false); }}>
                      <option value="TRANSFERT">Transfert à un autre agent</option>
                      <option value="EXPORT">Export sécurisé</option>
                    </select>
                  </Field>
                  <Field label="Preuve" htmlFor="f5-preuve">
                    <select id="f5-preuve" value={preuveId} onChange={(event) => setPreuveId(event.target.value)} required>
                      {preuves.map((preuve) => (
                        <option key={preuve.id} value={preuve.id}>
                          {preuve.nom_fichier} · {preuve.id.slice(0, 8)}
                        </option>
                      ))}
                    </select>
                  </Field>
                  {type === "TRANSFERT" && (
                    <Field label="Destinataire" htmlFor="f5-destinataire" hint="Agents actifs autorisés.">
                      <select id="f5-destinataire" value={destinataireId} onChange={(event) => setDestinataireId(event.target.value)} required>
                        {destinataires.map((agent) => (
                          <option key={agent.id} value={agent.id}>
                            {agent.pseudonyme} · {agent.role}
                          </option>
                        ))}
                      </select>
                    </Field>
                  )}
                  <Field label="Motif" htmlFor="f5-motif" hint="Conservé avec la demande.">
                    <textarea id="f5-motif" rows={3} maxLength={500} value={motif} onChange={(event) => setMotif(event.target.value)} required />
                  </Field>
                  <div className="f5-confirm">
                    <Icon name="alert" />
                    <span>L’opération ne sera exécutée qu’après approbation par un autre agent.</span>
                  </div>
                  <label className="f5-ack" htmlFor="f5-confirmation">
                    <input id="f5-confirmation" type="checkbox" checked={confirmation} onChange={(event) => setConfirmation(event.target.checked)} />
                    <span>Je confirme la création de cette demande de {type === "TRANSFERT" ? "transfert" : "export"}.</span>
                  </label>
                  <Button type="submit" icon="shield" disabled={chargement || (type === "TRANSFERT" && destinataires.length === 0)}>
                    {chargement ? "Enregistrement…" : "Soumettre la demande"}
                  </Button>
                </form>
              )}
            </Card>
          )}

          {!initialisation && onglet === "validation" && (
            <Card title="Demandes en attente" icon="user" subtitle="Seuls les déposants et enquêteurs peuvent décider.">
              {!roleDecision && !roleLectureFile ? (
                <Alert tone="warning">Votre rôle ne permet pas de consulter les validations.</Alert>
              ) : enAttente.length === 0 ? (
                <p className="muted">Aucune demande en attente.</p>
              ) : (
                <div className="f5-request-list">
                  {enAttente.map((demande) => (
                    <DemandeCard
                      key={demande.id}
                      demande={demande}
                      session={session}
                      traiter={traiter}
                      executer={executer}
                      occupe={chargement}
                    />
                  ))}
                </div>
              )}
            </Card>
          )}

          {!initialisation && onglet === "historique" && (
            <Card
              title="Historique des demandes"
              icon="activity"
              subtitle="Vos demandes pour les déposants et enquêteurs ; vue globale en lecture seule pour les auditeurs et administrateurs."
            >
              {demandes.length === 0 ? (
                <p className="muted">Aucune demande à afficher.</p>
              ) : (
                <div className="f5-request-list">
                  {demandes.map((demande) => (
                    <DemandeCard
                      key={demande.id}
                      demande={demande}
                      session={session}
                      traiter={traiter}
                      executer={executer}
                      occupe={chargement}
                    />
                  ))}
                </div>
              )}
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
