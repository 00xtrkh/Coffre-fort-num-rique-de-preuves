import { useCallback, useEffect, useRef, useState } from "react";

import AuditHistorique from "./AuditHistorique.jsx";
import { listerEntreesAudit, verifierJournal } from "./auditApi.js";
import { dateAuditLocale } from "./auditPresentation.js";
import { Alert, Badge, Button, Card, Icon } from "./Ui.jsx";

const LIMITE_HISTORIQUE = 25;

function DateLocale({ valeur }) {
  return valeur ? <time dateTime={valeur}>{dateAuditLocale(valeur)}</time> : "—";
}

function Hash({ valeur }) {
  return <code className="f6-hash">{valeur || "—"}</code>;
}

export default function AuditVerification({ session }) {
  const [resultat, setResultat] = useState(null);
  const [erreurVerification, setErreurVerification] = useState("");
  const [chargementVerification, setChargementVerification] = useState(false);
  const [page, setPage] = useState({ entrees: [], total: 0, limit: LIMITE_HISTORIQUE, offset: 0 });
  const [erreurHistorique, setErreurHistorique] = useState("");
  const [chargementHistorique, setChargementHistorique] = useState(false);
  const offsetActuel = useRef(0);

  const chargerHistorique = useCallback(async (offset = offsetActuel.current) => {
    offsetActuel.current = offset;
    setChargementHistorique(true);
    setErreurHistorique("");
    try {
      const pageRecue = await listerEntreesAudit(
        session,
        { limit: LIMITE_HISTORIQUE, offset },
      );
      setPage(pageRecue);
      offsetActuel.current = pageRecue.offset;
    } catch (cause) {
      setErreurHistorique(cause.message || "Impossible de charger l’historique du journal.");
    } finally {
      setChargementHistorique(false);
    }
  }, [session]);

  const charger = useCallback(async () => {
    setChargementVerification(true);
    setErreurVerification("");
    setResultat(null);
    try {
      setResultat(await verifierJournal(session));
    } catch (cause) {
      setErreurVerification(cause.message || "Service de vérification indisponible.");
    } finally {
      setChargementVerification(false);
      // La vérification et la consultation de l'historique restent deux lectures distinctes.
      await chargerHistorique(offsetActuel.current);
    }
  }, [session, chargerHistorique]);

  useEffect(() => {
    void charger();
  }, [charger]);

  const ancrage = resultat?.dernier_ancrage;
  const valide = resultat?.valide;

  return (
    <div className="page-stack f6-page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">Traçabilité et intégrité</p>
          <h1>Journal d’audit</h1>
          <p className="muted">
            Consultez les événements persistés et vérifiez séparément la chaîne SHA-256,
            les signatures Ed25519 et les points d’ancrage.
          </p>
        </div>
        <Button icon="shield" onClick={charger} disabled={chargementVerification}>
          {chargementVerification ? "Vérification…" : "Vérifier maintenant"}
        </Button>
      </div>

      {erreurVerification && (
        <Alert tone="danger" title="Vérification indisponible">{erreurVerification}</Alert>
      )}
      {chargementVerification && !resultat && !erreurVerification && (
        <p className="f6-loading" role="status">Vérification cryptographique en cours…</p>
      )}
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

          {resultat.erreur && (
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

      <AuditHistorique
        page={page}
        erreur={erreurHistorique}
        chargement={chargementHistorique}
        onActualiser={() => void chargerHistorique(offsetActuel.current)}
        onPageChange={(offset) => void chargerHistorique(offset)}
      />
    </div>
  );
}
