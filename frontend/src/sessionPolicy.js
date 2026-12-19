// Browser sessions retain only non-secret display metadata. The credential is
// carried by a same-origin HttpOnly cookie and is never exposed to JavaScript.
import { peutAccederF5 } from "./operationsPreuvesPolicy.js";

export const CLE_SESSION = "coffre-fort.session-metadata.v2";

const PORTEES_CONNUES = new Set(["COMPLETE", "CONSULTATION"]);
const ROLES_PREUVES = new Set(["DEPOSANT", "ENQUETEUR"]);
const ROLES_AUDIT = new Set(["AUDITEUR", "ADMINISTRATEUR"]);
const PAGE_BIOMETRIE = { id: "biometrie", titre: "Authentification", icone: "fingerprint" };
const PAGE_PORTAIL = { id: "portail", titre: "Portail agent", icone: "key" };
const PAGE_ENROLEMENT = { id: "enrolement", titre: "Enrôlement", icone: "user" };
const PAGE_DOSSIERS = { id: "dossiers", titre: "Dossiers", icone: "folder" };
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

function chargeDepuisReponse(session) {
  if (session?.charge && typeof session.charge === "object" && session.charge.sub) {
    const exp = Number(session.charge.exp);
    if (Number.isFinite(exp) && exp > 0) return session.charge;
  }
  const expiration = session?.expireA || session?.expire_a;
  const agentId = session?.agentId || session?.agent_id;
  const portee = session?.portee;
  const exp = Number.isFinite(Date.parse(expiration))
    ? Math.floor(Date.parse(expiration) / 1000)
    : null;
  if (!agentId || !session?.role || !portee || !exp) return null;
  return {
    sub: agentId,
    role: session.role,
    portee: session.portee,
    exp,
    acces_alternatif: session.portee === "CONSULTATION",
  };
}

export function normaliserSession(session, maintenant = Date.now()) {
  if (!session || typeof session !== "object") return null;
  const charge = chargeDepuisReponse(session);
  if (!charge) return null;
  const expireA = Number.isFinite(Number(session.expireA))
    ? Number(session.expireA)
    : Number(charge.exp) * 1000;
  if (!Number.isFinite(expireA) || expireA <= maintenant) return null;
  return {
    active: true,
    role: session.role || charge.role,
    pseudonyme: typeof session.pseudonyme === "string" ? session.pseudonyme : "",
    agentId: session.agentId || charge.sub,
    portee: session.portee || charge.portee,
    expireDans: Number(session.expireDans ?? session.expire_dans) || Math.max(0, Math.floor((expireA - maintenant) / 1000)),
    expireA,
    charge,
  };
}

export function sessionValide(session, maintenant = Date.now()) {
  const n = normaliserSession(session, maintenant);
  return Boolean(
    n &&
      typeof n.role === "string" &&
      n.role.length > 0 &&
      typeof n.agentId === "string" &&
      n.agentId.length > 0 &&
      PORTEES_CONNUES.has(n.charge.portee) &&
      n.charge.role === n.role &&
      n.expireA > maintenant,
  );
}

export function enregistrerSession(session, stockage = stockageSession(), maintenant = Date.now()) {
  const normalisee = normaliserSession(session, maintenant);
  if (!normalisee || !sessionValide(normalisee, maintenant)) return null;
  // The token is intentionally never serialized in browser storage.
  const metadata = { ...normalisee };
  delete metadata.jeton;
  try {
    stockage?.setItem(CLE_SESSION, JSON.stringify(metadata));
  } catch {
    // The HttpOnly cookie remains the source of authentication.
  }
  return normalisee;
}

export function chargerSession(stockage = stockageSession(), maintenant = Date.now()) {
  if (!stockage) return null;
  try {
    const raw = stockage.getItem(CLE_SESSION);
    if (!raw) return null;
    const metadata = JSON.parse(raw);
    const normalisee = normaliserSession(metadata, maintenant);
    if (!normalisee || !sessionValide(normalisee, maintenant)) {
      effacerSession(stockage);
      return null;
    }
    return normalisee;
  } catch {
    effacerSession(stockage);
    return null;
  }
}

export function effacerSession(stockage = stockageSession()) {
  try {
    stockage?.removeItem(CLE_SESSION);
  } catch {
    // Nothing to remove when storage is unavailable.
  }
}

export function estSessionComplete(session) {
  return Boolean(sessionValide(session) && session?.charge?.portee === "COMPLETE");
}

export function peutAdministrerAgents(session) {
  return estSessionComplete(session) && session?.role === "ADMINISTRATEUR";
}

export function peutConsulterPreuves(session) {
  return Boolean(sessionValide(session) && ROLES_PREUVES.has(session.role));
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
  if (peutAdministrerAgents(session)) pages.push(PAGE_ENROLEMENT, PAGE_DOSSIERS);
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
