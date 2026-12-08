export async function verifierJournal(session) {
  const response = await fetch("/audit/verification", {
    headers: { Authorization: `Bearer ${session?.jeton || ""}` },
  });
  const donnees = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(donnees.detail || "La vérification du journal a échoué.");
  }
  return donnees;
}
