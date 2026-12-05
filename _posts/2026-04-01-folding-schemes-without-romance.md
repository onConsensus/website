---
title: "Folding Schemes Without Romance"
subtitle: "A practical introduction to what Nova, SuperNova, and HyperNova prove, what they save, and what still costs work."
author: guillaume-lauzier
date: 2026-04-01 09:00:00 +0000
section: cryptography
series: notes-on-rollup-centralization
tags: [zk, folding, nova, supernova, hypernova]
excerpt: "Learn how folding supports incremental proofs, how the Nova family differs, and how to compare security assumptions and complete proving costs."
featured_image: /images/posts/folding-schemes.svg
featured_caption: "Schematic: instance accumulation under a notional folding scheme, before and after recursion. — On Consensus"
block_height: 887412
pgp_signed: false
license: CC-BY-SA-4.0
corrections:
  - date: 2026-12-03
    note: "Removed unsupported claims of firsthand benchmark measurements. Existing legacy benchmark files lack the evidence needed to substantiate a performance comparison. Replaced categorical performance and curve comparisons with sourced explanations, an illustrative example, and a reproducible comparison method. Clarified folding soundness, prover work, compression, and zero-knowledge. The prior signature does not attest to this revised text; the signed badge has been removed."
  - date: 2026-12-06
    note: "Updated the current editorial attribution to Guillaume Lauzier at his request. Earlier editions and their attribution are available in the repository history."
last_modified_at: 2026-12-06
math: true
---

{% include research-revision.html slug="folding-schemes-without-romance" %}

A program can run for millions of steps while its result takes one line to
describe. How can another computer check that result without repeating all
the work? Folding schemes help build proofs that grow incrementally with a
computation. Understanding the benefit requires separating the computation,
the proof, and the machinery used to compress and verify that proof.

This guide develops those distinctions before discussing performance. Its
examples are illustrative and it reports no original benchmarks.

## 1. Begin with the statement and the witness

A **prover** supplies evidence and a **verifier** checks it. The public
**statement** specifies what is being claimed. A **witness** supplies the
additional values that make the claim checkable, such as private inputs and
intermediate execution values. A relation describes which combinations of
statement and witness are valid.

A **SNARK** is a succinct non-interactive argument of knowledge. It supplies a
compact cryptographic argument that the prover knows a suitable witness. Its
guarantees depend on the chosen construction and assumptions. **Zero-knowledge**
adds a separate privacy property. The proof reveals nothing beyond what its
public statement already reveals. Spartan is one primary example of a family
of proof systems for arithmetic constraints.[^spartan]

For a stateful program, write a step as $$z_{i+1}=F(z_i,w_i)$$. Here $$z_i$$ is
the current state and $$w_i$$ is that step's additional input. Incrementally
verifiable computation, or **IVC**, updates evidence as steps execute. The
recursive claim connects the previous computation with a valid next
transition, rather than asking the verifier to replay the entire
history.[^lecture]

## 2. What a fold actually does

A <dfn data-term="folding-scheme">folding scheme</dfn> reduces checking two
relation instances to checking one accumulated instance. Nova uses **relaxed
rank-one constraint systems (R1CS)**, arithmetic constraints with extra terms
that permit the combination. Commitments bind the data before a random
challenge. The non-interactive construction uses Fiat–Shamir, deriving
challenges from a hashed transcript. Soundness depends on computational
assumptions and the challenge model. It is not an unconditional guarantee
that any satisfiable combination has valid inputs.[^nova]

Nova's per-step prover work is linear in the step's constraint size. For a
fixed step shape, the running proof need not grow with the number of completed
steps. Constant recursion overhead does not mean constant total work.[^nova]

The accumulated relation still needs checking. Optional compression can
provide a more succinct zero-knowledge argument. Folding does not universally
require one particular final SNARK.[^nova]

### Why the accumulated constraint needs an error term

One row of an ordinary multiplication constraint asks whether $$ab=c$$.
Work in the integers modulo 17. The two triples $$(2,3,6)$$ and
$$(4,5,3)$$ both pass, since 20 has remainder 3. Fold them by taking the
first triple plus three times the second, component by component. The
result is $$(14,1,15)$$. The product of its first two entries is 14. The
third entry is 15. Two correct multiplications have produced a triple
that fails the original test.

Nova checks a relaxed equation, $$ab=uc+e$$, for each row. The original
rows each have weight $$u=1$$ and error $$e=0$$. Their combined weight
at challenge $$r=3$$ is $$1+3=4$$. To combine the errors, first expand the
product of the two linear combinations. Its mixed terms come from taking
one factor from each row. After subtracting the mixed terms of $$uc$$,
the remaining coefficient is

$$
T=2\cdot5+4\cdot3-1\cdot3-1\cdot6=13.
$$

