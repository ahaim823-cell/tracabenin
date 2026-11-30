// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface IGouvernance {
    function estValidateur(address compte) external view returns (bool);
    function administrateur() external view returns (address);
}

/// @title Registre des lots TraçaBénin
/// @notice Seules des empreintes (bytes32) sont écrites : H_n de la chaîne d'événements d'un lot,
/// racine de Merkle des événements, empreintes de fichiers et de documents DID. Aucune donnée personnelle.
/// L'horodatage infalsifiable est block.timestamp.
contract LotRegistry {
    struct Ancrage {
        bytes32 hashChaine; // H_n
        bytes32 racineMerkle; // racine des empreintes des événements 1..n
        uint64 sequence; // n
        uint64 horodatage; // block.timestamp
        address auteur;
        uint32 validations;
        bool livraison; // l'événement ancré est une livraison validable (paiement conditionnel)
    }

    IGouvernance public immutable gouvernance;
    mapping(bytes32 => Ancrage[]) private _ancrages; // lotId => historique
    mapping(bytes32 => mapping(uint256 => mapping(address => bool))) public aValide;
    mapping(bytes32 => bool) public livre; // lotId => livraison validée et ancrée
    mapping(bytes32 => uint64) public fichiers; // empreinte SHA-256 => horodatage
    mapping(bytes32 => bytes32) public dids; // empreinte du DID => empreinte du document
    mapping(address => bool) public emetteurs; // comptes de service autorisés à ancrer

    event LotAncre(bytes32 indexed lotId, uint256 index, bytes32 hashChaine, bytes32 racineMerkle, uint64 sequence);
    event AncrageValide(bytes32 indexed lotId, uint256 index, address indexed validateur);
    event LivraisonConfirmee(bytes32 indexed lotId);
    event FichierAncre(bytes32 indexed empreinte);
    event DidAncre(bytes32 indexed did, bytes32 document);
    event EmetteurModifie(address indexed compte, bool autorise);

    error NonAutorise();
    error HashNul();
    error SequenceNonCroissante();
    error IndexInvalide();
    error DejaValide();
    error DejaAncre();

    constructor(address adresseGouvernance) {
        gouvernance = IGouvernance(adresseGouvernance);
    }

    modifier seulementEmetteur() {
        if (!emetteurs[msg.sender] && !gouvernance.estValidateur(msg.sender)) revert NonAutorise();
        _;
    }

    /// @notice L'administrateur du consortium autorise le compte de service de la plateforme à ancrer.
    function autoriserEmetteur(address compte, bool autorise) external {
        if (msg.sender != gouvernance.administrateur()) revert NonAutorise();
        emetteurs[compte] = autorise;
        emit EmetteurModifie(compte, autorise);
    }

    function ancrer(bytes32 lotId, bytes32 hashChaine, bytes32 racineMerkle, uint64 sequence, bool livraison)
        external
        seulementEmetteur
        returns (uint256 index)
    {
        if (hashChaine == bytes32(0)) revert HashNul();
        Ancrage[] storage liste = _ancrages[lotId];
        if (liste.length > 0 && sequence <= liste[liste.length - 1].sequence) revert SequenceNonCroissante();
        liste.push(
            Ancrage({
                hashChaine: hashChaine,
                racineMerkle: racineMerkle,
                sequence: sequence,
                horodatage: uint64(block.timestamp),
                auteur: msg.sender,
                validations: 0,
                livraison: livraison
            })
        );
        index = liste.length - 1;
        emit LotAncre(lotId, index, hashChaine, racineMerkle, sequence);
    }

    /// @notice Un validateur du consortium atteste un ancrage. Une livraison validée débloque le séquestre.
    function valider(bytes32 lotId, uint256 index) external {
        if (!gouvernance.estValidateur(msg.sender)) revert NonAutorise();
        if (index >= _ancrages[lotId].length) revert IndexInvalide();
        if (aValide[lotId][index][msg.sender]) revert DejaValide();
        aValide[lotId][index][msg.sender] = true;
        Ancrage storage a = _ancrages[lotId][index];
        a.validations += 1;
        emit AncrageValide(lotId, index, msg.sender);
        if (a.livraison && !livre[lotId]) {
            livre[lotId] = true;
            emit LivraisonConfirmee(lotId);
        }
    }

    function nombreAncrages(bytes32 lotId) external view returns (uint256) {
        return _ancrages[lotId].length;
    }

    function ancrage(bytes32 lotId, uint256 index) external view returns (Ancrage memory) {
        if (index >= _ancrages[lotId].length) revert IndexInvalide();
        return _ancrages[lotId][index];
    }

    /// @notice Tout l'historique d'un lot en un seul appel (la vérification publique reste rapide).
    function historique(bytes32 lotId) external view returns (Ancrage[] memory) {
        return _ancrages[lotId];
    }

    function dernierAncrage(bytes32 lotId) external view returns (Ancrage memory) {
        uint256 n = _ancrages[lotId].length;
        if (n == 0) revert IndexInvalide();
        return _ancrages[lotId][n - 1];
    }

    function ancrerFichier(bytes32 empreinte) external seulementEmetteur {
        if (empreinte == bytes32(0)) revert HashNul();
        if (fichiers[empreinte] != 0) revert DejaAncre();
        fichiers[empreinte] = uint64(block.timestamp);
        emit FichierAncre(empreinte);
    }

    function ancrerDid(bytes32 did, bytes32 document) external seulementEmetteur {
        if (did == bytes32(0) || document == bytes32(0)) revert HashNul();
        dids[did] = document;
        emit DidAncre(did, document);
    }
}
