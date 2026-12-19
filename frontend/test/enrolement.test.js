// Tests F1 (Nissrin) : génération des clés et appel de l'API d'enrôlement.
import test from "node:test";
import assert from "node:assert/strict";

import { agentsApi } from "../src/agentsApi.js";
import { associerCleAgent, b64urlDecode, creerStoreMemoire, genererPaireEd25519, signerNonce } from "../src/crypto.js";

const session = { active: true, charge: { portee: "COMPLETE", role: "ADMINISTRATEUR" }, role: "ADMINISTRATEUR" };

test("la paire Ed25519 générée produit une clé publique de 32 octets et une clé privée non-exportable", async () => {
  const store = (await import("../src/crypto.js")).creerStoreMemoire();
  const { clePublique, keyId } = await genererPaireEd25519(store);
  assert.equal(b64urlDecode(clePublique).length, 32);
  assert.ok(keyId);
});

test("la graine générée signe un défi vérifiable avec la clé publique envoyée", async () => {
  const store = (await import("../src/crypto.js")).creerStoreMemoire();
  const { clePublique, keyId } = await genererPaireEd25519(store);
  const nonce = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=";
  await associerCleAgent("agent-1", keyId, store);
  const signature = await signerNonce(nonce, "agent-1", store);
  const cle = await crypto.subtle.importKey(
    "raw",
    b64urlDecode(clePublique),
    { name: "Ed25519" },
    false,
    ["verify"]
  );
  const valide = await crypto.subtle.verify(
    "Ed25519",
    cle,
    b64urlDecode(signature),
    b64urlDecode(nonce)
  );
  assert.equal(valide, true);
});

test("l'enrôlement envoie la session HttpOnly, la clé publique et les captures, jamais une graine", async () => {
  let requete;
  const fetchMock = async (url, options) => {
    requete = { url, options };
    return Response.json({ id: "agent-1", statut: "ACTIF" }, { status: 201 });
  };

  const resultat = await agentsApi.enroler(
    session,
    {
      pseudonyme: "enqueteur-07",
      role: "ENQUETEUR",
      dateFin: "",
      clePublique: "cle-publique",
      visages: [new Blob(["v1"]), new Blob(["v2"])],
      empreintes: [new Blob(["e1"])],
      graine: "ne-doit-pas-partir",
    },
    fetchMock
  );

  assert.equal(resultat.statut, "ACTIF");
  assert.equal(requete.url, "/agents");
  assert.equal(requete.options.method, "POST");
  assert.equal(requete.options.credentials, "same-origin");
  const corps = requete.options.body;
  assert.equal(corps.get("pseudonyme"), "enqueteur-07");
  assert.equal(corps.get("cle_publique"), "cle-publique");
  assert.equal(corps.getAll("visages").length, 2);
  assert.equal(corps.getAll("empreintes").length, 1);
  assert.equal(corps.has("date_fin_habilitation"), false);
  assert.equal(corps.has("graine"), false);
});

test("une erreur de l'API est remontée avec son message", async () => {
  const fetchMock = async () =>
    Response.json({ detail: "Qualité insuffisante (visage) : Aucun visage détecté" }, { status: 422 });
  await assert.rejects(
    agentsApi.enroler(
      session,
      { pseudonyme: "x", role: "ENQUETEUR", clePublique: "c", visages: [], empreintes: [] },
      fetchMock
    ),
    /Aucun visage détecté/
  );
});

// ------------------------------------------------------------------ F7
for (const [methode, action] of [
  ["suspendre", "suspension"],
  ["reactiver", "reactivation"],
  ["revoquer", "revocation"],
]) {
  test(`F7 : ${methode} appelle POST /agents/{id}/${action} avec une session HttpOnly`, async () => {
    let requete;
    const fetchMock = async (url, options) => {
      requete = { url, options };
      return Response.json({ id: "agent-1", statut: "X", preuves_a_reaffecter: [] });
    };
    await agentsApi[methode](session, "agent-1", fetchMock);
    assert.equal(requete.url, `/agents/agent-1/${action}`);
    assert.equal(requete.options.method, "POST");
    assert.equal(requete.options.credentials, "same-origin");
  });
}

test("F7 : un refus de l'API (agent déjà révoqué) est remonté", async () => {
  const fetchMock = async () => Response.json({ detail: "Agent déjà révoqué" }, { status: 409 });
  await assert.rejects(agentsApi.revoquer(session, "agent-1", fetchMock), /déjà révoqué/);
});
