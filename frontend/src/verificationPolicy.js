// Un défi (nonce) est à usage unique côté serveur. Dès qu'une requête de
// vérification a été envoyée, le client efface le défi même si la réponse est
// un refus, car le serveur a pu le consommer ; un nouveau défi est nécessaire.

export function etatApresEchecVerification({ message, requeteEnvoyee }) {
  if (!requeteEnvoyee) {
    return { effacerDefi: false, erreur: message };
  }
  return {
    effacerDefi: true,
    erreur: `${message} — obtenez un nouveau défi pour réessayer.`,
  };
}
