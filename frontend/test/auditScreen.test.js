import assert from "node:assert/strict";
import test from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

import { dateAuditLocale } from "../src/auditPresentation.js";

test("l'écran d'audit rend les entrées, les états de chargement, vide et erreur", async (t) => {
  const vite = await createServer({
    configFile: "./vite.config.js",
    server: { middlewareMode: true },
    appType: "custom",
    logLevel: "silent",
  });
  t.after(() => vite.close());

  const { default: AuditHistorique } = await vite.ssrLoadModule("/src/AuditHistorique.jsx");
  const { default: AuditVerification } = await vite.ssrLoadModule("/src/AuditVerification.jsx");
  const page = {
    entrees: [
      {
        id: 20,
        horodatage: "2026-01-02T03:04:05Z",
        action: "DEPOT_PREUVE",
        agent_id: "agent-123",
        ressource_id: "preuve-456",
      },
      {
        id: 21,
        horodatage: "2026-01-02T03:05:05Z",
        action: "ACTION_INCONNUE",
        agent_id: null,
        ressource_id: null,
      },
    ],
    total: 30,
    limit: 25,
    offset: 0,
  };
  const rendu = (props) => renderToStaticMarkup(
    createElement(AuditHistorique, {
      page,
      erreur: "",
      chargement: false,
      onActualiser() {},
      onPageChange() {},
      ...props,
    }),
  );

  const tableau = rendu({});
  assert.match(tableau, /DEPOT_PREUVE/);
  assert.match(tableau, /Dépôt d’une preuve/);
  assert.match(tableau, /ACTION_INCONNUE/);
  assert.match(tableau, /agent-123/);
  assert.match(tableau, /preuve-456/);
  assert.match(tableau, /<time dateTime="2026-01-02T03:04:05Z">/);
  assert.ok(tableau.includes(dateAuditLocale("2026-01-02T03:04:05Z")));
  assert.match(tableau, /Actualiser l’historique/);
  assert.match(tableau, /Précédent/);
  assert.match(tableau, /Suivant/);

  const chargement = rendu({ page: { ...page, entrees: [] }, chargement: true });
  assert.match(chargement, /role="status"/);
  assert.match(chargement, /Chargement des entrées du journal/);
  const vide = rendu({ page: { ...page, entrees: [], total: 0 } });
  assert.match(vide, /Le journal ne contient aucune entrée/);
  const erreur = rendu({
    page: { ...page, entrees: [], total: 0 },
    erreur: "API indisponible",
  });
  assert.match(erreur, /Historique indisponible/);
  assert.match(erreur, /API indisponible/);

  const ecran = renderToStaticMarkup(
    createElement(AuditVerification, { session: { jeton: "jwt-test" } }),
  );
  assert.match(ecran, /Vérifier maintenant/);
  assert.doesNotMatch(ecran, /Supprimer|Modifier|Tronquer|Réinitialiser/);
});
