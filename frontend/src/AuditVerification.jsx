import { useCallback, useEffect, useState } from "react";

import { verifierJournal } from "./auditApi.js";
import { Alert, Badge, Button, Card, Icon } from "./Ui.jsx";

function DateLocale({ valeur }) {
  return valeur ? new Date(valeur).toLocaleString() : "—";
}

function Hash({ valeur }) {
  return <code className="f6-hash">{valeur || "—"}</code>;
}

export default function AuditVerification({ session }) {
  const [resultat, setResultat] = useState(null);
  const [erreur, setErreur] = useState("");
  const [chargement, setChargement] = useState(false);

  const charger = useCallback(async () => {
    setChargement(true);
    setErreur("");
    try {
      setResultat(await verifierJournal(session));
    } catch (cause) {
      setErreur(cause.message || "Service de vérification indisponible.");
    } finally {
      setChargement(false);
    }
  }, [session]);

  useEffect(() => {
    charger();
  }, [charger]);

  const ancrage = resultat?.dernier_ancrage;
  const valide = resultat?.valide;

  return (
    <div className="page-stack f6-page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">Traçabilité et intégrité</p>
          <h1>Vérification du journal d’audit</h1>
          <p className="muted">
            Contrôle de la chaîne SHA-256, des signatures Ed25519 et des points d’ancrage.
          </p>
        </div>
        <Button icon="refresh" onClick={charger} disabled={chargement}>
          {chargement ? "Vérification…" : "Vérifier maintenant"}
        </Button>
      </div>

      {erreur && <Alert tone="danger" title="Vérification indisponible">{erreur}</Alert>}
      {resultat && (
        <>
          <Alert
            tone={valide ? "success" : "danger"}
            title={valide ? "Journal vérifié" : "Anomalie détectée"}
          >
            {valide
              ? "La chaîne et les signatures sont valides. L’état de fraîcheur de l’ancrage est indiqué ci-dessous."
              : resultat.erreur || "Le contrôle n’a pas pu confirmer l’intégrité du journal."}
          </Alert>

          <div className="f6-stats">
            <Card title="Entrées vérifiées" icon="activity" className="f6-stat-card">
              <strong className="f6-stat-value">{resultat.entrees_verifiees}</strong>
              <span className="muted">depuis le début de la chaîne</span>
            </Card>
            <Card title="État de l’ancrage" icon="lock" className="f6-stat-card">
              <Badge tone={ancrage?.etat === "A_JOUR" ? "success" : ancrage?.etat === "EN_RETARD" ? "warning" : "danger"}>
                {ancrage?.etat || "INCONNU"}
              </Badge>
              <span className="muted">{ancrage?.nombre || 0} point(s) conservé(s)</span>
            </Card>
            <Card title="Position d’anomalie" icon="alert" className="f6-stat-card">
              <strong className="f6-stat-value">{resultat.position_erreur ?? "—"}</strong>
              <span className="muted">{resultat.type_anomalie || "Aucune anomalie"}</span>
            </Card>
          </div>

          <Card title="Tête du journal" subtitle="Hash calculé à partir de la dernière entrée vérifiée." icon="shield">
            <div className="f6-detail-row">
              <span>Dernier hash vérifié</span>
              <Hash valeur={resultat.dernier_hash_valide} />
            </div>
          </Card>

          <Card title="Dernier point d’ancrage" subtitle="Signature indépendante du journal, conservée sur le volume dédié." icon="activity">
            {ancrage?.present ? (
              <div className="f6-anchor-details">
                <div className="f6-detail-row"><span>État</span><strong>{ancrage.etat}</strong></div>
                <div className="f6-detail-row"><span>Séquence</span><strong>{ancrage.sequence ?? "—"}</strong></div>
                <div className="f6-detail-row"><span>Entrée PostgreSQL</span><strong>{ancrage.identifiant_entree ?? "Genesis"}</strong></div>
                <div className="f6-detail-row"><span>Créé le</span><DateLocale valeur={ancrage.horodatage} /></div>
                <div className="f6-detail-row"><span>Hash ancré</span><Hash valeur={ancrage.hash_tete} /></div>
                {ancrage.erreur && <Alert tone="danger" title="État de l’ancrage">{ancrage.erreur}</Alert>}
              </div>
            ) : (
              <Alert tone="warning" title="Aucun ancrage vérifiable">
                Le worker doit créer le premier point de contrôle sur le volume d’ancrage.
              </Alert>
            )}
          </Card>

          {resultat.erreur && !erreur && (
            <Card title="Détail de l’anomalie" icon="alert">
              <Alert tone="danger">{resultat.erreur}</Alert>
              {resultat.type_anomalie && <p className="f6-anomaly-code">{resultat.type_anomalie}</p>}
            </Card>
          )}
          <p className="f6-footnote">
            <Icon name="lock" size={14} /> La vérification est enregistrée après le contrôle et sera vérifiée lors du prochain passage.
          </p>
        </>
      )}
    </div>
  );
}
