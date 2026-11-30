// Échoue si la couverture des lignes des contrats (hors contrats de test) est inférieure à 90 % (A6.2).
const path = require("path");
const couverture = require("../coverage.json");

let total = 0;
let couvertes = 0;
for (const [fichier, donnees] of Object.entries(couverture)) {
  if (fichier.split(path.sep).join("/").includes("contracts/test/")) continue;
  for (const n of Object.values(donnees.l)) {
    total += 1;
    if (n > 0) couvertes += 1;
  }
}
const pct = (100 * couvertes) / total;
console.log(`Couverture des lignes des contrats : ${pct.toFixed(1)} % (${couvertes}/${total})`);
if (pct < 90) {
  console.error("Couverture insuffisante (minimum 90 %)");
  process.exit(1);
}
