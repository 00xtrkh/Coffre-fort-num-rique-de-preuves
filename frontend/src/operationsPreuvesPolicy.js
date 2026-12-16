const ROLES_DEMANDE_F5 = new Set(["DEPOSANT", "ENQUETEUR"]);

export function peutDemanderF5(role) {
  return ROLES_DEMANDE_F5.has(role);
}
