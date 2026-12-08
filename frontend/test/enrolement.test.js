// Tests F1 (Nissrin) : génération des clés et appel de l'API d'enrôlement.
import test from "node:test";
import assert from "node:assert/strict";

import { agentsApi } from "../src/agentsApi.js";
import { b64urlDecode, genererPaireEd25519, signerNonce } from "../src/crypto.js";

const session = { jeton: "jwt-admin" };

test("la paire Ed25519 générée produit une clé publique et une graine de 32 octets", async () => {
  const { clePublique, graine } = await genererPaireEd25519();
  assert.equal(b64urlDecode(clePublique).length, 32);
  assert.equal(b64urlDecode(graine).length, 32);
});

test("la graine générée signe un défi vérifiable avec la clé publique envoyée", async () => {
  const { clePublique, graine } = await genererPaireEd25519();
  const nonce = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=";
  const signature = await signerNonce(nonce, graine);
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

test("l'enrôlement envoie le JWT, la clé publique et les captures, jamais la graine", async () => {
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
  assert.equal(requete.options.headers.Authorization, "Bearer jwt-admin");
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
