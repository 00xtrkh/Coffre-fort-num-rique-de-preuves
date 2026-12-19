import assert from "node:assert/strict";
import test from "node:test";

import {
  CLE_SESSION,
  chargerSession,
  effacerSession,
  enregistrerSession,
  libellePortee,
  pagesPourSession,
  peutAdministrerAgents,
  peutConsulterPreuves,
  peutDeposerPreuves,
  peutValiderAlternatif,
  sessionValide,
} from "../src/sessionPolicy.js";

const MAINTENANT = 1_800_000_000_000;

function memoire() {
  const donnees = new Map();
  return {
    getItem: (cle) => (donnees.has(cle) ? donnees.get(cle) : null),
    setItem: (cle, valeur) => {
      donnees.set(cle, String(valeur));
    },
    removeItem: (cle) => {
      donnees.delete(cle);
    },
  };
}

function session(role, portee) {
  return {
    role,
    pseudonyme: "agent-test",
    active: true,
    expireDans: 300,
    expireA: MAINTENANT + 300_000,
    charge: {
      sub: "agent-1",
      role,
      portee,
      exp: Math.floor((MAINTENANT + 300_000) / 1000),
    },
  };
}

function ids(pages) {
  return pages.map((page) => page.id).join(",");
}

test("une session valide est enregistrée dans le stockage de l'onglet puis restaurée", () => {
  const stockage = memoire();
  const brute = {
    active: true,
    role: "DEPOSANT",
    pseudonyme: "deposant-1",
    agentId: "agent-1",
    portee: "COMPLETE",
    expireDans: 300,
    expireA: MAINTENANT + 300_000,
    charge: { sub: "agent-1", role: "DEPOSANT", portee: "COMPLETE", exp: Math.floor((MAINTENANT + 300_000) / 1000) },
  };
  const enregistree = enregistrerSession(brute, stockage, MAINTENANT);
  assert.ok(enregistree);
  assert.equal(enregistree.expireA, MAINTENANT + 300_000);
  assert.equal(JSON.parse(stockage.getItem(CLE_SESSION)).active, true);
  const restauree = chargerSession(stockage, MAINTENANT + 1000);
  assert.equal(restauree?.active, true);
  assert.equal(restauree.role, "DEPOSANT");
  assert.equal(restauree.charge.portee, "COMPLETE");
  effacerSession(stockage);
  assert.equal(stockage.getItem(CLE_SESSION), null);
});

test("une session expirée, mal formée ou incohérente est refusée et effacée", () => {
  const stockage = memoire();
  const expiree = { ...session("DEPOSANT", "COMPLETE"), expireA: MAINTENANT - 1 };
  stockage.setItem(CLE_SESSION, JSON.stringify(expiree));
  assert.equal(chargerSession(stockage, MAINTENANT), null);
  assert.equal(stockage.getItem(CLE_SESSION), null);

  const incoherente = session("DEPOSANT", "COMPLETE");
  incoherente.charge.role = "ADMINISTRATEUR";
  assert.equal(sessionValide(incoherente, MAINTENANT), false);
  stockage.setItem(CLE_SESSION, JSON.stringify(incoherente));
  assert.equal(chargerSession(stockage, MAINTENANT), null);

  stockage.setItem(CLE_SESSION, "{invalide");
  assert.equal(chargerSession(stockage, MAINTENANT), null);
  assert.equal(stockage.getItem(CLE_SESSION), null);
});

test("sans durée explicite, l'expiration est déduite de la charge JWT", () => {
  const brute = {
    active: true,
    role: "ENQUETEUR",
    pseudonyme: "enqueteur-1",
    agentId: "a1",
    portee: "COMPLETE",
    charge: { sub: "a1", role: "ENQUETEUR", portee: "COMPLETE", exp: 2_000 },
  };
  const enregistree = enregistrerSession(brute, memoire(), 1_000);
  assert.equal(enregistree.expireA, 2_000_000);
});

test("la navigation publique ne montre que les écrans accessibles sans session", () => {
  assert.equal(ids(pagesPourSession(null, MAINTENANT)), "biometrie,portail,degrade");
  const expiree = { ...session("ADMINISTRATEUR", "COMPLETE"), expireA: MAINTENANT - 1 };
  assert.equal(
    ids(pagesPourSession(expiree, MAINTENANT)),
    "biometrie,portail,degrade",
  );
});

test("la navigation suit le rôle et la portée de la session active", () => {
  const deposantComplet = session("DEPOSANT", "COMPLETE");
  assert.equal(
    ids(pagesPourSession(deposantComplet, MAINTENANT)),
    "biometrie,portail,degrade,preuves,f5",
  );
  assert.equal(peutDeposerPreuves(deposantComplet), true);
  assert.equal(peutValiderAlternatif(deposantComplet), true);

  const enqueteurComplet = session("ENQUETEUR", "COMPLETE");
  assert.equal(
    ids(pagesPourSession(enqueteurComplet, MAINTENANT)),
    "biometrie,portail,degrade,preuves,f5",
  );
  assert.equal(peutDeposerPreuves(enqueteurComplet), false);
  assert.equal(peutValiderAlternatif(enqueteurComplet), true);

  const adminComplet = session("ADMINISTRATEUR", "COMPLETE");
  assert.equal(
    ids(pagesPourSession(adminComplet, MAINTENANT)),
    "biometrie,portail,enrolement,dossiers,degrade,f5,audit",
  );
  assert.equal(peutAdministrerAgents(adminComplet), true);
  assert.equal(peutConsulterPreuves(adminComplet), false);

  const auditeurComplet = session("AUDITEUR", "COMPLETE");
  assert.equal(
    ids(pagesPourSession(auditeurComplet, MAINTENANT)),
    "biometrie,portail,degrade,f5,audit",
  );
  assert.equal(peutAdministrerAgents(auditeurComplet), false);
  assert.equal(peutValiderAlternatif(auditeurComplet), false);
});

test("une session F8 de portée consultation ne garde que la consultation des preuves", () => {
  const consulte = session("DEPOSANT", "CONSULTATION");
  assert.equal(
    ids(pagesPourSession(consulte, MAINTENANT)),
    "biometrie,portail,degrade,preuves",
  );
  assert.equal(peutDeposerPreuves(consulte), false);
  assert.equal(peutValiderAlternatif(consulte), false);
  assert.equal(libellePortee(consulte), "consultation");

  const adminConsulte = session("ADMINISTRATEUR", "CONSULTATION");
  assert.equal(
    ids(pagesPourSession(adminConsulte, MAINTENANT)),
    "biometrie,portail,degrade",
  );
  assert.equal(peutAdministrerAgents(adminConsulte), false);
  assert.equal(libellePortee(adminConsulte), "consultation");

  const auditeurConsulte = session("AUDITEUR", "CONSULTATION");
  assert.equal(
    ids(pagesPourSession(auditeurConsulte, MAINTENANT)),
    "biometrie,portail,degrade",
  );
});
