// F2/F8 : persistance de session par onglet et navigation selon rôle/portée.

import { peutAccederF5 } from "./operationsPreuvesPolicy.js";

export const CLE_SESSION = "coffre-fort.session.v1";

const PORTEES_CONNUES = new Set(["COMPLETE", "CONSULTATION"]);
const ROLES_PREUVES = new Set(["DEPOSANT", "ENQUETEUR"]);
const ROLES_AUDIT = new Set(["AUDITEUR", "ADMINISTRATEUR"]);

const PAGE_BIOMETRIE = { id: "biometrie", titre: "Biométrie", icone: "fingerprint" };
const PAGE_PORTAIL = { id: "portail", titre: "Portail agent", icone: "key" };
const PAGE_ENROLEMENT = { id: "enrolement", titre: "Enrôlement", icone: "user" };
const PAGE_DEGRADE = { id: "degrade", titre: "Mode dégradé", icone: "lock" };
const PAGE_PREUVES = { id: "preuves", titre: "Preuves", icone: "shield" };
const PAGE_F5 = { id: "f5", titre: "Transfert et export", icone: "download" };
const PAGE_AUDIT = { id: "audit", titre: "Vérification audit", icone: "activity" };

function stockageSession() {
  try {
    return typeof window !== "undefined" ? window.sessionStorage : null;
  } catch {
    return null;
  }
}

function dureeSecondes(session) {
  const brute = session?.expireDans ?? session?.expire_dans;
  const duree = Number(brute);
  return Number.isFinite(duree) && duree > 0 ? duree : null;
}

function expirationDepuisJwt(session) {
  const exp = Number(session?.charge?.exp);
  return Number.isFinite(exp) && exp > 0 ? exp * 1000 : null;
}

export function normaliserSession(session, maintenant = Date.now()) {
  if (
    !session ||
    typeof session !== "object" ||
    typeof session.jeton !== "string" ||
    !session.jeton
  ) {
    return null;
  }
  const duree = dureeSecondes(session);
  let expireA = Number(session.expireA);
  if (!Number.isFinite(expireA) || expireA <= 0) {
    expireA = duree !== null ? maintenant + duree * 1000 : expirationDepuisJwt(session);
  }
  if (!Number.isFinite(expireA) || expireA <= 0) return null;
  return {
    ...session,
    ...(duree !== null ? { expireDans: duree } : {}),
    expireA,
  };
}

export function sessionValide(session, maintenant = Date.now()) {
  if (!session || typeof session !== "object") return false;
  if (typeof session.jeton !== "string" || !session.jeton) return false;
  if (typeof session.role !== "string" || !session.role) return false;
  if (typeof session.pseudonyme !== "string") return false;
  if (!session.charge || typeof session.charge !== "object") return false;
  if (typeof session.charge.sub !== "string" || !session.charge.sub) return false;
  if (!PORTEES_CONNUES.has(session.charge.portee)) return false;
  if (session.charge.role !== session.role) return false;
  if (typeof session.portee === "string" && session.portee !== session.charge.portee) {
    return false;
  }
  const expireA = Number(session.expireA);
  return Number.isFinite(expireA) && expireA > maintenant;
}

export function enregistrerSession(
  session,
  stockage = stockageSession(),
  maintenant = Date.now(),
) {
  const normalisee = normaliserSession(session, maintenant);
  if (!normalisee || !sessionValide(normalisee, maintenant)) return null;
  try {
    stockage?.setItem(CLE_SESSION, JSON.stringify(normalisee));
  } catch {
    // Le stockage peut être indisponible ou plein ; la session reste active
    // dans l'onglet courant.
  }
  return normalisee;
}

export function chargerSession(stockage = stockageSession(), maintenant = Date.now()) {
  if (!stockage) return null;
  let donnees;
  try {
    const brut = stockage.getItem(CLE_SESSION);
    if (!brut) return null;
    donnees = JSON.parse(brut);
  } catch {
    effacerSession(stockage);
    return null;
  }
  if (!sessionValide(donnees, maintenant)) {
    effacerSession(stockage);
    return null;
  }
  return donnees;
}

export function effacerSession(stockage = stockageSession()) {
  try {
    stockage?.removeItem(CLE_SESSION);
  } catch {
    // Rien à effacer si le stockage est inaccessible.
  }
}

export function estSessionComplete(session) {
  return Boolean(session?.jeton && session?.charge?.portee === "COMPLETE");
}

export function peutAdministrerAgents(session) {
  return estSessionComplete(session) && session?.role === "ADMINISTRATEUR";
}

export function peutConsulterPreuves(session) {
  return Boolean(
    session?.jeton &&
      ROLES_PREUVES.has(session?.role) &&
      PORTEES_CONNUES.has(session?.charge?.portee),
  );
}

export function peutDeposerPreuves(session) {
  return estSessionComplete(session) && session?.role === "DEPOSANT";
}

export function peutValiderAlternatif(session) {
  return estSessionComplete(session) && ROLES_PREUVES.has(session?.role);
}

export function estAuditeurComplet(session) {
  return estSessionComplete(session) && ROLES_AUDIT.has(session?.role);
}

export function pagesPourSession(session, maintenant = Date.now()) {
  const pages = [PAGE_BIOMETRIE, PAGE_PORTAIL];
  if (!sessionValide(session, maintenant)) {
    pages.push(PAGE_DEGRADE);
    return pages;
  }
  if (peutAdministrerAgents(session)) pages.push(PAGE_ENROLEMENT);
  pages.push(PAGE_DEGRADE);
  if (peutConsulterPreuves(session)) pages.push(PAGE_PREUVES);
  if (peutAccederF5(session)) pages.push(PAGE_F5);
  if (estAuditeurComplet(session)) pages.push(PAGE_AUDIT);
  return pages;
}

export function libellePortee(session) {
  const portee = session?.charge?.portee;
  if (portee === "COMPLETE") return "complète";
  if (portee === "CONSULTATION") return "consultation";
  return "inconnue";
}