The new error is $$rT=39$$, or 5 modulo 17, since both original errors
are zero. Both sides now agree. $$14\cdot1$$ and $$4\cdot15+5$$ each
give remainder 14. The errors in a full circuit have one entry per row.
The prover commits to the cross-term vector before learning the
challenge. Here the small field and disclosed challenge let us check the
algebra by hand. This calculation checks completeness for the example. To establish
soundness, the security argument must also account for the commitments
and how the protocol generates its challenge.[^row-fold]

## 3. A small execution, with its assumptions exposed

Consider an illustrative account starting at 10 units. Three authorized
changes are +7, −4, and +2. Its successive balances are 17, 13, and 15. A
step rule could check authorization, apply the change, and require a
nonnegative resulting balance.

An incremental prover connects each transition to the preceding state. The
eventual claim could state that this particular three-operation sequence
starts at 10, ends at 15, and satisfies every step rule. The verifier needs the
correct program identity, starting state, final state, and step count bound
into the intended statement. If the operation sequence matters, its
commitment must also be bound and checked.

Why specify all this? Without authorization checks, the prover might prove
an unauthorized deposit correctly. Without a commitment to the requested
operations, it might prove a different sequence ending at the same balance.
Without suitable integer range constraints, finite-field arithmetic might
not implement the intended accounting rules.

These are lessons from the example's specification. Folding does not choose
the right business rules, authenticate outside facts, or repair missing
constraints. A valid proof of the wrong relation remains the wrong answer.

### Translate the account rule into constraints

Consider a second, deliberately tiny example over a field with 101
elements. A balance of 3 followed by a debit of 5 can satisfy the field
equation $$b'=b-d$$ with $$b'=99$$, because $$3-5$$ and $$99$$ represent the
same field element. The equation alone has accepted an outcome that ordinary
nonnegative accounting should reject.

Suppose the application permits balances only from 0 through 31. A five-bit
decomposition can enforce that range,

$$
b=\sum_{j=0}^{4}2^j b_j,\qquad b_j(b_j-1)=0.
$$

Apply the relevant range constraints to the old balance, debit, and new
balance. Here their bounds are small enough relative to 101 that the
intended subtraction cannot conceal a negative balance through wraparound.
The proposed output 99 fails the new-balance range check. Larger applications
need bounds appropriate to every intermediate operation.

Authorization remains another constraint. A valid signature must authorize
the intended operation, account, asset, and replay-protection value. An
operation commitment is useful only if the circuit checks that each executed
operation belongs to the committed sequence. A review should trace every
public promise through to the constraints that enforce it.

### Why the challenge must follow the commitment

A small polynomial example illustrates the sequencing issue. Imagine two
fixed error values, 3 and −3. Simply adding them hides both errors. Combining
them as $$3-3r$$ over the same field yields zero only for $$r=1$$. A uniform
challenge has probability $$1/101$$ of selecting that value.

This is an illustrative identity test, not Nova's soundness bound. It
explains why choosing errors after observing the challenge would destroy
the argument. Actual folding uses the construction's committed relation,
transcript, and security reduction.[^nova] Reviewers must check that the
implemented transcript binds the intended instances before deriving the
challenge and that recursion preserves the intended public statement.

## 4. Three papers, three design questions

The names describe related research contributions, not a universal ranking
of products.

| Construction | Main question it addresses | What to examine in an application |
| --- | --- | --- |
| Nova[^nova] | How can folding support incremental proofs for repeated computation? | Step size, recursive overhead, and the final verification requirement. |
| SuperNova[^supernova] | Can different kinds of steps avoid the cost of one large universal circuit? | The actual mix of instructions and how their circuits are selected. |
| HyperNova[^hypernova] | Can folding support a broader constraint language efficiently? | Constraint representation, commitment scheme, and non-cryptographic work. |

SuperNova formalizes **non-uniform IVC**. In its construction, proving an
instruction depends on that instruction's circuit rather than a universal
circuit containing every supported instruction. For example, an occasional
expensive operation need not force every simple operation through an equally
large circuit. The benefit depends on the program's instruction mix and
encoding.[^supernova]

HyperNova uses **customizable constraint systems**, or CCS. CCS can express
R1CS, Plonkish constraints, and algebraic execution traces within one
framework.[^ccs] HyperNova's folding construction supports multiple instances
and reduces a major cryptographic cost to one multi-scalar multiplication,
or MSM, sized by the number of variables. An MSM combines many elliptic-curve
points with scalar weights. That result concerns a specific cost component.
Field arithmetic, witness preparation, and memory traffic still require
attention.[^hypernova]

## 5. Follow the complete engineering bill

