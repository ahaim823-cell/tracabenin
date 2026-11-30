// Configuration Hardhat. P0 : nœud local seulement. Les contrats, tests et le réseau Polygon Amoy
// sont ajoutés en phase P2 (voir PLAN.md).
/** @type import('hardhat/config').HardhatUserConfig */
module.exports = {
  solidity: "0.8.24",
  networks: {
    hardhat: { chainId: 31337 },
  },
};
