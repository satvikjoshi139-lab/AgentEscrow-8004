// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";

/// @title BondedAgentEscrow
/// @notice Bonded optimistic inference escrow with committee lower-median adjudication and pull withdrawals.
/// @dev Adjudication rule:
///      1. Bounties bind `id = keccak256(abi.encodePacked(msg.sender, promptHash, schemaHash, salt))` with `msg.value = R > 0`
///         and a deduplicated validator committee (`1 <= N <= 15`, `agent` excluded), quorum `1 <= Q <= N`, threshold `1 <= T <= 100`.
///      2. Designated `agent` submits once on or before `submitDeadline` with bond `B >= minBond`, opening `challengeEnd`.
///      3. Any non-agent may challenge once on or before `challengeEnd` with challenger bond `B_c >= minChallengeBond`,
///         opening `resolutionDeadline = challengeEnd + attestWindow`.
///      4. Validators (neither `agent` nor `challenger`) submit `score in 0..100` once per validator up to `resolutionDeadline`.
///      5. On `finalize(id)`:
///         - Unchallenged after `challengeEnd`: credits `R + B` to `agent`.
///         - Challenged after `resolutionDeadline` with `attestations < Q` (no-fault): credits `R` to `requester`, `B` to `agent`, `B_c` to `challenger`.
///         - Challenged after `resolutionDeadline` with `attestations >= Q`: bounded insertion sort (`<= 15` items) selects lower median `scores[(n - 1) / 2]`.
///           * `median >= T`: challenge fails -> credits `R + B + B_c` to `agent`.
///           * `median < T`: challenge succeeds -> credits `R` to `requester`, `alpha*B + B_c` to `challenger` (`alpha` in bps), and `(1 - alpha)*B` to `treasury`.
///      6. Unsubmitted bounties after `submitDeadline` are reclaimed via `reclaimUnverified(id)` crediting `R` to `requester`.
///      7. All payouts accrue to `credits[recipient]` and are withdrawn via `withdraw()` (`nonReentrant`, CEI).
contract BondedAgentEscrow is ReentrancyGuard {
    enum Outcome {
        UnchallengedAgentWin,
        ChallengeFailed,
        ChallengeSucceeded,
        NoFaultQuorumUnmet
    }

    struct Attestation {
        address validator;
        uint8 score;
        uint64 timestamp;
    }

    struct Bounty {
        address requester;
        address agent;
        uint8 quorum;
        uint8 threshold;
        bool submitted;
        bool challenged;
        bool settled;
        uint64 submitDeadline;
        uint64 challengeEnd;
        uint64 resolutionDeadline;
        uint256 reward;
        uint256 minBond;
        uint256 minChallengeBond;
        uint256 bond;
        uint256 challengeBond;
        address challenger;
        bytes32 canonicalOutputHash;
        bytes32 evidenceHash;
    }

    uint256 public constant MAX_VALIDATORS = 15;
    uint16 public constant BPS_DENOM = 10_000;

    address public immutable treasury;
    uint16 public immutable alpha;
    uint256 public immutable submitWindow;
    uint256 public immutable challengeWindow;
    uint256 public immutable attestWindow;

    mapping(bytes32 => Bounty) internal bounties;
    mapping(bytes32 => address[]) private _bountyValidators;
    mapping(bytes32 => mapping(address => bool)) public isValidator;
    mapping(bytes32 => mapping(address => bool)) public hasAttested;
    mapping(bytes32 => Attestation[]) private _attestations;
    mapping(address => uint256) public credits;

    event BountyCreated(
        bytes32 indexed id,
        address indexed requester,
        address indexed agent,
        uint256 reward,
        uint8 quorum,
        uint8 threshold,
        uint256 minBond,
        uint256 minChallengeBond,
        uint64 submitDeadline
    );
    event WorkSubmitted(
        bytes32 indexed id,
        address indexed agent,
        uint256 bond,
        bytes32 canonicalOutputHash,
        string outputURI,
        uint64 challengeEnd
    );
    event Challenged(
        bytes32 indexed id,
        address indexed challenger,
        uint256 challengeBond,
        bytes32 evidenceHash,
        uint64 resolutionDeadline
    );
    event Attested(bytes32 indexed id, address indexed validator, uint8 score, uint64 timestamp);
    event Finalized(
        bytes32 indexed id,
        Outcome indexed outcome,
        uint8 medianScore,
        uint256 toRequester,
        uint256 toAgent,
        uint256 toChallenger,
        uint256 toTreasury
    );
    event ReclaimedUnverified(bytes32 indexed id, address indexed requester, uint256 reward);
    event Withdrawn(address indexed recipient, uint256 amount);

    error ZeroTreasury();
    error InvalidAlpha();
    error InvalidWindow();
    error ZeroReward();
    error ZeroAgent();
    error InvalidValidatorCount();
    error ZeroValidator();
    error AgentCannotBeValidator();
    error DuplicateValidator();
    error InvalidQuorum();
    error InvalidThreshold();
    error BountyAlreadyExists();
    error BountyNotFound();
    error NotAgent();
    error AlreadySubmitted();
    error SubmitWindowClosed();
    error InsufficientBond();
    error WorkNotSubmitted();
    error AlreadyChallenged();
    error AgentCannotChallenge();
    error ChallengeWindowClosed();
    error InsufficientChallengeBond();
    error NotChallenged();
    error AttestWindowClosed();
    error InvalidScore();
    error NotValidator();
    error ChallengerCannotAttest();
    error AlreadyAttested();
    error AlreadySettled();
    error ChallengeWindowActive();
    error AttestWindowActive();
    error NotRequester();
    error SubmitWindowActive();
    error NothingToWithdraw();
    error TransferFailed();

    /// @notice Deploy an immutable escrow configuration with fee split and window durations (seconds).
    constructor(
        address _treasury,
        uint16 _alphaBps,
        uint256 _submitWindow,
        uint256 _challengeWindow,
        uint256 _attestWindow
    ) {
        if (_treasury == address(0)) revert ZeroTreasury();
        if (_alphaBps == 0 || _alphaBps > BPS_DENOM) revert InvalidAlpha();
        if (_submitWindow == 0 || _challengeWindow == 0 || _attestWindow == 0) revert InvalidWindow();

        treasury = _treasury;
        alpha = _alphaBps;
        submitWindow = _submitWindow;
        challengeWindow = _challengeWindow;
        attestWindow = _attestWindow;
    }

    /// @notice Create a new bounty whose id binds `msg.sender`, `promptHash`, `schemaHash`, and `salt`.
    function createBounty(
        bytes32 promptHash,
        bytes32 schemaHash,
        bytes32 salt,
        address agent,
        address[] calldata validators,
        uint8 quorum,
        uint8 threshold,
        uint256 minBond,
        uint256 minChallengeBond
    ) external payable returns (bytes32 id) {
        if (msg.value == 0) revert ZeroReward();
        if (agent == address(0)) revert ZeroAgent();
        if (validators.length == 0 || validators.length > MAX_VALIDATORS) revert InvalidValidatorCount();
        if (quorum == 0 || quorum > validators.length) revert InvalidQuorum();
        if (threshold == 0 || threshold > 100) revert InvalidThreshold();

        id = keccak256(abi.encodePacked(msg.sender, promptHash, schemaHash, salt));
        Bounty storage b = bounties[id];
        if (b.requester != address(0)) revert BountyAlreadyExists();

        b.requester = msg.sender;
        b.agent = agent;
        b.quorum = quorum;
        b.threshold = threshold;
        b.submitDeadline = uint64(block.timestamp + submitWindow);
        b.reward = msg.value;
        b.minBond = minBond;
        b.minChallengeBond = minChallengeBond;

        _registerValidators(id, agent, validators);
        _emitCreated(id);
    }

    function _registerValidators(bytes32 id, address agent, address[] calldata validators) internal {
        uint256 len = validators.length;
        for (uint256 i = 0; i < len; ++i) {
            address v = validators[i];
            if (v == address(0)) revert ZeroValidator();
            if (v == agent) revert AgentCannotBeValidator();
            if (isValidator[id][v]) revert DuplicateValidator();
            isValidator[id][v] = true;
            _bountyValidators[id].push(v);
        }
    }

    function _emitCreated(bytes32 id) internal {
        Bounty storage b = bounties[id];
        emit BountyCreated(
            id,
            b.requester,
            b.agent,
            b.reward,
            b.quorum,
            b.threshold,
            b.minBond,
            b.minChallengeBond,
            b.submitDeadline
        );
    }

    /// @notice Designated agent posts work commitment and posts bond >= `minBond` before `submitDeadline`.
    function submitWork(bytes32 id, bytes32 canonicalOutputHash, string calldata outputURI) external payable {
        Bounty storage b = bounties[id];
        if (b.requester == address(0)) revert BountyNotFound();
        if (msg.sender != b.agent) revert NotAgent();
        if (b.submitted) revert AlreadySubmitted();
        if (block.timestamp > b.submitDeadline) revert SubmitWindowClosed();
        if (msg.value < b.minBond) revert InsufficientBond();

        uint64 chEnd = uint64(block.timestamp + challengeWindow);
        b.submitted = true;
        b.bond = msg.value;
        b.canonicalOutputHash = canonicalOutputHash;
        b.challengeEnd = chEnd;

        emit WorkSubmitted(id, msg.sender, msg.value, canonicalOutputHash, outputURI, chEnd);
    }

    /// @notice Any address except the agent may challenge submitted work once before `challengeEnd`.
    function challenge(bytes32 id, bytes32 evidenceHash) external payable {
        Bounty storage b = bounties[id];
        if (b.requester == address(0)) revert BountyNotFound();
        if (!b.submitted) revert WorkNotSubmitted();
        if (b.challenged) revert AlreadyChallenged();
        if (msg.sender == b.agent) revert AgentCannotChallenge();
        if (block.timestamp > b.challengeEnd) revert ChallengeWindowClosed();
        if (msg.value < b.minChallengeBond) revert InsufficientChallengeBond();

        uint64 resDeadline = uint64(uint256(b.challengeEnd) + attestWindow);
        b.challenged = true;
        b.challenger = msg.sender;
        b.challengeBond = msg.value;
        b.evidenceHash = evidenceHash;
        b.resolutionDeadline = resDeadline;

        emit Challenged(id, msg.sender, msg.value, evidenceHash, resDeadline);
    }

    /// @notice Committee validator records a bounded 0..100 score after a challenge and before `resolutionDeadline`.
    function attest(bytes32 id, uint8 score) external {
        Bounty storage b = bounties[id];
        if (b.requester == address(0)) revert BountyNotFound();
        if (!b.challenged) revert NotChallenged();
        if (block.timestamp > b.resolutionDeadline) revert AttestWindowClosed();
        if (score > 100) revert InvalidScore();
        if (!isValidator[id][msg.sender]) revert NotValidator();
        if (msg.sender == b.challenger) revert ChallengerCannotAttest();
        if (hasAttested[id][msg.sender]) revert AlreadyAttested();

        hasAttested[id][msg.sender] = true;
        uint64 ts = uint64(block.timestamp);
        _attestations[id].push(Attestation({validator: msg.sender, score: score, timestamp: ts}));

        emit Attested(id, msg.sender, score, ts);
    }

    /// @notice Settle a submitted bounty after its relevant deadline and credit pull balances.
    function finalize(bytes32 id) external {
        Bounty storage b = bounties[id];
        if (b.requester == address(0)) revert BountyNotFound();
        if (!b.submitted) revert WorkNotSubmitted();
        if (b.settled) revert AlreadySettled();

        if (!b.challenged) {
            if (block.timestamp <= b.challengeEnd) revert ChallengeWindowActive();
            b.settled = true;
            uint256 agentPayout = b.reward + b.bond;
            credits[b.agent] += agentPayout;
            emit Finalized(id, Outcome.UnchallengedAgentWin, 0, 0, agentPayout, 0, 0);
            return;
        }

        if (block.timestamp <= b.resolutionDeadline) revert AttestWindowActive();
        b.settled = true;

        uint256 n = _attestations[id].length;
        if (n < b.quorum) {
            credits[b.requester] += b.reward;
            credits[b.agent] += b.bond;
            credits[b.challenger] += b.challengeBond;
            emit Finalized(id, Outcome.NoFaultQuorumUnmet, 0, b.reward, b.bond, b.challengeBond, 0);
            return;
        }

        // Bounded insertion sort over <= 15 validator scores; lower median decides.
        uint8[] memory scores = new uint8[](n);
        for (uint256 i = 0; i < n; ++i) {
            scores[i] = _attestations[id][i].score;
        }
        for (uint256 i = 1; i < n; ++i) {
            uint8 key = scores[i];
            uint256 j = i;
            while (j > 0 && scores[j - 1] > key) {
                scores[j] = scores[j - 1];
                --j;
            }
            scores[j] = key;
        }
        uint8 median = scores[(n - 1) / 2];

        if (median >= b.threshold) {
            uint256 agentPayout = b.reward + b.bond + b.challengeBond;
            credits[b.agent] += agentPayout;
            emit Finalized(id, Outcome.ChallengeFailed, median, 0, agentPayout, 0, 0);
        } else {
            uint256 chalRewardFromBond = (b.bond * alpha) / BPS_DENOM;
            uint256 treasCut = b.bond - chalRewardFromBond;
            uint256 chalTotal = chalRewardFromBond + b.challengeBond;
            credits[b.requester] += b.reward;
            credits[b.challenger] += chalTotal;
            credits[treasury] += treasCut;
            emit Finalized(id, Outcome.ChallengeSucceeded, median, b.reward, 0, chalTotal, treasCut);
        }
    }

    /// @notice Allow requester to recover reward R if the agent never submitted work before `submitDeadline`.
    function reclaimUnverified(bytes32 id) external {
        Bounty storage b = bounties[id];
        if (b.requester == address(0)) revert BountyNotFound();
        if (msg.sender != b.requester) revert NotRequester();
        if (b.submitted) revert AlreadySubmitted();
        if (b.settled) revert AlreadySettled();
        if (block.timestamp <= b.submitDeadline) revert SubmitWindowActive();

        b.settled = true;
        uint256 reward = b.reward;
        credits[b.requester] += reward;
        emit ReclaimedUnverified(id, b.requester, reward);
    }

    /// @notice Pull-payment withdrawal (checks-effects-interactions + nonReentrant).
    function withdraw() external nonReentrant {
        uint256 amount = credits[msg.sender];
        if (amount == 0) revert NothingToWithdraw();

        credits[msg.sender] = 0;
        (bool ok,) = payable(msg.sender).call{value: amount}("");
        if (!ok) revert TransferFailed();

        emit Withdrawn(msg.sender, amount);
    }

    /// @notice Deterministic bounty ID helper matching `createBounty`.
    function computeBountyId(address requester, bytes32 promptHash, bytes32 schemaHash, bytes32 salt)
        external
        pure
        returns (bytes32)
    {
        return keccak256(abi.encodePacked(requester, promptHash, schemaHash, salt));
    }

    function getBounty(bytes32 id) external view returns (Bounty memory) {
        return bounties[id];
    }

    function getValidators(bytes32 id) external view returns (address[] memory) {
        return _bountyValidators[id];
    }

    function getAttestations(bytes32 id) external view returns (Attestation[] memory) {
        return _attestations[id];
    }
}
