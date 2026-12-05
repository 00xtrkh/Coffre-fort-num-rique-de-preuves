import { useState } from "react";

import AuthentificationBiometrie from "./AuthentificationBiometrie.jsx";
import ModeDegrade from "./ModeDegrade.jsx";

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
      </nav>

      {onglet === "biometrie" ? (
        <AuthentificationBiometrie onJeton={setJetonAgent} />
      ) : (
        <ModeDegrade jetonAgent={jetonAgent} />
      )}
    </>
  );
}
