// Tests des contrats TraçaBénin (A6.1, A6.2, A6.7, A6.9, SPEC §5.16).
const { expect } = require("chai");
const { ethers } = require("hardhat");
const { loadFixture, time } = require("@nomicfoundation/hardhat-toolbox/network-helpers");

const h = (texte) => ethers.keccak256(ethers.toUtf8Bytes(texte));
const LOT = h("TB-ACJ-2026-NH3XH3");

async function deploiement() {
  const [admin, plateforme, coop, ministere, labo, intrus, acheteur, vendeur] = await ethers.getSigners();
  const gouvernance = await ethers.deployContract("Gouvernance", [2]);
  const registre = await ethers.deployContract("LotRegistry", [await gouvernance.getAddress()]);
  const sequestre = await ethers.deployContract("Sequestre", [await registre.getAddress()]);
  const nft = await ethers.deployContract("CertificatNFT", [await gouvernance.getAddress()]);
  await gouvernance.ajouterValidateur(coop.address, "Coopérative de Savalou");
  await gouvernance.ajouterValidateur(ministere.address, "Ministère de l'Agriculture");
  await registre.autoriserEmetteur(plateforme.address, true);
  await nft.autoriserEmetteur(plateforme.address, true);
  return { gouvernance, registre, sequestre, nft, admin, plateforme, coop, ministere, labo, intrus, acheteur, vendeur };
}

describe("Gouvernance", () => {
  it("refuse un quorum nul", async () => {
    const Fabrique = await ethers.getContractFactory("Gouvernance");
    await expect(Fabrique.deploy(0)).to.be.revertedWithCustomError(Fabrique, "QuorumInvalide");
  });

  it("l'administrateur gère la liste et le quorum ; personne d'autre", async () => {
    const { gouvernance, coop, labo, intrus } = await loadFixture(deploiement);
    expect(await gouvernance.estValidateur(coop.address)).to.equal(true);
    expect(await gouvernance.nombreValidateurs()).to.equal(2);
    await expect(gouvernance.connect(intrus).ajouterValidateur(intrus.address, "x")).to.be.revertedWithCustomError(gouvernance, "NonAutorise");
    await expect(gouvernance.ajouterValidateur(coop.address, "doublon")).to.be.revertedWithCustomError(gouvernance, "DejaValidateur");
    await expect(gouvernance.ajouterValidateur(labo.address, "Labo")).to.emit(gouvernance, "ValidateurAjoute").withArgs(labo.address, "Labo");
    await expect(gouvernance.retirerValidateur(labo.address)).to.emit(gouvernance, "ValidateurRetire");
    await expect(gouvernance.retirerValidateur(labo.address)).to.be.revertedWithCustomError(gouvernance, "PasValidateur");
    await expect(gouvernance.modifierQuorum(3)).to.emit(gouvernance, "QuorumModifie").withArgs(3);
    await expect(gouvernance.modifierQuorum(0)).to.be.revertedWithCustomError(gouvernance, "QuorumInvalide");
    await expect(gouvernance.connect(intrus).modifierQuorum(1)).to.be.revertedWithCustomError(gouvernance, "NonAutorise");
  });

  it("les validateurs ajoutent un membre au quorum (2 votes)", async () => {
    const { gouvernance, coop, ministere, labo, intrus } = await loadFixture(deploiement);
    await expect(gouvernance.connect(intrus).proposer(labo.address, true, "Labo")).to.be.revertedWithCustomError(gouvernance, "NonAutorise");
    await gouvernance.connect(coop).proposer(labo.address, true, "Laboratoire Qualité");
    expect(await gouvernance.nombrePropositions()).to.equal(1);
    expect(await gouvernance.estValidateur(labo.address)).to.equal(false); // 1 vote sur 2
    await expect(gouvernance.connect(coop).voter(0)).to.be.revertedWithCustomError(gouvernance, "DejaVote");
    await expect(gouvernance.connect(ministere).voter(0)).to.emit(gouvernance, "PropositionExecutee").withArgs(0);
    expect(await gouvernance.estValidateur(labo.address)).to.equal(true);
    await expect(gouvernance.connect(labo).voter(0)).to.be.revertedWithCustomError(gouvernance, "PropositionClose");
    await expect(gouvernance.connect(coop).proposer(labo.address, true, "x")).to.be.revertedWithCustomError(gouvernance, "DejaValidateur");
  });

  it("les validateurs retirent un membre au quorum", async () => {
    const { gouvernance, coop, ministere, intrus } = await loadFixture(deploiement);
    await expect(gouvernance.connect(coop).proposer(intrus.address, false, "")).to.be.revertedWithCustomError(gouvernance, "PasValidateur");
    await gouvernance.connect(coop).proposer(ministere.address, false, "");
    await gouvernance.connect(ministere).voter(0);
    expect(await gouvernance.estValidateur(ministere.address)).to.equal(false);
    expect(await gouvernance.nombreValidateurs()).to.equal(1);
  });
});

