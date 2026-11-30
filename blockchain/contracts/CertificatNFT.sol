// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {ERC721} from "@openzeppelin/contracts/token/ERC721/ERC721.sol";

interface IGouvernanceNFT {
    function estValidateur(address compte) external view returns (bool);
    function administrateur() external view returns (address);
}

/// @title Jetons TraçaBénin (ERC-721)
/// @notice Un jeton représente un lot, une certification ou un badge. Les badges sont non transférables
/// (« soulbound ») : seuls l'émission et la destruction sont permises.
contract CertificatNFT is ERC721 {
    enum TypeJeton {
        Lot,
        Certification,
        Badge
    }

    struct Jeton {
        TypeJeton typeJeton;
        bytes32 empreinte; // empreinte de l'objet représenté (lot, certificat…)
        string uri;
    }

    IGouvernanceNFT public immutable gouvernance;
    uint256 public prochainId = 1;
    mapping(uint256 => Jeton) public jetons;
    mapping(address => bool) public emetteurs;

    event JetonEmis(uint256 indexed tokenId, TypeJeton typeJeton, bytes32 empreinte, address destinataire);

    error NonAutorise();
    error BadgeNonTransferable();

    constructor(address adresseGouvernance) ERC721("TracaBenin", "TRACA") {
        gouvernance = IGouvernanceNFT(adresseGouvernance);
    }

    function autoriserEmetteur(address compte, bool autorise) external {
        if (msg.sender != gouvernance.administrateur()) revert NonAutorise();
        emetteurs[compte] = autorise;
    }

    function emettre(address destinataire, TypeJeton typeJeton, bytes32 empreinte, string calldata uri)
        external
        returns (uint256 tokenId)
    {
        if (!emetteurs[msg.sender] && !gouvernance.estValidateur(msg.sender)) revert NonAutorise();
        tokenId = prochainId++;
        jetons[tokenId] = Jeton({typeJeton: typeJeton, empreinte: empreinte, uri: uri});
        _safeMint(destinataire, tokenId);
        emit JetonEmis(tokenId, typeJeton, empreinte, destinataire);
    }

    /// @notice Le détenteur peut détruire son jeton (ex. badge retiré, lot consommé).
    function detruire(uint256 tokenId) external {
        if (ownerOf(tokenId) != msg.sender) revert NonAutorise();
        _burn(tokenId);
    }

    function tokenURI(uint256 tokenId) public view override returns (string memory) {
        _requireOwned(tokenId);
        return jetons[tokenId].uri;
    }

    /// @dev Point unique des mouvements de jetons (OpenZeppelin 5) : on bloque le transfert des badges.
    function _update(address to, uint256 tokenId, address auth) internal override returns (address) {
        address from = _ownerOf(tokenId);
        if (from != address(0) && to != address(0) && jetons[tokenId].typeJeton == TypeJeton.Badge) {
            revert BadgeNonTransferable();
        }
        return super._update(to, tokenId, auth);
    }
}
