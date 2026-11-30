# Nœud blockchain local (Hardhat) pour la démonstration
FROM node:20-slim
WORKDIR /blockchain
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
EXPOSE 8545
CMD ["npx", "hardhat", "node", "--hostname", "0.0.0.0"]
