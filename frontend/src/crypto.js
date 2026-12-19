function exigerWebCrypto() {
  if (!globalThis.crypto?.subtle) {
    throw new Error("WebCrypto indisponible (HTTPS ou localhost requis).");
  }
}

export function b64urlDecode(valeur) {
  let texte = valeur.replace(/-/g, "+").replace(/_/g, "/");
  while (texte.length % 4) texte += "=";
  const binaire = atob(texte);
  return Uint8Array.from(binaire, (caractere) => caractere.charCodeAt(0));
}

export function b64urlEncode(octets) {
  let binaire = "";
  octets.forEach((octet) => { binaire += String.fromCharCode(octet); });
  return btoa(binaire).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

function ouvrirStore() {
  if (!globalThis.indexedDB) {
    throw new Error("Le stockage sécurisé de clé n’est pas disponible dans ce navigateur.");
  }
  return new Promise((resolve, reject) => {
    const request = indexedDB.open("coffre-agent-keys-v1", 1);
    request.onupgradeneeded = () => request.result.createObjectStore("credentials", { keyPath: "id" });
    request.onerror = () => reject(request.error || new Error("Ouverture du coffre de clés impossible."));
    request.onsuccess = () => resolve(request.result);
  });
}

const indexedDbStore = {
  async put(id, value) {
    const db = await ouvrirStore();
    return new Promise((resolve, reject) => {
      const tx = db.transaction("credentials", "readwrite");
      tx.objectStore("credentials").put({ id, value });
      tx.oncomplete = () => { db.close(); resolve(); };
      tx.onerror = () => { db.close(); reject(tx.error || new Error("Écriture de clé impossible.")); };
    });
  },
  async get(id) {
    const db = await ouvrirStore();
    return new Promise((resolve, reject) => {
      const tx = db.transaction("credentials", "readonly");
      const request = tx.objectStore("credentials").get(id);
      request.onsuccess = () => resolve(request.result?.value ?? null);
      request.onerror = () => reject(request.error || new Error("Lecture de clé impossible."));
      tx.oncomplete = () => db.close();
    });
  },
  async delete(id) {
    const db = await ouvrirStore();
    return new Promise((resolve, reject) => {
      const tx = db.transaction("credentials", "readwrite");
      tx.objectStore("credentials").delete(id);
      tx.oncomplete = () => { db.close(); resolve(); };
      tx.onerror = () => { db.close(); reject(tx.error || new Error("Suppression de clé impossible.")); };
    });
  },
};

// Test-only adapter; production always uses IndexedDB structured-clone storage.
export function creerStoreMemoire() {
  const valeurs = new Map();
  return {
    put: async (id, value) => valeurs.set(id, value),
    get: async (id) => valeurs.get(id) ?? null,
    delete: async (id) => valeurs.delete(id),
  };
}

function storeOuDefaut(store) {
  return store || indexedDbStore;
}

export async function associerCleAgent(agentId, keyId, store) {
  if (!agentId?.trim() || !keyId) throw new Error("Identifiant d’agent ou de clé manquant.");
  await storeOuDefaut(store).put(`agent:${agentId.trim()}`, keyId);
}

export async function signerCaptures(nonceB64, visage, empreinte, agentId, store) {
  exigerWebCrypto();
  const stockage = storeOuDefaut(store);
  const keyId = await stockage.get(`agent:${agentId.trim()}`);
  if (!keyId) throw new Error("Aucune clé non-exportable n’est liée à cet agent sur ce navigateur.");
  const cle = await stockage.get(`key:${keyId}`);
  if (!cle || cle.extractable) throw new Error("Clé privée locale absente ou exportable; ré-enrôlez cet appareil.");
  const nonce = b64urlDecode(nonceB64);
  const hashVisage = new Uint8Array(await crypto.subtle.digest("SHA-256", visage));
  const hashEmpreinte = new Uint8Array(await crypto.subtle.digest("SHA-256", empreinte));
  const message = new Uint8Array(nonce.length + 66);
  let position = 0;
  message.set(nonce, position); position += nonce.length;
  message[position++] = 0x7c;
  message.set(hashVisage, position); position += hashVisage.length;
  message[position++] = 0x7c;
  message.set(hashEmpreinte, position);
  const signature = new Uint8Array(await crypto.subtle.sign("Ed25519", cle, message));
  return b64urlEncode(signature);
}

export async function signerNonce(nonceB64, agentId, store) {
  exigerWebCrypto();
  const stockage = storeOuDefaut(store);
  const keyId = await stockage.get(`agent:${agentId.trim()}`);
  if (!keyId) throw new Error("Aucune clé non-exportable n’est liée à cet agent sur ce navigateur.");
  const cle = await stockage.get(`key:${keyId}`);
  if (!cle || cle.extractable) throw new Error("Clé privée locale absente ou exportable; ré-enrôlez cet appareil.");
  const signature = new Uint8Array(await crypto.subtle.sign("Ed25519", cle, b64urlDecode(nonceB64)));
  return b64urlEncode(signature);
}

export async function genererPaireEd25519(store) {
  exigerWebCrypto();
  const paire = await crypto.subtle.generateKey({ name: "Ed25519" }, false, ["sign", "verify"]);
  const clePublique = b64urlEncode(new Uint8Array(await crypto.subtle.exportKey("raw", paire.publicKey)));
  const keyId = crypto.randomUUID();
  await storeOuDefaut(store).put(`key:${keyId}`, paire.privateKey);
  return { clePublique, keyId };
}
