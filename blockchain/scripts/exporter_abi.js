// Copie l'ABI et le bytecode compilés vers le backend (backend/app/blockchain/contrats/*.json) :
// l'API déploie et appelle les contrats avec web3.py sans dépendre de Node.js.
// Usage : npx hardhat compile && node scripts/exporter_abi.js
const fs = require("fs");
const path = require("path");

const CONTRATS = ["Gouvernance", "LotRegistry", "Sequestre", "CertificatNFT"];
const cible = path.join(__dirname, "..", "..", "backend", "app", "blockchain", "contrats");
fs.mkdirSync(cible, { recursive: true });
for (const nom of CONTRATS) {
  const artefact = require(path.join(__dirname, "..", "artifacts", "contracts", `${nom}.sol`, `${nom}.json`));
  fs.writeFileSync(
    path.join(cible, `${nom}.json`),
    JSON.stringify({ contractName: nom, abi: artefact.abi, bytecode: artefact.bytecode }, null, 1) + "\n",
  );
  console.log(`${nom} exporté`);
}
