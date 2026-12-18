import assert from "node:assert/strict";
import test from "node:test";

import { etatApresEchecVerification } from "../src/verificationPolicy.js";

test("un échec avant envoi de la requête conserve le défi courant", () => {
  const etat = etatApresEchecVerification({
    message: "Graine Ed25519 requise.",
    requeteEnvoyee: false,
  });
  assert.equal(etat.effacerDefi, false);
  assert.equal(etat.erreur, "Graine Ed25519 requise.");
});

test("un échec après envoi efface le défi et invite à en obtenir un nouveau", () => {
  const etat = etatApresEchecVerification({
    message: "Accès refusé",
    requeteEnvoyee: true,
  });
  assert.equal(etat.effacerDefi, true);
  assert.match(etat.erreur, /Accès refusé/);
  assert.match(etat.erreur, /nouveau défi/);
});
