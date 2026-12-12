import {
  dateAuditLocale,
  descriptionEvenement,
  etatHistorique,
} from "./auditPresentation.js";
import { Alert, Button, Card } from "./Ui.jsx";

function DateLocale({ valeur }) {
  return valeur ? <time dateTime={valeur}>{dateAuditLocale(valeur)}</time> : "—";
}

function EntreesAudit({ entrees }) {
  return (
    <div className="f6-table-scroll">
      <table className="f6-audit-table">
        <caption className="f6-sr-only">Historique chronologique des entrées d’audit</caption>
        <thead>
          <tr>
            <th scope="col">Événement</th>
            <th scope="col">Description</th>
            <th scope="col">Date et heure</th>
            <th scope="col">Acteur</th>
            <th scope="col">Ressource</th>
          </tr>
        </thead>
        <tbody>
          {entrees.map((entree) => (
            <tr key={entree.id}>
              <td><code className="f6-event-code">{entree.action}</code></td>
              <td>{descriptionEvenement(entree.action)}</td>
              <td><DateLocale valeur={entree.horodatage} /></td>
              <td>
                {entree.agent_id ? (
                  <code className="f6-audit-id" title={entree.agent_id}>{entree.agent_id}</code>
                ) : "—"}
              </td>
              <td>
                {entree.ressource_id ? (
                  <code className="f6-audit-id" title={entree.ressource_id}>{entree.ressource_id}</code>
                ) : "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function AuditHistorique({
  page,
  erreur,
  chargement,
  onActualiser,
  onPageChange,
}) {
  const etat = etatHistorique({ chargement, erreur, entrees: page.entrees });
  const premiereEntree = page.offset + 1;
  const derniereEntree = Math.min(page.offset + page.entrees.length, page.total);

  return (
    <Card
      title="Historique des opérations"
      subtitle="Entrées persistées, affichées dans l’ordre de la chaîne. Leur présence ne valide pas leur intégrité."
      icon="activity"
      actions={(
        <Button
          variant="secondary"
          size="sm"
          icon="refresh"
          onClick={onActualiser}
          disabled={chargement}
        >
          {chargement ? "Actualisation…" : "Actualiser l’historique"}
        </Button>
      )}
    >
      {erreur && page.entrees.length > 0 && (
        <Alert tone="danger" title="Actualisation impossible">
          {erreur} Les lignes affichées proviennent du chargement précédent.
        </Alert>
      )}
      {etat === "chargement" && <p className="f6-loading" role="status">Chargement des entrées du journal…</p>}
      {etat === "erreur" && <Alert tone="danger" title="Historique indisponible">{erreur}</Alert>}
      {etat === "vide" && <p className="f6-empty">Le journal ne contient aucune entrée.</p>}
      {page.entrees.length > 0 && (
        <>
          <EntreesAudit entrees={page.entrees} />
          <div className="f6-history-pagination">
            <span className="muted">
              Entrées {premiereEntree}–{derniereEntree} sur {page.total}
            </span>
            <div className="f6-pagination-actions">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => onPageChange(Math.max(0, page.offset - page.limit))}
                disabled={chargement || page.offset === 0}
              >
                Précédent
              </Button>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => onPageChange(page.offset + page.limit)}
                disabled={chargement || page.offset + page.entrees.length >= page.total}
              >
                Suivant
              </Button>
            </div>
          </div>
        </>
      )}
    </Card>
  );
}
