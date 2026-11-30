// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface ISequestreTest {
    function deposer(bytes32 contratId, bytes32 lotId, address payable vendeur, uint64 echeance) external payable;
    function rembourser(bytes32 contratId) external;
}

/// @dev Contrat de TEST uniquement : un acheteur qui refuse de recevoir des fonds (couvre l'échec de remboursement).
contract AcheteurRefusant {
    function deposer(address sequestre, bytes32 contratId, bytes32 lotId, address payable vendeur, uint64 echeance)
        external
        payable
    {
        ISequestreTest(sequestre).deposer{value: msg.value}(contratId, lotId, vendeur, echeance);
    }

    function rembourser(address sequestre, bytes32 contratId) external {
        ISequestreTest(sequestre).rembourser(contratId);
    }

    receive() external payable {
        revert("refus");
    }
}
