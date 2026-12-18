const PREFIXE_PKCS8_ED25519 = new Uint8Array([
  0x30, 0x2e, 0x02, 0x01, 0x00, 0x30, 0x05, 0x06, 0x03, 0x2b, 0x65, 0x70, 0x04,
  0x22, 0x04, 0x20,
]);

export function b64urlDecode(valeur) {
  let texte = valeur.replace(/-/g, "+").replace(/_/g, "/");
  while (texte.length % 4) texte += "=";
  const binaire = atob(texte);
  const octets = new Uint8Array(binaire.length);
  for (let i = 0; i < binaire.length; i++) octets[i] = binaire.charCodeAt(i);
  return octets;
}

export function b64urlEncode(octets) {
  let binaire = "";
  octets.forEach((octet) => {
    binaire += String.fromCharCode(octet);
  });
  return btoa(binaire).replace(/\+/g, "-").replace(/\//g, "_");
}

async function importerCleEd25519(graineB64) {
  if (!globalThis.crypto?.subtle) {
    throw new Error("WebCrypto indisponible (HTTPS ou localhost requis).");
  }
  const graine = b64urlDecode(graineB64.trim());
  if (graine.length !== 32) {
    throw new Error("La graine Ed25519 doit contenir 32 octets.");
  }
  const pkcs8 = new Uint8Array(PREFIXE_PKCS8_ED25519.length + graine.length);
  pkcs8.set(PREFIXE_PKCS8_ED25519, 0);
  pkcs8.set(graine, PREFIXE_PKCS8_ED25519.length);
  return crypto.subtle.importKey("pkcs8", pkcs8, { name: "Ed25519" }, false, [
    "sign",
  ]);
}

async function messageASigner(nonceB64, visage, empreinte) {
  const nonce = b64urlDecode(nonceB64);
  const empreinteVisage = new Uint8Array(
    await crypto.subtle.digest("SHA-256", visage)
  );
  const empreinteEmpreinte = new Uint8Array(
    await crypto.subtle.digest("SHA-256", empreinte)
  );
  const separateur = new Uint8Array([0x7c]);
  const total =
    nonce.length + 1 + empreinteVisage.length + 1 + empreinteEmpreinte.length;
  const message = new Uint8Array(total);
  let position = 0;
  message.set(nonce, position);
  position += nonce.length;
  message.set(separateur, position);
  position += 1;
  message.set(empreinteVisage, position);
  position += empreinteVisage.length;
  message.set(separateur, position);
  position += 1;
  message.set(empreinteEmpreinte, position);
  return message;
}

export async function signerCaptures(nonceB64, visage, empreinte, graineB64) {
  const cle = await importerCleEd25519(graineB64);
  const message = await messageASigner(nonceB64, visage, empreinte);
  const signature = new Uint8Array(
    await crypto.subtle.sign("Ed25519", cle, message)
  );
  return b64urlEncode(signature);
}

export async function signerNonce(nonceB64, graineB64) {
  const cle = await importerCleEd25519(graineB64);
  const nonce = b64urlDecode(nonceB64);
  const signature = new Uint8Array(
    await crypto.subtle.sign("Ed25519", cle, nonce)
  );
  return b64urlEncode(signature);
}

export function decoderChargeJwt(jeton) {
  const charge = jeton.split(".")[1];
  if (!charge) throw new Error("JWT illisible.");
  const octets = b64urlDecode(charge);
  return JSON.parse(new TextDecoder().decode(octets));
}

/**
 * F1 : génère la paire de clés Ed25519 de l'agent sur son propre poste.
 * Seule la clé publique est transmise à l'administrateur ; la graine
 * (clé privée) reste dans le navigateur de l'agent et n'est jamais envoyée à l'API.
 */
export async function genererPaireEd25519() {
  if (!globalThis.crypto?.subtle) {
    throw new Error("WebCrypto indisponible (HTTPS ou localhost requis).");
  }
  const paire = await crypto.subtle.generateKey({ name: "Ed25519" }, true, [
    "sign",
    "verify",
  ]);
  const publique = new Uint8Array(
    await crypto.subtle.exportKey("raw", paire.publicKey)
  );
  const pkcs8 = new Uint8Array(
    await crypto.subtle.exportKey("pkcs8", paire.privateKey)
  );
  // Le PKCS#8 Ed25519 se termine par la graine de 32 octets.
  const graine = pkcs8.slice(pkcs8.length - 32);
  return { clePublique: b64urlEncode(publique), graine: b64urlEncode(graine) };
}
