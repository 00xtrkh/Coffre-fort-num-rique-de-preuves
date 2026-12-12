import assert from "node:assert/strict";
import test from "node:test";

import {
  dateAuditLocale,
  descriptionEvenement,
  etatHistorique,
} from "../src/auditPresentation.js";

test("les événements connus ont une description lisible et les inconnus restent visibles", () => {
  assert.equal(descriptionEvenement("ENROLEMENT"), "Création d’un agent");
  assert.equal(descriptionEvenement("AUTH_OK"), "Connexion réussie");
  assert.equal(descriptionEvenement("DEPOT_PREUVE"), "Dépôt d’une preuve");
  assert.equal(descriptionEvenement("DEMANDE_TRANSFERT"), "Demande de transfert");
  assert.equal(descriptionEvenement("TRANSFERT_EXECUTE"), "Transfert exécuté");
  assert.equal(descriptionEvenement("EVENEMENT_FUTUR"), "EVENEMENT_FUTUR");
});

test("l'historique distingue chargement, erreur, absence d'entrée et résultats", () => {
  assert.equal(
    etatHistorique({ chargement: true, erreur: "", entrees: [] }),
    "chargement",
  );
  assert.equal(
    etatHistorique({ chargement: false, erreur: "Indisponible", entrees: [] }),
    "erreur",
  );
  assert.equal(etatHistorique({ chargement: false, erreur: "", entrees: [] }), "vide");
  assert.equal(
    etatHistorique({ chargement: false, erreur: "", entrees: [{ id: 1 }] }),
    "entrees",
  );
});

test("les dates d'audit sont localisées avec un repli pour une valeur invalide", () => {
  assert.notEqual(dateAuditLocale("2026-01-02T03:04:05Z"), "2026-01-02T03:04:05Z");
  assert.equal(dateAuditLocale("date-invalide"), "date-invalide");
  assert.equal(dateAuditLocale(null), "—");
});
