import { useCallback, useEffect, useRef, useState } from "react";

import { preuvesApi } from "./preuvesApi.js";
import { dossiersApi } from "./dossiersApi.js";
import { peutConsulterPreuves, peutDeposerPreuves } from "./sessionPolicy.js";
import {
  Alert,
  Badge,
  Button,
  Card,
  Field,
  Help,
  PageHeader,
} from "./Ui.jsx";

function DateCourte({ valeur }) {
  if (!valeur) return "—";
  return new Intl.DateTimeFormat("fr-FR", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(valeur));
}

function telecharger(blob, nom) {
  const url = URL.createObjectURL(blob);
  const lien = document.createElement("a");
  lien.href = url;
  lien.download = nom;
  document.body.appendChild(lien);
  lien.click();
  lien.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function Preuves({ session }) {
  const [preuves, setPreuves] = useState([]);
  const [dossiers, setDossiers] = useState([]);
  const [dossierId, setDossierId] = useState("");
  const [offset, setOffset] = useState(0);
  const [aPlus, setAPlus] = useState(false);
  const [depotProgress, setDepotProgress] = useState("");
  const [fichiers, setFichiers] = useState([]);
  const [recus, setRecus] = useState([]);
  const [chargement, setChargement] = useState(false);
  const [initialisation, setInitialisation] = useState(true);
  const [erreur, setErreur] = useState("");
  const [succes, setSucces] = useState("");
  const formulaireRef = useRef(null);
  const peutConsulter = peutConsulterPreuves(session);
  const peutDeposer = peutDeposerPreuves(session);

  const actualiser = useCallback(async ({ effacerErreur = true } = {}) => {
    if (!peutConsulter) {
      setPreuves([]);
      setInitialisation(false);
      return;
    }
    if (effacerErreur) setErreur("");
    try {
      const [dossiersListe, preuvesListe] = await Promise.all([
        dossiersApi.lister(session),
        preuvesApi.lister(session, { limit: 50, offset: 0 }),
      ]);
      setDossiers(dossiersListe);
      setDossierId((current) => dossiersListe.some((d) => d.id === current) ? current : (dossiersListe[0]?.id || ""));
      setPreuves(preuvesListe);
      setOffset(preuvesListe.length);
      setAPlus(preuvesListe.length === 50);
    } catch (error) {
      setErreur(error.message);
    } finally {
      setInitialisation(false);
    }
  }, [session, peutConsulter]);

  useEffect(() => {
    setInitialisation(true);
    void actualiser();
  }, [actualiser]);

  async function deposer(event) {
    event.preventDefault();
    if (fichiers.length === 0) return;
    setErreur("");
    setSucces("");
    setRecus([]);
    setDepotProgress("");
    if (!dossierId) {
      setErreur("Choisissez un dossier auquel vous êtes affecté.");
      return;
    }
    setChargement(true);
    let nombreDepose = 0;
    try {
      const resultats = [];
      for (const fichier of fichiers) {
        resultats.push(await preuvesApi.deposer(session, dossierId, fichier));
        nombreDepose = resultats.length;
        setRecus([...resultats]);
        setDepotProgress(`${resultats.length} / ${fichiers.length} fichiers déposés`);
      }
      setSucces(`${resultats.length} preuve${resultats.length > 1 ? "s" : ""} chiffrée${resultats.length > 1 ? "s" : ""} et ajoutée${resultats.length > 1 ? "s" : ""} au coffre.`);
      setFichiers([]);
      formulaireRef.current?.reset();
      await actualiser();
    } catch (error) {
      setErreur(nombreDepose
        ? `${error.message} ${nombreDepose} fichier(s) précédent(s) ont été déposés; leurs reçus restent affichés.`
        : error.message);
    } finally {
      setChargement(false);
    }
  }

  async function chargerPlus() {
    setErreur("");
    setChargement(true);
    try {
      const page = await preuvesApi.lister(session, { limit: 50, offset });
      setPreuves((current) => [...current, ...page.filter((p) => !current.some((c) => c.id === p.id))]);
      setOffset((current) => current + page.length);
      setAPlus(page.length === 50);
    } catch (error) {
      setErreur(error.message);
    } finally {
      setChargement(false);
    }
  }

  async function consulter(preuve) {
    setErreur("");
    setSucces("");
    setChargement(true);
    try {
      const resultat = await preuvesApi.consulter(session, preuve.id);
      telecharger(resultat.blob, resultat.filename || preuve.nom_fichier);
      setSucces(`Intégrité vérifiée. Téléchargement de « ${preuve.nom_fichier} » lancé.`);
    } catch (error) {
      if (error.message.includes("ALERTE_INTEGRITE")) {
        setErreur(`ALERTE D’INTÉGRITÉ : « ${preuve.nom_fichier} » est suspecte. Le fichier n’a pas été téléchargé.`);
        await actualiser({ effacerErreur: false });
      } else {
        setErreur(error.message);
      }
    } finally {
      setChargement(false);
    }
  }

  return (
    <div className="stack">
      <PageHeader
        title="Preuves"
        subtitle="Déposez des fichiers et consultez les preuves du coffre."
      />

      {!session?.active ? (
        <Alert tone="warning" title="Connexion requise">
          Connectez-vous pour accéder aux preuves.
        </Alert>
      ) : !peutConsulter ? (
        <Alert tone="warning" title="Accès réservé">
          Réservé aux rôles Déposant et Enquêteur.
        </Alert>
      ) : (
        <div className="stack">
          {erreur && (
            <Alert tone="danger" title={erreur.includes("ALERTE") ? "Preuve suspecte" : "Opération impossible"}>
              {erreur}
            </Alert>
          )}
          {succes && <Alert tone="success">{succes}</Alert>}

          {peutDeposer && (
            <Card
              title="Déposer une preuve"
              icon="upload"
              subtitle="JPG, PNG ou PDF · 5 Mo maximum par fichier."
            >
              <form ref={formulaireRef} className="f5-form" onSubmit={deposer}>
                <Field label="Dossier" htmlFor="preuve-dossier-affecte" hint="La preuve sera visible uniquement aux membres affectés à ce dossier.">
                  <select id="preuve-dossier-affecte" value={dossierId} onChange={(event) => setDossierId(event.target.value)} required>
                    {dossiers.length === 0 && <option value="">Aucun dossier attribué</option>}
                    {dossiers.map((dossier) => <option key={dossier.id} value={dossier.id}>{dossier.reference} — {dossier.intitule}</option>)}
                  </select>
                </Field>
                <Field label="Fichiers" htmlFor="preuve-fichier">
                  <input
                    id="preuve-fichier"
                    type="file"
                    accept="image/jpeg,image/png,application/pdf"
                    multiple
                    onChange={(event) => setFichiers(Array.from(event.target.files || []))}
                  />
                </Field>
                <Field label="Ou depuis un dossier" htmlFor="preuve-dossier">
                  <input
                    id="preuve-dossier"
                    type="file"
                    accept="image/jpeg,image/png,application/pdf"
                    webkitdirectory=""
                    directory=""
                    multiple
                    onChange={(event) => setFichiers(Array.from(event.target.files || []))}
                  />
                </Field>
                <p className="muted">
                  {fichiers.length
                    ? `${fichiers.length} fichier${fichiers.length > 1 ? "s" : ""} sélectionné${fichiers.length > 1 ? "s" : ""}`
                    : "Aucun fichier sélectionné."}
                </p>
                <Button type="submit" icon="lock" disabled={chargement || !fichiers.length || !dossierId}>
                  {chargement ? "Traitement…" : "Chiffrer et déposer"}
                </Button>
                {depotProgress && <p className="muted" role="status">{depotProgress}</p>}
              </form>
              {recus.length > 0 && (
                <div className="preuve-recu" role="status">
                  <strong>Reçu de dépôt</strong>
                  {recus.map((recu) => (
                    <div key={recu.id}>
                      <span>{recu.nom_fichier} · {recu.id}</span>
                      <code className="mono">SHA-256 : {recu.hash_sha256}</code>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          )}

          <Card
            title="Preuves disponibles"
            icon="shield"
            subtitle="Le SHA-256 est vérifié avant chaque téléchargement."
            actions={
              <Button variant="secondary" size="sm" icon="refresh" onClick={actualiser} disabled={chargement}>
                Actualiser
              </Button>
            }
          >
            {initialisation ? (
              <p className="muted">Chargement des preuves…</p>
            ) : preuves.length === 0 ? (
              <p className="muted">Aucune preuve enregistrée.</p>
            ) : (
              <div className="preuve-list">
                {preuves.map((preuve) => {
                  const suspecte = preuve.statut === "SUSPECTE";
                  return (
                    <article className={`preuve-item ${suspecte ? "preuve-suspecte" : ""}`} key={preuve.id}>
                      <div className="preuve-meta">
                        <div className="row">
                          <strong>{preuve.nom_fichier}</strong>
                          <Badge tone={suspecte ? "danger" : "success"}>
                            {suspecte ? "SUSPECTE" : "INTÈGRE"}
                          </Badge>
                        </div>
                        <span className="muted">
                          Déposée le <DateCourte valeur={preuve.date_depot} />
                        </span>
                        <code className="mono">SHA-256 · {preuve.hash_sha256}</code>
                      </div>
                      <Button
                        variant={suspecte ? "danger" : "secondary"}
                        size="sm"
                        icon={suspecte ? "alert" : "download"}
                        onClick={() => consulter(preuve)}
                        disabled={chargement || suspecte}
                        aria-label={`Consulter ${preuve.nom_fichier}`}
                      >
                        {suspecte ? "Bloquée" : "Vérifier et télécharger"}
                      </Button>
                    </article>
                  );
                })}
              </div>
            )}
            {aPlus && (
              <Button variant="secondary" size="sm" onClick={chargerPlus} disabled={chargement}>
                {chargement ? "Chargement…" : "Charger plus de preuves"}
              </Button>
            )}
          </Card>

          <Help title="Intégrité et sécurité">
            <p>
              Les fichiers sont chiffrés avant d’être écrits sur le stockage.
            </p>
            <p>
              Une altération détectée bloque le téléchargement, marque la preuve
              comme suspecte et déclenche une entrée d’audit.
            </p>
          </Help>
        </div>
      )}
    </div>
  );
}