describe("LotRegistry", () => {
  it("ancre H_n et la racine de Merkle avec block.timestamp ; seuls des hash sont stockés", async () => {
    const { registre, plateforme } = await loadFixture(deploiement);
    const hn = h("H1");
    const racine = h("racine");
    await expect(registre.connect(plateforme).ancrer(LOT, hn, racine, 1, false))
      .to.emit(registre, "LotAncre")
      .withArgs(LOT, 0, hn, racine, 1);
    const a = await registre.dernierAncrage(LOT);
    expect(a.hashChaine).to.equal(hn);
    expect(a.racineMerkle).to.equal(racine);
    expect(a.horodatage).to.equal(await time.latest());
    expect(a.auteur).to.equal(plateforme.address);
    expect(await registre.nombreAncrages(LOT)).to.equal(1);
    expect((await registre.ancrage(LOT, 0)).sequence).to.equal(1);
    await registre.connect(plateforme).ancrer(LOT, h("H2"), racine, 2, false);
    const tout = await registre.historique(LOT);
    expect(tout.map((x) => x.hashChaine)).to.deep.equal([hn, h("H2")]);
    expect(await registre.historique(h("inconnu"))).to.deep.equal([]);
  });

  it("refuse les émetteurs non autorisés, les hash nuls et les séquences non croissantes", async () => {
    const { registre, plateforme, intrus, coop, admin } = await loadFixture(deploiement);
    await expect(registre.connect(intrus).ancrer(LOT, h("x"), h("r"), 1, false)).to.be.revertedWithCustomError(registre, "NonAutorise");
    await expect(registre.connect(plateforme).ancrer(LOT, ethers.ZeroHash, h("r"), 1, false)).to.be.revertedWithCustomError(registre, "HashNul");
    await registre.connect(plateforme).ancrer(LOT, h("a"), h("r"), 3, false);
    await expect(registre.connect(plateforme).ancrer(LOT, h("b"), h("r"), 3, false)).to.be.revertedWithCustomError(registre, "SequenceNonCroissante");
    // Un validateur du consortium peut aussi ancrer
    await registre.connect(coop).ancrer(LOT, h("c"), h("r"), 4, false);
    // Seul l'administrateur de la gouvernance autorise un émetteur
    await expect(registre.connect(intrus).autoriserEmetteur(intrus.address, true)).to.be.revertedWithCustomError(registre, "NonAutorise");
    await expect(registre.connect(admin).autoriserEmetteur(plateforme.address, false)).to.emit(registre, "EmetteurModifie");
    await expect(registre.connect(plateforme).ancrer(LOT, h("d"), h("r"), 5, false)).to.be.revertedWithCustomError(registre, "NonAutorise");
  });

  it("un non-validateur ne peut pas valider (A6.7) ; un validateur valide une seule fois", async () => {
    const { registre, plateforme, coop, ministere, intrus } = await loadFixture(deploiement);
    await registre.connect(plateforme).ancrer(LOT, h("a"), h("r"), 1, false);
    await expect(registre.connect(intrus).valider(LOT, 0)).to.be.revertedWithCustomError(registre, "NonAutorise");
    await expect(registre.connect(plateforme).valider(LOT, 0)).to.be.revertedWithCustomError(registre, "NonAutorise");
    await expect(registre.connect(coop).valider(LOT, 5)).to.be.revertedWithCustomError(registre, "IndexInvalide");
    await expect(registre.connect(coop).valider(LOT, 0)).to.emit(registre, "AncrageValide").withArgs(LOT, 0, coop.address);
    await expect(registre.connect(coop).valider(LOT, 0)).to.be.revertedWithCustomError(registre, "DejaValide");
    await registre.connect(ministere).valider(LOT, 0);
    expect((await registre.ancrage(LOT, 0)).validations).to.equal(2);
    expect(await registre.livre(LOT)).to.equal(false);
  });

  it("une livraison validée marque le lot livré", async () => {
    const { registre, plateforme, coop, ministere } = await loadFixture(deploiement);
    await registre.connect(plateforme).ancrer(LOT, h("liv"), h("r"), 9, true);
    await expect(registre.connect(coop).valider(LOT, 0)).to.emit(registre, "LivraisonConfirmee").withArgs(LOT);
    expect(await registre.livre(LOT)).to.equal(true);
    await expect(registre.connect(ministere).valider(LOT, 0)).to.not.emit(registre, "LivraisonConfirmee");
  });

  it("lectures sur un lot inconnu", async () => {
    const { registre } = await loadFixture(deploiement);
    expect(await registre.nombreAncrages(h("inconnu"))).to.equal(0);
    await expect(registre.dernierAncrage(h("inconnu"))).to.be.revertedWithCustomError(registre, "IndexInvalide");
    await expect(registre.ancrage(h("inconnu"), 0)).to.be.revertedWithCustomError(registre, "IndexInvalide");
  });

  it("ancre les empreintes de fichiers et de documents DID", async () => {
    const { registre, plateforme, intrus } = await loadFixture(deploiement);
    const empreinte = h("photo.jpg");
    await expect(registre.connect(plateforme).ancrerFichier(empreinte)).to.emit(registre, "FichierAncre");
    expect(await registre.fichiers(empreinte)).to.equal(await time.latest());
    await expect(registre.connect(plateforme).ancrerFichier(empreinte)).to.be.revertedWithCustomError(registre, "DejaAncre");
    await expect(registre.connect(plateforme).ancrerFichier(ethers.ZeroHash)).to.be.revertedWithCustomError(registre, "HashNul");
    await expect(registre.connect(intrus).ancrerFichier(h("x"))).to.be.revertedWithCustomError(registre, "NonAutorise");
    await expect(registre.connect(plateforme).ancrerDid(h("did"), h("doc"))).to.emit(registre, "DidAncre");
    expect(await registre.dids(h("did"))).to.equal(h("doc"));
    await expect(registre.connect(plateforme).ancrerDid(ethers.ZeroHash, h("doc"))).to.be.revertedWithCustomError(registre, "HashNul");
    await expect(registre.connect(plateforme).ancrerDid(h("did"), ethers.ZeroHash)).to.be.revertedWithCustomError(registre, "HashNul");
  });
});

