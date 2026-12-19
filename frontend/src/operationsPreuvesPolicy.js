const ROLES_OPERATION_F5 = new Set(["DEPOSANT", "ENQUETEUR"]);
const ROLES_LECTURE_GLOBALE_F5 = new Set(["AUDITEUR", "ADMINISTRATEUR"]);

export function peutDemanderF5(role) {
  return ROLES_OPERATION_F5.has(role);
}

export function peutDeciderF5(role) {
  return ROLES_OPERATION_F5.has(role);
}

export function peutLireGlobalementF5(role) {
  return ROLES_LECTURE_GLOBALE_F5.has(role);
}

export function peutAccederF5(session) {
  return Boolean(
    session?.active === true &&
      session?.charge?.portee === "COMPLETE" &&
      (peutDemanderF5(session?.role) || peutLireGlobalementF5(session?.role)),
  );
}