An evaluation should account for preparing the witness, expressing the
computation as constraints, maintaining the accumulator, producing any
compressed proof, and verifying the delivered result. Record memory and
data movement alongside elapsed time. A fast cryptographic kernel is only
one contribution to a usable service.

The Microsoft Nova implementation illustrates why configuration matters. Its
documented curve cycles include Pallas/Vesta, BN254/Grumpkin, and secp/secq.
It supports different commitment backends, including Pedersen with an
inner-product argument and pairing-based alternatives. HyperKZG and Mercury
require a universal setup. The library also offers different compression
options.[^implementation] Therefore, “Nova needs no trusted setup” is not an
adequate description of every configuration available under that name.

MicroNova explicitly studies the final verifier, including verification on
Ethereum. It combines folding with compression and uses a universal trusted
setup.[^micronova] Begin with the destination. What can the receiving chain
or application verify, at what cost, and under which assumptions?

No curve is simply “good for proving, bad for verifying” in every setting.
Specify the backend, security target, available verifier operations, and
deployment environment before comparing alternatives.

### Put the final verifier on the critical path

The following invented timings compare two configurations that prove the
same task. Assume stages run sequentially, setup is already available, and
neither configuration waits in a queue.

| Stage | Configuration A | Configuration B |
| --- | --- | --- |
| Prepare the witness | 45 seconds | 25 seconds |
| Perform all incremental folds | 20 seconds | 35 seconds |
| Produce the required compressed proof | 25 seconds | 10 seconds |
| Deliver and verify | 10 seconds | 10 seconds |
| Total | 100 seconds | 80 seconds |

A wins the folding stage. B delivers a verified result twenty seconds
earlier. The comparison changes if a consumer accepts the accumulator
directly and compression disappears, so the consumer's verification contract
belongs in the benchmark definition.

For a sequential service, a useful accounting identity is

$$
T_{\mathrm{result}}
=T_{\mathrm{queue}}+T_{\mathrm{inputs}}+T_{\mathrm{witness}}
+T_{\mathrm{folds}}+T_{\mathrm{compression}}
+T_{\mathrm{delivery}}+T_{\mathrm{acceptance}}.
$$

Acceptance may include a receiving chain's inclusion or finality delay.
Where stages overlap, measure the actual critical path. Summing overlapping
timers overstates wall-clock latency, although their resource consumption
still contributes to the operator's cost.

Setup also needs two views. If reusable preparation takes 120 seconds and
serves 100 jobs, its amortized time allocation is 1.2 seconds per job.
The first job can still wait the full 120 seconds. A program update that
invalidates the prepared material resets that reuse assumption. Publish
both the cold-start experience and the intended steady workload.

Memory needs similar care. A stage's peak allocation differs from the peak
of a pipeline retaining witnesses while compression begins. Record peak
resident memory under the actual schedule, accelerator memory, transferred
bytes, and whether intermediate data is recomputed or stored.

## 6. Soundness and privacy need their own review

Folding alone does not imply zero-knowledge. HyperNova describes a blinding
technique, NovaBlindFold, for adding that property. The current Nova library
documents randomizing an IVC proof before compression.[^hypernova][^implementation]
An application must identify the actual privacy-preserving construction it
uses and what remains public. Publishing a proof beside an unencrypted
private witness defeats the intended confidentiality regardless of the
proof's mathematical properties.

Implementation details can also change soundness. Nguyen, Boneh, and Setty
identified a vulnerability in Nova's original implementation over a cycle of
curves, supplied a modified construction with a security proof, and reported
that the implementation was updated.[^cycle] This historical result does not
mean current Nova proofs are broken. It shows why the paper's name alone is
insufficient to identify the implemented protocol.

For review, record the exact commit, parameters, transcript construction,
public-input binding, and verification path. Ask which audited code actually
runs, including the application circuit and any final verifier contract.

## 7. How to make a fair benchmark

The right comparison is an experiment someone else can repeat. A useful
benchmark report would include the following information.

1. **An identical task.** Specify the program, inputs, number of steps, public
   outputs, privacy requirements, and security target. Check that both systems
   prove the same claim.
2. **A complete configuration.** Publish source commits, compiler flags,
   curves, commitment backends, setup assumptions, hardware, thread counts,
   and accelerator use.
3. **Separate measurements.** Report witness generation, setup or preprocessing,
   each incremental update, compression, verification, peak memory, and proof
   size. Mark reusable setup costs explicitly.
4. **A workload range.** Vary both step size and step count. Include realistic
   operations rather than relying only on arithmetic microbenchmarks.
5. **Repeatability.** Publish scripts and raw runs, state warm-up conditions,
   and report variation and failures alongside typical results.

