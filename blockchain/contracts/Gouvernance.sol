// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title Gouvernance du consortium TraçaBénin
/// @notice Liste des validateurs (coopératives, ministère, laboratoires) et quorum.
/// Le réseau multi-nœuds réel est SIMULÉ : les validateurs sont des comptes inscrits ici.
/// Deux voies : l'administrateur du consortium gère la liste directement (démarrage),
/// ou les validateurs proposent et votent une entrée/sortie, exécutée au quorum.
contract Gouvernance {
    struct Validateur {
        bool actif;
        string nom; // libellé public (aucune donnée personnelle)
    }

    struct Proposition {
        address cible;
        bool ajout;
        string nom;
        uint256 votes;
        bool executee;
    }

    address public administrateur;
    uint256 public quorum;
    uint256 public nombreValidateurs;
    mapping(address => Validateur) public validateurs;
    Proposition[] public propositions;
    mapping(uint256 => mapping(address => bool)) public aVote;

    event ValidateurAjoute(address indexed compte, string nom);
    event ValidateurRetire(address indexed compte);
    event QuorumModifie(uint256 quorum);
    event PropositionCreee(uint256 indexed id, address indexed cible, bool ajout);
    event Vote(uint256 indexed id, address indexed votant);
    event PropositionExecutee(uint256 indexed id);

    error NonAutorise();
    error DejaValidateur();
    error PasValidateur();
    error QuorumInvalide();
    error DejaVote();
    error PropositionClose();

    modifier seulementAdministrateur() {
        if (msg.sender != administrateur) revert NonAutorise();
        _;
    }

    modifier seulementValidateur() {
        if (!validateurs[msg.sender].actif) revert NonAutorise();
        _;
    }

    constructor(uint256 quorumInitial) {
        if (quorumInitial == 0) revert QuorumInvalide();
        administrateur = msg.sender;
        quorum = quorumInitial;
    }

    function estValidateur(address compte) external view returns (bool) {
        return validateurs[compte].actif;
    }

    function ajouterValidateur(address compte, string calldata nom) external seulementAdministrateur {
        _ajouter(compte, nom);
    }

    function retirerValidateur(address compte) external seulementAdministrateur {
        _retirer(compte);
    }

    function modifierQuorum(uint256 nouveau) external seulementAdministrateur {
        if (nouveau == 0) revert QuorumInvalide();
        quorum = nouveau;
        emit QuorumModifie(nouveau);
    }

    function nombrePropositions() external view returns (uint256) {
        return propositions.length;
    }

    /// @notice Un validateur propose l'entrée (ajout = true) ou la sortie d'un compte ; sa proposition compte comme un vote.
    function proposer(address cible, bool ajout, string calldata nom) external seulementValidateur returns (uint256 id) {
        if (ajout && validateurs[cible].actif) revert DejaValidateur();
        if (!ajout && !validateurs[cible].actif) revert PasValidateur();
        propositions.push(Proposition({cible: cible, ajout: ajout, nom: nom, votes: 0, executee: false}));
        id = propositions.length - 1;
        emit PropositionCreee(id, cible, ajout);
        voter(id);
    }

    function voter(uint256 id) public seulementValidateur {
        Proposition storage p = propositions[id];
        if (p.executee) revert PropositionClose();
        if (aVote[id][msg.sender]) revert DejaVote();
        aVote[id][msg.sender] = true;
        p.votes += 1;
        emit Vote(id, msg.sender);
        if (p.votes >= quorum) {
            p.executee = true;
            if (p.ajout) _ajouter(p.cible, p.nom);
            else _retirer(p.cible);
            emit PropositionExecutee(id);
        }
    }

    function _ajouter(address compte, string memory nom) private {
        if (validateurs[compte].actif) revert DejaValidateur();
        validateurs[compte] = Validateur({actif: true, nom: nom});
        nombreValidateurs += 1;
        emit ValidateurAjoute(compte, nom);
    }

    function _retirer(address compte) private {
        if (!validateurs[compte].actif) revert PasValidateur();
        validateurs[compte].actif = false;
        nombreValidateurs -= 1;
        emit ValidateurRetire(compte);
    }
}
