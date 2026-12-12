const DESCRIPTIONS_EVENEMENTS = Object.freeze({
  ENROLEMENT: "Création d’un agent",
  SUSPENSION: "Suspension d’un agent",
  REACTIVATION: "Réactivation d’un agent",
  REVOCATION: "Révocation d’un agent",
  AUTH_OK: "Connexion réussie",
  AUTH_REFUS: "Échec d’authentification",
  AUTH_REJEU: "Tentative de rejeu détectée",
  DEPOT_PREUVE: "Dépôt d’une preuve",
  CONSULTATION: "Consultation d’une preuve",
  ALERTE_INTEGRITE: "Alerte d’intégrité sur une preuve",
  AUDIT_VERIFICATION: "Vérification de la chaîne d’audit",
  ACCES_ALTERNATIF_DEMANDE: "Demande d’accès alternatif",
  ACCES_ALTERNATIF_VALIDATION: "Décision sur un accès alternatif",
  ACCES_ALTERNATIF_REFUS: "Refus d’accès alternatif",
  ACCES_ALTERNATIF_OK: "Accès alternatif réussi",
  DEMANDE_TRANSFERT: "Demande de transfert",
  DEMANDE_EXPORT: "Demande d’export",
  APPROBATION_TRANSFERT: "Transfert approuvé",
  APPROBATION_EXPORT: "Export approuvé",
  REFUS_TRANSFERT: "Transfert refusé",
  REFUS_EXPORT: "Export refusé",
  INTEGRITE_TRANSFERT_OK: "Intégrité vérifiée avant transfert",
  ALERTE_INTEGRITE_TRANSFERT: "Alerte d’intégrité avant transfert",
  ECHEC_INTEGRITE_TRANSFERT: "Transfert bloqué après échec d’intégrité",
  TRANSFERT_EXECUTE: "Transfert exécuté",
  EXPORT_EXECUTE: "Export exécuté",
  ECHEC_TRANSFERT: "Échec du transfert",
  ECHEC_EXPORT: "Échec de l’export",
  ECHEC_INTEGRITE_EXPORT: "Export bloqué après échec d’intégrité",
  DEMANDE_EXPIREE: "Demande expirée",
});

export function descriptionEvenement(action) {
  return DESCRIPTIONS_EVENEMENTS[action] || action || "Événement inconnu";
}

export function dateAuditLocale(valeur) {
  if (!valeur) return "—";
  const date = new Date(valeur);
  return Number.isNaN(date.getTime()) ? valeur : date.toLocaleString();
}

export function etatHistorique({ chargement, erreur, entrees }) {
  if (entrees.length > 0) return "entrees";
  if (chargement) return "chargement";
  if (erreur) return "erreur";
  return "vide";
}
