--------------------------- MODULE TitanHolFusion ---------------------------
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS
    Tracks,             \* Set of track identifiers
    Modalities,         \* {"EO", "IR", "SAR", "MTI"}
    MinModalities,      \* 2
    MaxSteps            \* Bounded model checking horizon

VARIABLES
    lamportClock,       \* Monotonically increasing Lamport timestamp
    merkleLog,          \* Append-only WORM sequence of Merkle-DAG records
    verdicts            \* Function Track -> {"UNSEEN", "PERMITTED", "OBLIGATED_REVIEW", "PROHIBITED"}

vars == <<lamportClock, merkleLog, verdicts>>

TypeOK ==
    /\ lamportClock \in Nat
    /\ \A i \in 1..Len(merkleLog) :
        /\ merkleLog[i].track \in Tracks
        /\ merkleLog[i].mods \subseteq Modalities
        /\ merkleLog[i].ts \in Nat
        /\ merkleLog[i].status \in {"PERMITTED", "OBLIGATED_REVIEW", "PROHIBITED"}
    /\ verdicts \in [Tracks -> {"UNSEEN", "PERMITTED", "OBLIGATED_REVIEW", "PROHIBITED"}]

Init ==
    /\ lamportClock = 0
    /\ merkleLog = <<>>
    /\ verdicts = [t \in Tracks |-> "UNSEEN"]

EvaluateDeontic(mods, confOk, radiusOk) ==
    IF Cardinality(mods) >= MinModalities /\ confOk /\ radiusOk
    THEN "PERMITTED"
    ELSE IF Cardinality(mods) < MinModalities
    THEN "PROHIBITED"
    ELSE "OBLIGATED_REVIEW"

FuseAndVerify(t, mods, confOk, radiusOk) ==
    /\ Len(merkleLog) < MaxSteps
    /\ mods # {}
    /\ mods \subseteq Modalities
    /\ LET nextTs == lamportClock + 1
           st     == EvaluateDeontic(mods, confOk, radiusOk)
           rec    == [track |-> t, mods |-> mods, ts |-> nextTs, status |-> st]
       IN /\ lamportClock' = nextTs
          /\ merkleLog' = Append(merkleLog, rec)
          /\ verdicts' = [verdicts EXCEPT ![t] = st]

Next ==
    \E t \in Tracks, mods \in SUBSET Modalities, confOk \in BOOLEAN, radiusOk \in BOOLEAN :
        FuseAndVerify(t, mods, confOk, radiusOk)

Spec ==
    Init /\ [][Next]_vars /\ WF_vars(Next)

\* Safety Invariant 1: WORM Append-Only Monotonicity
WormAppendOnly ==
    [][Len(merkleLog') >= Len(merkleLog) /\
       (\A i \in 1..Len(merkleLog) : merkleLog'[i] = merkleLog[i])]_vars

\* Safety Invariant 2: Strict Causal Lamport Monotonicity
CausalMonotonicity ==
    \A i, j \in 1..Len(merkleLog) :
        (i < j) => (merkleLog[i].ts < merkleLog[j].ts)

\* Safety Invariant 3: Deontic Safety Gate (No PERMITTED track lacks multi-modal corroboration)
DeonticSafetyGate ==
    \A i \in 1..Len(merkleLog) :
        (merkleLog[i].status = "PERMITTED") => (Cardinality(merkleLog[i].mods) >= MinModalities)

=============================================================================
