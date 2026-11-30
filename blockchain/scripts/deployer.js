// Déploie les 4 contrats et enregistre leurs adresses dans deploiements/<réseau>.json.
// Local  : npx hardhat run scripts/deployer.js --network local
// Amoy   : AMOY_RPC_URL=... BLOCKCHAIN_PRIVATE_KEY=0x... npx hardhat run scripts/deployer.js --network amoy
// (le compte doit détenir des POL de test : https://faucet.polygon.technology). L'API déploie elle-même
// les contrats sur le réseau local au démarrage : ce script sert surtout au testnet public.
const fs = require("fs");
const path = require("path");
const hre = require("hardhat");

async function main() {
  const [deployeur] = await hre.ethers.getSigners();
  const quorum = Number(process.env.QUORUM || 2);
  const deployer = async (nom, ...args) => {
    const contrat = await hre.ethers.deployContract(nom, args);
    await contrat.waitForDeployment();
    console.log(`${nom} : ${await contrat.getAddress()}`);
    return contrat;
  };
  const gouvernance = await deployer("Gouvernance", quorum);
  const registre = await deployer("LotRegistry", await gouvernance.getAddress());
  const sequestre = await deployer("Sequestre", await registre.getAddress());
  const nft = await deployer("CertificatNFT", await gouvernance.getAddress());
  await (await registre.autoriserEmetteur(deployeur.address, true)).wait();
  await (await nft.autoriserEmetteur(deployeur.address, true)).wait();

  const sortie = {
    reseau: hre.network.name,
    chainId: Number((await hre.ethers.provider.getNetwork()).chainId),
    deployeur: deployeur.address,
    contrats: {
      Gouvernance: await gouvernance.getAddress(),
      LotRegistry: await registre.getAddress(),
      Sequestre: await sequestre.getAddress(),
      CertificatNFT: await nft.getAddress(),
    },
  };
  const dossier = path.join(__dirname, "..", "deploiements");
  fs.mkdirSync(dossier, { recursive: true });
  fs.writeFileSync(path.join(dossier, `${hre.network.name}.json`), JSON.stringify(sortie, null, 2));
  console.log(`Adresses écrites dans deploiements/${hre.network.name}.json`);
}

main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