describe("Sequestre (paiement conditionnel)", () => {
  const CONTRAT = h("contrat-1");
  const MONTANT = ethers.parseEther("1");

  it("libère les fonds au vendeur une fois la livraison validée et ancrée", async () => {
    const { registre, sequestre, plateforme, coop, acheteur, vendeur } = await loadFixture(deploiement);
    const echeance = (await time.latest()) + 3600;
    await expect(sequestre.connect(acheteur).deposer(CONTRAT, LOT, vendeur.address, echeance, { value: MONTANT }))
      .to.emit(sequestre, "FondsDeposes")
      .withArgs(CONTRAT, LOT, MONTANT);
    await expect(sequestre.liberer(CONTRAT)).to.be.revertedWithCustomError(sequestre, "LivraisonNonConfirmee");
    await registre.connect(plateforme).ancrer(LOT, h("liv"), h("r"), 1, true);
    await registre.connect(coop).valider(LOT, 0);
    await expect(sequestre.liberer(CONTRAT)).to.changeEtherBalances([vendeur, sequestre], [MONTANT, -MONTANT]);
    await expect(sequestre.liberer(CONTRAT)).to.be.revertedWithCustomError(sequestre, "EtatInvalide");
    await expect(sequestre.connect(acheteur).rembourser(CONTRAT)).to.be.revertedWithCustomError(sequestre, "EtatInvalide");
  });

  it("rembourse l'acheteur après l'échéance sans livraison", async () => {
    const { sequestre, acheteur, vendeur, intrus } = await loadFixture(deploiement);
    const echeance = (await time.latest()) + 3600;
    await sequestre.connect(acheteur).deposer(CONTRAT, LOT, vendeur.address, echeance, { value: MONTANT });
    await expect(sequestre.connect(acheteur).rembourser(CONTRAT)).to.be.revertedWithCustomError(sequestre, "EcheanceNonAtteinte");
    await time.increaseTo(echeance + 1);
    await expect(sequestre.connect(intrus).rembourser(CONTRAT)).to.be.revertedWithCustomError(sequestre, "NonAutorise");
    await expect(sequestre.connect(acheteur).rembourser(CONTRAT)).to.changeEtherBalances([acheteur, sequestre], [MONTANT, -MONTANT]);
  });

  it("pas de remboursement si le lot a été livré, même après l'échéance", async () => {
    const { registre, sequestre, plateforme, coop, acheteur, vendeur } = await loadFixture(deploiement);
    const echeance = (await time.latest()) + 60;
    await sequestre.connect(acheteur).deposer(CONTRAT, LOT, vendeur.address, echeance, { value: MONTANT });
    await registre.connect(plateforme).ancrer(LOT, h("liv"), h("r"), 1, true);
    await registre.connect(coop).valider(LOT, 0);
    await time.increaseTo(echeance + 1);
    await expect(sequestre.connect(acheteur).rembourser(CONTRAT)).to.be.revertedWithCustomError(sequestre, "EtatInvalide");
  });

  it("refuse un dépôt nul ou en double et les opérations sans dépôt", async () => {
    const { sequestre, acheteur, vendeur } = await loadFixture(deploiement);
    await expect(sequestre.connect(acheteur).deposer(CONTRAT, LOT, vendeur.address, 0, { value: 0 })).to.be.revertedWithCustomError(sequestre, "MontantNul");
    await sequestre.connect(acheteur).deposer(CONTRAT, LOT, vendeur.address, 0, { value: 1 });
    await expect(sequestre.connect(acheteur).deposer(CONTRAT, LOT, vendeur.address, 0, { value: 1 })).to.be.revertedWithCustomError(sequestre, "DepotExistant");
    await expect(sequestre.liberer(h("autre"))).to.be.revertedWithCustomError(sequestre, "EtatInvalide");
    await expect(sequestre.rembourser(h("autre"))).to.be.revertedWithCustomError(sequestre, "EtatInvalide");
  });

  it("signale un transfert échoué (vendeur qui refuse les fonds)", async () => {
    const { registre, sequestre, plateforme, coop, acheteur } = await loadFixture(deploiement);
    // Un contrat sans fonction de réception (ici le registre lui-même) ne peut pas recevoir de fonds
    await sequestre.connect(acheteur).deposer(CONTRAT, LOT, await registre.getAddress(), (await time.latest()) + 10, { value: 1 });
    await registre.connect(plateforme).ancrer(LOT, h("liv"), h("r"), 1, true);
    await registre.connect(coop).valider(LOT, 0);
    await expect(sequestre.liberer(CONTRAT)).to.be.revertedWithCustomError(sequestre, "TransfertEchoue");
  });

  it("signale un remboursement échoué (acheteur qui refuse les fonds)", async () => {
    const { registre, gouvernance } = await loadFixture(deploiement);
    // L'acheteur est un contrat de test qui rejette les paiements
    const acheteurContrat = await ethers.deployContract("AcheteurRefusant");
    const sequestre = await ethers.deployContract("Sequestre", [await registre.getAddress()]);
    const echeance = (await time.latest()) + 10;
    await acheteurContrat.deposer(await sequestre.getAddress(), CONTRAT, LOT, await gouvernance.getAddress(), echeance, { value: 5 });
    await time.increaseTo(echeance + 1);
    await expect(acheteurContrat.rembourser(await sequestre.getAddress(), CONTRAT)).to.be.revertedWithCustomError(sequestre, "TransfertEchoue");
  });
});

