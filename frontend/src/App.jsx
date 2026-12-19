import { useCallback, useEffect, useState } from "react";

import AuthentificationBiometrie from "./AuthentificationBiometrie.jsx";
import Enrolement from "./Enrolement.jsx";
import Dossiers from "./Dossiers.jsx";
import ModeDegrade from "./ModeDegrade.jsx";
import OperationsPreuves from "./OperationsPreuves.jsx";
import AuditVerification from "./AuditVerification.jsx";
import PortailAgent from "./PortailAgent.jsx";
import Preuves from "./Preuves.jsx";
import {
  chargerSession,
  effacerSession,
  enregistrerSession,
  libellePortee,
  pagesPourSession,
} from "./sessionPolicy.js";
import { Button, Icon } from "./Ui.jsx";

export default function App() {
  const [onglet, setOnglet] = useState("biometrie");
  const [session, setSession] = useState(() => chargerSession());
  const [sante, setSante] = useState("checking");
  const pages = pagesPourSession(session);
  const ongletActif = pages.some((page) => page.id === onglet)
    ? onglet
    : "biometrie";

  const deconnecter = useCallback(() => {
    void fetch("/auth/logout", { method: "POST", credentials: "same-origin" }).catch(() => {});
    effacerSession();
    setSession(null);
    setOnglet("biometrie");
  }, []);

  const appliquerSession = useCallback((nouvelleSession) => {
    const enregistree = enregistrerSession(nouvelleSession);
    if (!enregistree) {
      effacerSession();
      setSession(null);
      setOnglet("biometrie");
      return;
    }
    setSession(enregistree);
    const ids = new Set(pagesPourSession(enregistree).map((page) => page.id));
    setOnglet((courant) => (ids.has(courant) ? courant : "biometrie"));
  }, []);

  useEffect(() => {
    if (!session?.expireA) return undefined;
    let minuteur;
    function programmerExpiration() {
      const restant = session.expireA - Date.now();
      if (restant <= 0) {
        deconnecter();
        return;
      }
      minuteur = setTimeout(
        programmerExpiration,
        Math.min(restant, 2_147_483_647),
      );
    }
    programmerExpiration();
    return () => clearTimeout(minuteur);
  }, [session, deconnecter]);

  useEffect(() => {
    let actif = true;
    fetch("/auth/session", { credentials: "same-origin" })
      .then(async (reponse) => {
        if (!reponse.ok) return null;
        return reponse.json();
      })
      .then((donnees) => {
        if (!actif) return;
        if (donnees) {
          const sessionVerifiee = enregistrerSession(donnees);
          setSession(sessionVerifiee);
        } else {
          effacerSession();
          setSession(null);
        }
      })
      .catch(() => {
        if (actif) {
          effacerSession();
          setSession(null);
        }
      });
    return () => { actif = false; };
  }, []);

  useEffect(() => {
    let actif = true;
    fetch("/health")
      .then((reponse) => (reponse.ok ? "ok" : "ko"))
      .catch(() => "ko")
      .then((etat) => {
        if (actif) setSante(etat);
      });
    return () => {
      actif = false;
    };
  }, []);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">
            <Icon name="shield" size={22} />
          </span>
          <div>
            <div className="brand-title">Coffre-fort</div>
            <div className="brand-sub">Espace sécurisé</div>
          </div>
        </div>

        <nav className="nav" aria-label="Navigation principale">
          {pages.map((page) => (
            <button
              key={page.id}
              type="button"
              className={`nav-item ${ongletActif === page.id ? "actif" : ""}`}
              aria-current={ongletActif === page.id ? "page" : undefined}
              onClick={() => setOnglet(page.id)}
            >
              <span className="nav-icon">
                <Icon name={page.icone} size={17} />
              </span>
              <span>{page.titre}</span>
            </button>
          ))}
        </nav>
      </aside>

      <div className="app-main">
        <header className="topbar">
          <div className="topbar-title">Coffre-fort numérique</div>
          <div className="topbar-right">
            <span className={`health ${sante}`}>
              <span className="dot" />
              {sante === "ok" ? "Service disponible" : sante === "ko" ? "Service indisponible" : "Vérification…"}
            </span>
            {session && (
              <>
                <span className="user-chip" title={session.charge?.sub}>
                  <span className="user-avatar">
                    <Icon name="user" size={15} />
                  </span>
                  <span className="user-meta">
                    <strong>{session.pseudonyme || "Agent"}</strong>
                    <span>
                      {session.role || "Session"} · {libellePortee(session)}
                    </span>
                  </span>
                </span>
                <Button variant="secondary" size="sm" icon="logout" onClick={deconnecter}>
                  Se déconnecter
                </Button>
              </>
            )}
          </div>
        </header>

        <main className="content">
          {ongletActif === "biometrie" && (
            <AuthentificationBiometrie
              session={session}
              onSession={appliquerSession}
            />
          )}
          {ongletActif === "portail" && <PortailAgent />}
          {ongletActif === "enrolement" && <Enrolement session={session} />}
          {ongletActif === "dossiers" && <Dossiers session={session} />}
          {ongletActif === "preuves" && <Preuves session={session} />}
          {ongletActif === "f5" && <OperationsPreuves session={session} />}
          {ongletActif === "audit" && <AuditVerification session={session} />}
          <div hidden={ongletActif !== "degrade"}>
            <ModeDegrade session={session} onSession={appliquerSession} />
          </div>
        </main>
      </div>
    </div>
  );
}
