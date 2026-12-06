import { useState } from "react";

import AuthentificationBiometrie from "./AuthentificationBiometrie.jsx";
import ModeDegrade from "./ModeDegrade.jsx";
import Preuves from "./Preuves.jsx";

export default function App() {
  const [onglet, setOnglet] = useState("biometrie");
  const [jetonAgent, setJetonAgent] = useState("");

  return (
    <>
      <nav className="onglets" aria-label="Modes d'authentification">
        <button
          type="button"
          className={onglet === "biometrie" ? "actif" : ""}
          onClick={() => setOnglet("biometrie")}
        >
          Biométrie (F2)
        </button>
        <button
          type="button"
          className={onglet === "degrade" ? "actif" : ""}
          onClick={() => setOnglet("degrade")}
        >
          Mode dégradé (F8)
        </button>
        <button
          type="button"
          className={onglet === "preuves" ? "actif" : ""}
          onClick={() => setOnglet("preuves")}
          disabled={!jetonAgent}
          title={!jetonAgent ? "Authentifiez-vous d'abord" : "Gestion des preuves"}
        >
          Preuves (F3/F4)
        </button>
      </nav>

      {onglet === "biometrie" ? (
        <AuthentificationBiometrie onJeton={setJetonAgent} />
      ) : onglet === "degrade" ? (
        <ModeDegrade jetonAgent={jetonAgent} />
      ) : (
        <Preuves jetonAgent={jetonAgent} />
      )}
    </>
  );
}