Suppose, illustratively, one design spends more time preparing a reusable
setup but less time on every subsequent proof. Whether it is cheaper depends
on how often that setup is reused. Likewise, compressing after every step and
compressing only after the final step answer different latency requirements.
A comparison must state which service it measures.

The site's legacy benchmark CSV and parser do not supply the missing upstream
identification, complete hardware description, raw logs, and working-paper
appendix needed to substantiate their comparison. They are unverified
artifacts, not evidence that folding always wins on small steps or loses on
large ones. This revision withdraws the earlier claimed measurements.

One additional measurement connects performance to correctness. Exercise
the delivered verifier with a mismatched program identifier, altered public
output, wrong initial state, and an invalid transition witness. Record which
layer rejects each case. These checks probe the integration contract and
complement the construction's security argument.

Then measure latency distributions under an agreed concurrency level.
Report how many jobs exceeded the application's deadline and whether failed
runs exhausted memory, lacked input data, or produced rejected proofs.
A median from successful runs alone can hide precisely the tail that makes
a service unsuitable.

## 8. Check your understanding and keep reading

- **Does a fixed-size running proof mean constant total proving work?** No.
  Every additional computation step still requires execution and proving work.
- **Does a valid folded proof authenticate a sensor reading?** Only if the
  proved relation includes the required authentication checks and assumptions.
- **Does “SNARK” automatically mean private?** No. Zero-knowledge must be a
  property of the construction and its actual use.
- **Does a correct field subtraction enforce a nonnegative balance?** Only
  when the circuit also enforces the application's bounds and accounting
  semantics.

Continue with [Prover Markets Against Themselves](/feed/prover-markets-against-themselves)
to see how proof generation becomes an allocation and incentive problem.
For a different layer of distributed systems, [the Raft reading
guide](/papers/in-search-of-an-understandable-consensus-algorithm/) explains
agreement on an ordered log. Proof validity and consensus address different
questions that a complete system may need to answer together.

*Research updated 5 December 2026. Implementation documentation can change;
record a version when using it for an engineering decision.*

[^spartan]: Srinath Setty, [*Spartan: Efficient and general-purpose zkSNARKs without trusted setup*](https://eprint.iacr.org/2019/550), CRYPTO 2020. Primary source for succinct arguments over arithmetic constraints and alternative commitment instantiations.
[^lecture]: Abhiram Kothapalli, [*Nova: Recursive Zero-Knowledge Arguments from Folding Schemes*](https://www.cs.cmu.edu/~theorylunch/abstractsHTML/20240417.html), Carnegie Mellon Theory Lunch, 17 April 2024. Author's explanation of recursive proofs for stateful computation.
[^nova]: Abhiram Kothapalli, Srinath Setty, and Ioanna Tzialla, [*Nova: Recursive Zero-Knowledge Arguments from Folding Schemes*](https://eprint.iacr.org/2021/370), CRYPTO 2022, revised ePrint version. Folding, IVC, and compression.
[^supernova]: Abhiram Kothapalli and Srinath Setty, [*SuperNova: Proving universal machine executions without universal circuits*](https://eprint.iacr.org/2022/1758), 2022.
[^ccs]: Srinath Setty, Justin Thaler, and Riad Wahby, [*Customizable constraint systems for succinct arguments*](https://eprint.iacr.org/2023/552), 2023.
[^hypernova]: Abhiram Kothapalli and Srinath Setty, [*HyperNova: Recursive arguments for customizable constraint systems*](https://eprint.iacr.org/2023/573), extended CRYPTO 2024 paper. The version reviewed includes the 2026 NovaBlindFold discussion.
[^implementation]: Microsoft, [Nova implementation and README](https://github.com/microsoft/Nova/blob/01b1e2d662a847ed7029770ecbaf6687398899dd/README.md), revision checked 5 December 2026. See curve cycles, commitment schemes, compression, and zero-knowledge notes.
[^micronova]: Jiaxing Zhao, Srinath Setty, Weidong Cui, and Greg Zaverucha, [*MicroNova: Folding-based arguments with efficient (on-chain) verification*](https://www.microsoft.com/en-us/research/publication/micronova-folding-based-arguments-with-efficient-on-chain-verification/), IEEE Symposium on Security and Privacy 2025.
[^cycle]: Wilson Nguyen, Dan Boneh, and Srinath Setty, [*Revisiting the Nova Proof System on a Cycle of Curves*](https://eprint.iacr.org/2023/969), 2023. Historical implementation vulnerability, corrected construction, and security analysis.

[^row-fold]: Kothapalli, Setty, and Tzialla, [*Nova*, Construction 1, pp. 14–15](https://www.andrew.cmu.edu/user/bparno/papers/nova.pdf#page=15). The field, inputs, and challenge in this example are illustrative. The construction specifies the cross-term commitment and the order in which the verifier samples its challenge.
