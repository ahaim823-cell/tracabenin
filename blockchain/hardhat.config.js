// Configuration Hardhat : réseau local (démo, docker compose) et Polygon Amoy (testnet public).
// Aucune clé dans le dépôt : AMOY_RPC_URL et BLOCKCHAIN_PRIVATE_KEY viennent de l'environnement.
require("@nomicfoundation/hardhat-toolbox");

const cle = process.env.BLOCKCHAIN_PRIVATE_KEY;

/** @type import('hardhat/config').HardhatUserConfig */
module.exports = {
  solidity: { version: "0.8.24", settings: { optimizer: { enabled: true, runs: 200 }, evmVersion: "cancun" } },
  networks: {
    hardhat: { chainId: 31337 },
    local: { url: process.env.BLOCKCHAIN_RPC_URL || "http://127.0.0.1:8545", chainId: 31337 },
    amoy: {
      url: process.env.AMOY_RPC_URL || "https://rpc-amoy.polygon.technology",
      chainId: 80002,
      accounts: cle ? [cle] : [],
    },
  },
};
