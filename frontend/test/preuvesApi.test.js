import test from "node:test";
import assert from "node:assert/strict";

import { preuvesApi } from "../src/preuvesApi.js";

const session = { jeton: "jwt-preuve" };

test("la liste des preuves utilise la session HttpOnly", async () => {
  let requete;
  const fetchMock = async (url, options) => {
    requete = { url, options };
    return Response.json([{ id: "preuve-1", statut: "INTEGRE" }]);
  };

  const liste = await preuvesApi.lister(session, fetchMock);
  assert.equal(requete.url, "/preuves?limit=50&offset=0");
  assert.equal(requete.options.credentials, "same-origin");
  assert.equal(liste[0].id, "preuve-1");
});

test("le dépôt multipart garde le boundary du navigateur", async () => {
  let requete;
  const fichier = new File(["evidence"], "preuve.txt", { type: "text/plain" });
  const fetchMock = async (url, options) => {
    requete = { url, options };
    return Response.json({ id: "preuve-1", hash_sha256: "abc" }, { status: 201 });
  };

  const recu = await preuvesApi.deposer(session, "00000000-0000-4000-8000-000000000001", fichier, fetchMock);
  assert.equal(requete.url, "/preuves");
  assert.equal(requete.options.method, "POST");
  assert.equal(requete.options.credentials, "same-origin");
  assert.equal(requete.options.headers["Content-Type"], undefined);
  assert.equal(requete.options.body.get("fichier").name, "preuve.txt");
  assert.equal(requete.options.body.get("dossier_id"), "00000000-0000-4000-8000-000000000001");
  assert.equal(recu.hash_sha256, "abc");
});

test("la consultation renvoie le Blob et décode le nom du fichier", async () => {
  let requete;
  const fetchMock = async (url, options) => {
    requete = { url, options };
    return new Response(new Blob(["plain evidence"]), {
      headers: {
        "Content-Disposition": "attachment; filename=\"preuve.bin\"; filename*=UTF-8''rapport%20%C3%A9t%C3%A9.pdf",
      },
    });
  };

  const resultat = await preuvesApi.consulter(session, "preuve/1", fetchMock);
  assert.equal(requete.url, "/preuves/preuve%2F1");
  assert.equal(requete.options.credentials, "same-origin");
  assert.equal(resultat.filename, "rapport été.pdf");
  assert.equal(await resultat.blob.text(), "plain evidence");
});

test("une alerte d'intégrité est remontée par l'API", async () => {
  const fetchMock = async () => Response.json({ detail: "ALERTE_INTEGRITE" }, { status: 409 });
  await assert.rejects(
    preuvesApi.consulter(session, "preuve-1", fetchMock),
    /ALERTE_INTEGRITE/,
  );
});
