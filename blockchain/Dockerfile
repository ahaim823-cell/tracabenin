# Nœud blockchain local (Hardhat) pour la démonstration
# Node 22 au minimum : exigé par le moteur natif de Hardhat (@nomicfoundation/edr), ignoré sinon par npm
FROM node:22-slim
WORKDIR /blockchain
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund \
    && node -e "require('@nomicfoundation/edr'); console.log('Moteur natif Hardhat présent')"
COPY . .
EXPOSE 8545
CMD ["npx", "hardhat", "node", "--hostname", "0.0.0.0"]
