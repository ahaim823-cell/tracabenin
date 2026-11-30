// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface IRegistreLivraison {
    function livre(bytes32 lotId) external view returns (bool);
}

/// @title Séquestre de paiement conditionnel
/// @notice L'acheteur dépose les fonds ; ils sont libérés au vendeur quand la livraison du lot est validée
/// et ancrée dans LotRegistry (SPEC §5.16). Passé l'échéance sans livraison, l'acheteur est remboursé.
/// En démonstration, la monnaie native du réseau local représente un paiement : les montants sont SIMULÉS.
contract Sequestre {
    enum Etat {
        Aucun,
        Depose,
        Libere,
        Rembourse
    }

    struct Depot {
        address acheteur;
        address payable vendeur;
        bytes32 lotId;
        uint256 montant;
        uint64 echeance;
        Etat etat;
    }

    IRegistreLivraison public immutable registre;
    mapping(bytes32 => Depot) public depots; // contratId => dépôt

    event FondsDeposes(bytes32 indexed contratId, bytes32 indexed lotId, uint256 montant);
    event FondsLiberes(bytes32 indexed contratId, address vendeur, uint256 montant);
    event FondsRembourses(bytes32 indexed contratId, address acheteur, uint256 montant);

    error DepotExistant();
    error MontantNul();
    error EtatInvalide();
    error LivraisonNonConfirmee();
    error EcheanceNonAtteinte();
    error NonAutorise();
    error TransfertEchoue();

    constructor(address adresseRegistre) {
        registre = IRegistreLivraison(adresseRegistre);
    }

    function deposer(bytes32 contratId, bytes32 lotId, address payable vendeur, uint64 echeance) external payable {
        if (depots[contratId].etat != Etat.Aucun) revert DepotExistant();
        if (msg.value == 0) revert MontantNul();
        depots[contratId] = Depot({
            acheteur: msg.sender,
            vendeur: vendeur,
            lotId: lotId,
            montant: msg.value,
            echeance: echeance,
            etat: Etat.Depose
        });
        emit FondsDeposes(contratId, lotId, msg.value);
    }

    /// @notice Toute personne peut déclencher la libération : la condition est vérifiée sur la chaîne.
    function liberer(bytes32 contratId) external {
        Depot storage d = depots[contratId];
        if (d.etat != Etat.Depose) revert EtatInvalide();
        if (!registre.livre(d.lotId)) revert LivraisonNonConfirmee();
        d.etat = Etat.Libere;
        (bool ok, ) = d.vendeur.call{value: d.montant}("");
        if (!ok) revert TransfertEchoue();
        emit FondsLiberes(contratId, d.vendeur, d.montant);
    }

    function rembourser(bytes32 contratId) external {
        Depot storage d = depots[contratId];
        if (d.etat != Etat.Depose) revert EtatInvalide();
        if (msg.sender != d.acheteur) revert NonAutorise();
        if (block.timestamp < d.echeance) revert EcheanceNonAtteinte();
        if (registre.livre(d.lotId)) revert EtatInvalide();
        d.etat = Etat.Rembourse;
        (bool ok, ) = payable(d.acheteur).call{value: d.montant}("");
        if (!ok) revert TransfertEchoue();
        emit FondsRembourses(contratId, d.acheteur, d.montant);
    }
}