describe("CertificatNFT (A6.9)", () => {
  it("émet des jetons de lot et de certification transférables", async () => {
    const { nft, plateforme, coop, intrus, vendeur } = await loadFixture(deploiement);
    await expect(nft.connect(plateforme).emettre(coop.address, 0, h("lot"), "https://tracabenin.bj/scan/TB-ACJ"))
      .to.emit(nft, "JetonEmis")
      .withArgs(1, 0, h("lot"), coop.address);
    expect(await nft.ownerOf(1)).to.equal(coop.address);
    expect(await nft.tokenURI(1)).to.equal("https://tracabenin.bj/scan/TB-ACJ");
    expect((await nft.jetons(1)).empreinte).to.equal(h("lot"));
    await nft.connect(coop).transferFrom(coop.address, vendeur.address, 1);
    expect(await nft.ownerOf(1)).to.equal(vendeur.address);
    // Un validateur peut émettre une certification
    await nft.connect(coop).emettre(vendeur.address, 1, h("cert"), "");
    expect(await nft.prochainId()).to.equal(3);
    await expect(nft.connect(intrus).emettre(intrus.address, 0, h("x"), "")).to.be.revertedWithCustomError(nft, "NonAutorise");
    await expect(nft.tokenURI(99)).to.be.revertedWithCustomError(nft, "ERC721NonexistentToken");
    expect(await nft.name()).to.equal("TracaBenin");
  });

  it("un badge n'est pas transférable mais peut être détruit par son détenteur", async () => {
    const { nft, plateforme, coop, vendeur, intrus } = await loadFixture(deploiement);
    await nft.connect(plateforme).emettre(coop.address, 2, h("badge"), "");
    await expect(nft.connect(coop).transferFrom(coop.address, vendeur.address, 1)).to.be.revertedWithCustomError(nft, "BadgeNonTransferable");
    await expect(nft.connect(intrus).detruire(1)).to.be.revertedWithCustomError(nft, "NonAutorise");
    await nft.connect(coop).detruire(1);
    await expect(nft.ownerOf(1)).to.be.revertedWithCustomError(nft, "ERC721NonexistentToken");
  });

  it("seul l'administrateur autorise un émetteur", async () => {
    const { nft, intrus } = await loadFixture(deploiement);
    await expect(nft.connect(intrus).autoriserEmetteur(intrus.address, true)).to.be.revertedWithCustomError(nft, "NonAutorise");
  });
});
