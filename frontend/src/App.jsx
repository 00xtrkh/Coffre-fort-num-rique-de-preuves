import { useEffect, useState } from "react";

import AuthentificationBiometrie from "./AuthentificationBiometrie.jsx";
import Enrolement from "./Enrolement.jsx";
import ModeDegrade from "./ModeDegrade.jsx";
import OperationsPreuves from "./OperationsPreuves.jsx";
import AuditVerification from "./AuditVerification.jsx";
import PortailAgent from "./PortailAgent.jsx";
import Preuves from "./Preuves.jsx";
import { Icon } from "./Ui.jsx";

const PAGES = [
  { id: "biometrie", titre: "Biométrie", icone: "fingerprint" },
  { id: "portail", titre: "Portail agent", icone: "key" },
  { id: "enrolement", titre: "Enrôlement", icone: "user" },
  { id: "degrade", titre: "Mode dégradé", icone: "lock" },
  { id: "preuves", titre: "Preuves", icone: "shield" },
  { id: "f5", titre: "Transfert & export", icone: "download" },
];

export default function App() {
  const [onglet, setOnglet] = useState("biometrie");
  const [session, setSession] = useState(null);
  const [sante, setSante] = useState("checking");
  const auditeur = Boolean(
    session?.jeton &&
      session?.charge?.portee === "COMPLETE" &&
      ["AUDITEUR", "ADMINISTRATEUR"].includes(session?.role),
  );
  const pages = auditeur
    ? [...PAGES, { id: "audit", titre: "Vérification audit", icone: "activity" }]
    : PAGES;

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
          </div>
        </div>

        <nav className="nav" aria-label="Navigation principale">
          {pages.map((page) => (
            <button
              key={page.id}
              type="button"
              className={`nav-item ${onglet === page.id ? "actif" : ""}`}
              onClick={() => setOnglet(page.id)}
            >
              <span className="nav-icon">
                <Icon name={page.icone} size={17} />
              </span>
              <span>{page.titre}</span>
            </button>
          ))}
        </nav>

        <div className="sidebar-footer">
          <span className="env-badge">
            <Icon name="lock" size={12} /> Démo
          </span>
        </div>
      </aside>

      <div className="app-main">
        <header className="topbar">
          <div className="topbar-title">Coffre-fort numérique</div>
          <div className="topbar-right">
            <span className={`health ${sante}`}>
              <span className="dot" />
              {sante === "ok" ? "API OK" : sante === "ko" ? "Hors ligne" : "…"}
            </span>
            {session && (
              <span className="user-chip" title={session.charge?.sub}>
                <span className="user-avatar">
                  <Icon name="user" size={15} />
                </span>
                <span className="user-meta">
                  <strong>{session.pseudonyme || "Agent"}</strong>
                  <span>{session.role || "Session"}</span>
                </span>
              </span>
            )}
          </div>
        </header>

        <div className="content">
          {onglet === "biometrie" ? (
            <AuthentificationBiometrie onSession={setSession} />
          ) : onglet === "portail" ? (
            <PortailAgent />
          ) : onglet === "enrolement" ? (
            <Enrolement session={session} />
          ) : onglet === "degrade" ? (
            <ModeDegrade session={session} onSession={setSession} />
          ) : onglet === "preuves" ? (
            <Preuves session={session} />
          ) : onglet === "audit" && auditeur ? (
            <AuditVerification session={session} />
          ) : (
            <OperationsPreuves session={session} />
          )}
        </div>
      </div>
    </div>
  );
}
