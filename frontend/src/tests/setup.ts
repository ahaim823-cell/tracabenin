import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach } from "vitest";
import i18n from "../i18n";

// Machine de développement lente et tests lancés en parallèle : les attentes asynchrones (findBy…, waitFor)
// patientent jusqu'à 5 s au lieu de 1 s. Aucune assertion n'est modifiée ; un test rapide n'attend pas plus.
configure({ asyncUtilTimeout: 5_000 });

afterEach(() => {
  cleanup();
  localStorage.clear();
  void i18n.changeLanguage("fr");
});
