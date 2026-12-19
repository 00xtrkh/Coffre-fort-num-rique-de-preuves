import test from "node:test";
import assert from "node:assert/strict";

import { operationsPreuvesApi } from "../src/operationsPreuvesApi.js";
import {
  peutAccederF5,
  peutDeciderF5,
  peutDemanderF5,
  peutLireGlobalementF5,
} from "../src/operationsPreuvesPolicy.js";

const session = { active: true, charge: { portee: "COMPLETE", role: "DEPOSANT" }, role: "DEPOSANT" };

test("l’interface autorise les demandes F5 aux déposants et enquêteurs détenteurs", () => {
  assert.equal(peutDemanderF5("DEPOSANT"), true);
  assert.equal(peutDemanderF5("ENQUETEUR"), true);
  assert.equal(peutDemanderF5("AUDITEUR"), false);
  assert.equal(peutDemanderF5("ADMINISTRATEUR"), false);
});

test("l’accès F5 exige une portée complète et un rôle autorisé", () => {
  for (const role of ["DEPOSANT", "ENQUETEUR", "AUDITEUR", "ADMINISTRATEUR"]) {
    assert.equal(
      peutAccederF5({ active: true, role, charge: { portee: "COMPLETE" } }),
      true,
    );
    assert.equal(
      peutAccederF5({ active: true, role, charge: { portee: "CONSULTATION" } }),
      false,
    );
  }
  assert.equal(
    peutAccederF5({ active: true, role: "INCONNU", charge: { portee: "COMPLETE" } }),
    false,
  );
  assert.equal(peutAccederF5(null), false);
  assert.equal(peutDeciderF5("DEPOSANT"), true);
  assert.equal(peutDeciderF5("AUDITEUR"), false);
  assert.equal(peutLireGlobalementF5("ADMINISTRATEUR"), true);
  assert.equal(peutLireGlobalementF5("ENQUETEUR"), false);
});

test("une demande transfère le motif et les identifiants métier avec le JWT", async () => {
  let requete;
  const fetchMock = async (url, options) => {
    requete = { url, options };
    return Response.json({ id: "req-1" }, { status: 201 });
  };

  await operationsPreuvesApi.demanderTransfert(
    session,
    { preuve_id: "preuve-1", destinataire_id: "agent-2", motif: "motif" },
    fetchMock,
  );

  assert.equal(requete.url, "/operations-preuves/transferts");
  assert.equal(requete.options.method, "POST");
  assert.equal(requete.options.credentials, "same-origin");
  assert.deepEqual(JSON.parse(requete.options.body), {
    preuve_id: "preuve-1",
    destinataire_id: "agent-2",
    motif: "motif",
  });
  assert.equal("demandeur_id" in JSON.parse(requete.options.body), false);
});

test("les erreurs API sont remontées à l'interface", async () => {
  const fetchMock = async () => Response.json({ detail: "Portée insuffisante" }, { status: 403 });
  await assert.rejects(
    operationsPreuvesApi.tableauDeBord(session, fetchMock),
    /Portée insuffisante/,
  );
});

test("un export renvoie le Blob et le nom fourni par le serveur", async () => {
  const contenu = new Blob(["archive"]);
  let optionsRecues;
  const fetchMock = async (_url, options) => {
    optionsRecues = options;
    return new Response(contenu, {
      status: 200,
      headers: { "Content-Disposition": "attachment; filename*=UTF-8''export-preuve-1.zip" },
    });
  };
  const resultat = await operationsPreuvesApi.executerExport(session, "req/1", fetchMock);
  assert.equal(optionsRecues.method, "POST");
  assert.equal(optionsRecues.credentials, "same-origin");
  assert.equal(resultat.filename, "export-preuve-1.zip");
  assert.equal(await resultat.blob.text(), "archive");
});
