import assert from "node:assert/strict";
import test from "node:test";

import { verifierJournal } from "../src/auditApi.js";

test("la vérification transmet le jeton de session et retourne le rapport", async () => {
  const fetchOriginal = globalThis.fetch;
  let requete;
  globalThis.fetch = async (url, options) => {
    requete = { url, options };
    return { ok: true, json: async () => ({ valide: true, entrees_verifiees: 3 }) };
  };
  try {
    const resultat = await verifierJournal({ jeton: "jwt-test" });
    assert.equal(requete.url, "/audit/verification");
    assert.equal(requete.options.headers.Authorization, "Bearer jwt-test");
    assert.deepEqual(resultat, { valide: true, entrees_verifiees: 3 });
  } finally {
    globalThis.fetch = fetchOriginal;
  }
});

test("la vérification expose les refus de l'API", async () => {
  const fetchOriginal = globalThis.fetch;
  globalThis.fetch = async () => ({
    ok: false,
    json: async () => ({ detail: "Portée insuffisante" }),
  });
  try {
    await assert.rejects(
      verifierJournal({ jeton: "jwt-limite" }),
      /Portée insuffisante/,
    );
  } finally {
    globalThis.fetch = fetchOriginal;
  }
});
