import assert from "node:assert/strict";
import test from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

function session(role, portee, charge = {}) {
  return {
    role,
    pseudonyme: "agent-test",
    jeton: "jwt-test",
    expireDans: 300,
    expireA: Date.now() + 300_000,
    portee,
    charge: { sub: "agent-1", role, portee, ...charge },
  };
}

test("les écrans reflètent la session restaurée et les restrictions de rôle/portée", async (t) => {
  const vite = await createServer({
    configFile: "./vite.config.js",
    server: { middlewareMode: true },
    appType: "custom",
    logLevel: "silent",
  });
  t.after(() => vite.close());

  const { default: App } = await vite.ssrLoadModule("/src/App.jsx");
  const { default: AuthentificationBiometrie } = await vite.ssrLoadModule(
    "/src/AuthentificationBiometrie.jsx",
  );
  const { default: ModeDegrade } = await vite.ssrLoadModule("/src/ModeDegrade.jsx");
  const { default: Enrolement } = await vite.ssrLoadModule("/src/Enrolement.jsx");
  const { default: Preuves } = await vite.ssrLoadModule("/src/Preuves.jsx");
  const { default: OperationsPreuves } = await vite.ssrLoadModule(
    "/src/OperationsPreuves.jsx",
  );

  const app = renderToStaticMarkup(createElement(App));
  assert.match(app, /Navigation principale/);
  assert.match(app, /Biométrie/);
  assert.match(app, /Mode dégradé/);
  assert.doesNotMatch(app, /Enrôlement/);
  assert.doesNotMatch(app, /Preuves/);
  assert.doesNotMatch(app, /Transfert &amp; export/);
  assert.doesNotMatch(app, /Vérification audit/);

  const auth = renderToStaticMarkup(
    createElement(AuthentificationBiometrie, {
      session: session("DEPOSANT", "COMPLETE"),
      onSession() {},
    }),
  );
  assert.match(auth, /Active/);
  assert.match(auth, /agent-test/);
  assert.match(auth, /jwt-test/);

  const restreinte = session("DEPOSANT", "CONSULTATION", {
    acces_alternatif: true,
  });
  const degrade = renderToStaticMarkup(
    createElement(ModeDegrade, { session: restreinte, onSession() {} }),
  );
  assert.match(degrade, /Restreinte/);
  assert.match(degrade, /agent-test/);
  assert.match(degrade, /jwt-test/);
  const degradePorteeSeule = renderToStaticMarkup(
    createElement(ModeDegrade, {
      session: session("DEPOSANT", "CONSULTATION"),
      onSession() {},
    }),
  );
  assert.match(degradePorteeSeule, /Restreinte/);
  const degradeAccesAlt = renderToStaticMarkup(
    createElement(ModeDegrade, {
      session: session("DEPOSANT", "COMPLETE", { acces_alternatif: true }),
      onSession() {},
    }),
  );
  assert.match(degradeAccesAlt, /Restreinte/);
  const degradeComplet = renderToStaticMarkup(
    createElement(ModeDegrade, {
      session: session("DEPOSANT", "COMPLETE"),
      onSession() {},
    }),
  );
  assert.match(degradeComplet, /Aucune session restreinte/);

  const adminConsulte = renderToStaticMarkup(
    createElement(Enrolement, {
      session: session("ADMINISTRATEUR", "CONSULTATION"),
    }),
  );
  assert.match(adminConsulte, /Accès réservé/);
  const adminComplet = renderToStaticMarkup(
    createElement(Enrolement, {
      session: session("ADMINISTRATEUR", "COMPLETE"),
    }),
  );
  assert.match(adminComplet, /Enrôler/);

  const depose = renderToStaticMarkup(
    createElement(Preuves, { session: session("DEPOSANT", "COMPLETE") }),
  );
  assert.match(depose, /Déposer une preuve/);
  const consulte = renderToStaticMarkup(
    createElement(Preuves, { session: restreinte }),
  );
  assert.match(consulte, /Preuves disponibles/);
  assert.doesNotMatch(consulte, /Déposer une preuve/);
  const auditeurPreuves = renderToStaticMarkup(
    createElement(Preuves, { session: session("AUDITEUR", "COMPLETE") }),
  );
  assert.match(auditeurPreuves, /Accès réservé/);

  const f5Consulte = renderToStaticMarkup(
    createElement(OperationsPreuves, { session: restreinte }),
  );
  assert.match(f5Consulte, /Session complète requise/);
  const f5Auditeur = renderToStaticMarkup(
    createElement(OperationsPreuves, { session: session("AUDITEUR", "COMPLETE") }),
  );
  assert.doesNotMatch(f5Auditeur, /Session complète requise/);
  assert.match(f5Auditeur, /Transfert et export/);
});
