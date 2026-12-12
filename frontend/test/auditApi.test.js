import assert from "node:assert/strict";
import test from "node:test";

import { listerEntreesAudit, verifierJournal } from "../src/auditApi.js";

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
    assert.equal(requete.options.method, "GET");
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

test("l'historique demande une page réelle avec le JWT et les paramètres", async () => {
  const fetchOriginal = globalThis.fetch;
  let requete;
  const page = {
    entrees: [{ id: 4, action: "DEPOT_PREUVE", agent_id: "agent-1" }],
    total: 8,
    limit: 2,
    offset: 4,
  };
  globalThis.fetch = async (url, options) => {
    requete = { url, options };
    return { ok: true, json: async () => page };
  };
  try {
    const resultat = await listerEntreesAudit(
      { jeton: "jwt-audit" },
      { limit: 2, offset: 4 },
    );
    assert.equal(requete.url, "/audit/entrees?limit=2&offset=4");
    assert.equal(requete.options.method, "GET");
    assert.equal(requete.options.headers.Authorization, "Bearer jwt-audit");
    assert.deepEqual(resultat, page);
  } finally {
    globalThis.fetch = fetchOriginal;
  }
});

test("les erreurs de consultation du journal remontent à l'écran", async () => {
  const fetchOriginal = globalThis.fetch;
  globalThis.fetch = async () => ({
    ok: false,
    status: 403,
    json: async () => ({ detail: "Rôle insuffisant" }),
  });
  try {
    await assert.rejects(
      listerEntreesAudit({ jeton: "jwt-limite" }),
      /Rôle insuffisant/,
    );
  } finally {
    globalThis.fetch = fetchOriginal;
  }
});
