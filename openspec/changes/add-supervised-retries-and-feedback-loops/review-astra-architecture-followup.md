# Independent architecture follow-up — Revision 2

## 1. Verdict

**CHANGES REQUIRED** for unrestricted implementation approval. Seven original findings are resolved at the architectural level. AR-01, AR-04 and AR-07 need targeted changes. The gaps affect Release classification, permission to repeat an operation with known effects, and the starting point for source ownership checks. See §4 for exact refusal cases. This review grants no execution authority.

**Stage 1 can start as offline development after the architect approves that scope.** The store and reducer can proceed independently of worker qualification. Include the Release admission and source boundary cases before accepting 1.1. **Stage 2 can start after its stage 1 dependencies.** Develop and verify the artifact index, snapshots, seals and publication protocol offline. Task 2.1 needs an approved isolation model and a real restricted-worker test to pass. No live dispatch is ready. See §§6–7 for the distinction between offline progress and stage acceptance.

## 2. Review basis

Reviewed Git `c256aa0460706aa1f35b60f2a1e7b98a9c074861` on `main` and the working tree. The change is untracked. The commit alone cannot identify these documents. SHA-256 values below cover the raw bytes, including existing line endings. Change-local paths are relative to this report. Other paths start at the repository root.

| Reviewed file | SHA-256 |
| --- | --- |
| `AGENTS.md` | `e9377d0fc2d5011a8d3929b8ade7d40a518623c71145b26bc90c5d0361bbcbcb` |
| `harness/ROADMAP.md` | `94c6aa7d28c002f13dc891331d535b1305664e8b6407b26ce840f6de0a59858d` |
| `harness/workflows/sdlc.md` | `0450758aeccc89cec397c091f24036ea4acaa9dc31a495a677932def85bbd29e` |
| `openspec/specs/workflow-orchestration/spec.md` | `057f25a46046278721877c4de29bced1bb8bea43b1516e383aef3b8f56cc2eb9` |
| `openspec/specs/workflow-planning/spec.md` | `518ec2a0f84af85898aa5eb23e1bc2c121515a39730eb139cbd3e4b5a2136412` |
| `openspec/specs/agent-execution/spec.md` | `df0108318065e0728702d9705ac4074cee4c9dae8697ded660f06d12bde054fe` |
| `.openspec.yaml` | `02d71e63d91683947dd85faadef351f63a5acdcebe1fe783922ce6466b748ec8` |
| `proposal.md` | `f372679d3732fd761c1356d830fa86fa7619149df6b069a220713477f6bb07ed` |
| `design.md` | `14924dcd3f082ad1fae75094c86ab584ede2b4176fefcfe0011cbbe738291dfb` |
| `tasks.md` | `7b96552810f9c16c0908298ac2317b682004a4996b7280c22c81635fa5be6478` |
| `specs/workflow-orchestration/spec.md` | `e3bf0a5cf9f02bb41206b74872cb3183c20359d01409a6e292cc013893180b19` |
| `specs/workflow-planning/spec.md` | `1ae769a7fec536f4e32b09a9d64b40629802c47347d043ae5a2773925e43ba48` |
| `review-astra-architecture.md` | `c932310599c1e998e805a2704b732a257d34e9df2a8f7f89b3d5d2e25a963438` |
| `architecture-review-response.md` | `f4f2923fe32f0dc437ee143abc58bd1cfccee1c4795745082554aea06ebcd29a` |

References below use line numbers in these copies. **O** and **W** denote the [orchestration](specs/workflow-orchestration/spec.md) and [planning](specs/workflow-planning/spec.md) deltas. **D** and **T** denote [design](design.md) and [tasks](tasks.md). **Base** denotes the [current orchestration spec](../../specs/workflow-orchestration/spec.md) where its requirements survive the delta. Source paths are relative to [harness](../../../harness/). I compared the [original findings](review-astra-architecture.md#12-findings-ordered-by-severity) with the [response](architecture-review-response.md), the effective requirements, source and test expectations. A resolved status evaluates the contract. The new runner has yet to be implemented.

## 3. Independent disposition of AR-01–AR-10

| ID and status | Original failure and revised contract | Normative requirements and tasks | Negative acceptance and residual risk |
| --- | --- | --- | --- |
| AR-01 **PARTIALLY RESOLVED** | Release could precede Testing, and Code Review could lose controlled publication. D17–21 requires scoped graph checks at create and reload plus an independent candidate check. Both original malformed SDLC cases are covered. | O72–94, 140–157, 290–302. W5–17. T1.1, 5.3. | Reject early Release, a missing mandatory reviewer, a substituted check and direct-file review with zero calls. A generic plan can still select the canonical release agent under the existing marker rule. See F1. |
| AR-02 **RESOLVED** | A second authorization or a branch from a prior iteration could look valid in a final row. D25–35 derives one slot, chain, budget and approval history from the fixed plan and ordered records. | O19–22, 159–190, 206–218. W19–36. Base196–203. T1.2, 3.2, 5.1. | Refuse two children, overlapping starts, conflicting intents, foreign checkpoints, future producers, repeated claims and post-terminal work. Repeat an exact key after progress with no new allowance or slot. Test both budgets at their boundaries. |
| AR-03 **RESOLVED** | Split stores could bypass a project hold. D39–43 selects a single schema, path and canonical lock, with read-only version rejection. Cross-version execution and old-binary testing are **OBSOLETE BY APPROVED SCOPE CHANGE**. | O5–26, 33–41, 192–204. Base9–21, 42–54. T1.2, 3.3. | Refuse unsupported, missing, linked, ambiguous and foreign state. An alias cannot bypass a closed-attempt hold. A read-only connection can still create sidecars. See §5. |
| AR-04 **PARTIALLY RESOLVED** | A stopped flag or prompt failure after preflight could hide effects. D47–59 now requires phase intent and trusted per-domain evidence. Its Release restrictions and restoration preconditions need enforceable retry scenarios. | O24–46, 192–218, 271–288. T3.1–3.3, 5.2. | No retry after preflight with unknown plugin effects, a surviving child or uncertain provider operation. Also refuse a confirmed effect that would be duplicated. See F2. |
| AR-05 **RESOLVED** at the contract level | A same-user writer could replace a receipt or delete retained history. D63–77 requires an enforced boundary and runner-only import. | O220–241. Base300–322. T2.1–2.3. | Deny transient swaps, writes through aliases or handles, parent replacement and ref deletion. Unverified isolation refuses dispatch. Implementation, platform proof and credential approval are outstanding. See §6. |
| AR-06 **RESOLVED** | Fabricated QA files after a start-only crash could pass recovery. D81–90 requires attributable dispatch and completion, a sealed manifest and a complete verified checkpoint. | O24–46, 98–124, 229–236. T2.3, 3.3, 4.1. | Reject a correct-looking post-crash pair and a partial group. Recover a genuine sealed group once after a failed outcome commit. Negative checkpoints recover only as product failure. Missing proof may strand an attempt safely. |
| AR-07 **PARTIALLY RESOLVED** | A valid fix could include unrelated changes. D94–96 and D108 now require a full owned delta, commit verification and independent full review diff. The initial writer's comparison base still needs a rule. | W38–50. O126–138, 271–292. Base136–148. T1.1, 5.2. | Reject an owned fix plus a foreign file, either unauthorized rename endpoint, shared ownership, unsupported mode or link. Also test a clean unrelated commit made before the first writer. See F3. |
| AR-08 **RESOLVED** | Duplicate QA decisions or incomplete negative reports could produce inconsistent verdicts. D100–104 requires strict dispositions, every applicable pair and one typed negative gate. | O243–269. W19–36. Base150–157, 232–239. T4.1, 4.2, 5.3. | Reject both duplicate orders, false QA plus invalid Security Review, blank findings, blocked checks, incompatible owners and early authorization. Test duplicates on identity fields too. Semantic classification of a defect still requires operator judgment. |
| AR-09 **RESOLVED** | Unchanged siblings failed freshness and both writers shared a dirty tree. D108–112 separates per-file history and fresh reports, requires clean operator commits and a verified restore. | O271–302. W38–50. Base159–175. T2.2, 5.2, 7.2. | An unchanged sibling is valid. Refuse a stale report, empty correction, changed carried scope or interrupted restore. Exercise alternating owners and a baseline reversion. The initial anchor issue is counted once under AR-07. |
| AR-10 **RESOLVED** | Task 4.2 previously exposed mutation before invalidation. D116–118 and T30–41 make it read-only and keep 5.1 gated through 5.2 and 5.3. | O173–190, 304–311. T4.2, 5.1–5.3, 6.2. | Attempt direct service and CLI mutation at 4.2 and before the stage 5 gate opens. Both must refuse. A crash at commit must leave all or none of the new iteration. Keep the gate on the shared service. |

## 4. Remaining blockers and new cases

### F1 · High · Reserve the Release boundary across plan classifications

The new SDLC admission and independent Release checks are sound for plans recognized as SDLC. O74–94 and D17 leave the exact reserved set to the implementation. The required marker examples include the Code Reviewer identities and reserved gates. The `release` agent is distinct from the `release-approval` gate.

I took the shipped Release stage in memory, removed all prerequisites and requested inputs, kept its ID, role and three outputs, and set the stage and plan declarations to generic. The current classifier returned `generic`. The serialization and read validators accepted it. Changing the ID to `prepare` and keeping only role `release-engineer` with a neutral output also returned `generic`. A neutral planner control returned `generic`. These probes exercised admission functions only. No stage ran. See `run_state.py:496–575,826–833`, `orchestration.py:104–165` and `workflows/sdlc.json:194–220`.

**Required before accepting 1.1.** Make the canonical Release stage ID and release role independent SDLC signals, including in skipped stages, and reserve the release authority artifacts. Alternatively enforce the same refusal wherever a generic plan tries to use those identities. Require the independent check in 5.3 before any such dispatch or recovered success, regardless of classification. Exercise the two probes through create and reload, plus a direct call with a plausible candidate file but no trusted Quality Gate. Keep a genuinely generic control. This closes an ambiguity in the revised boundary. It is not evidence of a release in the proposed runner.

### F2 · High · Distinguish finality from permission to repeat

O194 allows an attributable terminal status to settle an effect domain. O208 asks for a verified disposition. D56–57 is more restrictive about restoration and Release. Consider a worker that stopped, left a partial canonical import, and returned a technical error. All operations can be terminal while repeating the attempt would write over changed source. A completed external action followed by a failed local publication also has a known outcome. Clearing uncertainty alone cannot authorize its repetition.

**Required before enabling 3.2.** Add a normative refusal for known effects that cannot safely be repeated. Enforce D56–57 at authorization and again at claim. For a closed attempt, append the proof that settles the hold. Independently check whether the exact operation is eligible for another start. A known external Release action rules out retry. An imported partial delta requires preserved work and verified restoration first. A terminal response for a different operation, phase or attempt clears nothing. Test a successful external action followed by an output error using a fake verifier. Expect zero repeated external calls even after the hold is settled. No general external reconciliation service is needed.

### F3 · High · Anchor the first writer to the recorded baseline

D94 and O292 anchor correction to the failed candidate. D108 and O273 require an exact clean recorded start. For iteration zero those words still allow recording the clean HEAD first observed at writer start. Let B be the approved baseline. After planning, an unrelated clean commit U changes configuration. The writer starts at U, edits only its own files and the operator commits exactly that delta as C. The U-to-C delta passes ownership. C descends from B. The B-to-C review diff reveals the unrelated file, but publication of a diff cannot replace authorization.

The current `stage_evidence.py:58–98` checks checkout equality only for produced revisions. A new in-memory input check with a different HEAD accepted external `source-baseline` and refused produced `integrated-revision`. Today `checks.py:23–42` and `artifacts.py:213–240` check ancestry and declared file inclusion. This establishes the current behavior of those functions. The proposed ownership check is future work.

**Required for 1.1 and 5.2.** Bind the first initial writer to the exact recorded source baseline. Each next writer must start at the verified prior operator commit. Require the combined initial candidate delta to equal the authorized writer changes, with no unaccounted gap. Preserve the distinct failed-to-new check for correction. Exercise B → U → C on first advance, reload and Integration. Refuse the drift before dispatch and reject an injected candidate at Integration. Reuse the saved ownership declaration. Include its owner, path and permitted operation set in the authority reviewed before use so an expanded mapping cannot grant new scope.

## 5. Persistence, recovery and retry readiness

**Persistence.** D25–43 and O5–46, 159–204 support a small deterministic reducer over a single saved contract. The project lock spans admission, external work and outcome recording. Start and claim commit before external work. No independent editable projection is needed. Derive allowances from accepted authorizations in the same transaction as the reservation. The last permitted authorization must remain claimable when its reservation reduces the remaining balance to zero. Check ownership of that reservation on claim. A rejected preflight argument preserves it. Test this for retry 1, run-wide retry 8 and correction 2. Reject branching parents, invalidated approvals reused after a dependent start, and a negative gate with a downstream start. A stopped or complete run permits no new work. Later effect clearance or integrity invalidation grants no scheduling authority.

**New implementation observation for 1.2.** In WSL SQLite 3.45.1 I created a disposable WAL-mode database with `user_version=999`, closed it, and confirmed only the main file existed. Opening with the current `mode=ro` probe and calling `_validate_version` rejected 999. The main bytes matched, yet both `-wal` and `-shm` appeared and remained after close. SQLite documents this behavior for writable directories. [SQLite read-only WAL databases](https://www.sqlite.org/wal.html#read_only_databases)

O7–17 and D41 already require refusal without mutation. Keep AR-03 closed at the architecture level. Compare the directory entries and bytes before and after refusal, including the absent-sidecar case and existing recovery files. Check the version without an open that can create sidecars. Refuse if the version or recovery state cannot be verified safely. A stale header alone cannot establish authority when recovery files may contain newer state. `run_state.py:606–688` is a starting point for paths and locking, with this probe caveat.

**Retry matrix.** The evidence model supports a narrow first implementation once F2 is explicit. Missing verification capability means unknown. This applies to every domain the specific phase could reach. The current adapter's result and local process flags do not establish full effect evidence. See `execution.py:16–106`, `opencode.py:43–85,279–382` and `tests/test_opencode.py:290–348,385–474`.

| Observation | Permitted result |
| --- | --- |
| Invalid parameter before start | Refuse without spend. Retain any previously reserved slot. |
| Trusted transient failure before any preflight or external process | One supervised retry if the same inputs, verified checkout and budgets allow it. A start without a dispatch record still needs explicit resolution. |
| Role listing started, prompt absent | Check plugin and preflight effects independently. Lack of submission proves only the prompt boundary. Hold if any domain is unknown. |
| Provider error, timeout, uncertain delivery or possible surviving descendant | Persist the project hold with the outcome. Local exit, operator confirmation, stop and exhaustion cannot lift it. Require attributable terminal or exclusion evidence for every relevant operation. |
| Invalid adapter object or malformed reviewer response | An invalid object stays unresolved. An attributable completed call with malformed reviewer JSON can fail production. Check effect safety before a new attempt. A valid negative result follows the gate path. |
| Partial import or publication | Preserve the bytes. Quarantine local partial files and verify exclusive ownership, absence of surviving writers and exact restoration of affected checkout state. No partial activation or inferred success. |
| Release | Only a proven pre-effect failure or an enforced local-only preparation with quarantined outputs can qualify. A deployed or uncertain external action cannot be retried. |

**Evidence.** The new seal closes the gap in `run_state.py:872–925` and `tests/test_gate_provenance.py:677–698`. Positive deterministic recovery requires a trusted matching pass. A negative checkpoint cannot be reconstructed from diagnostics. Keep `Base127–157,177–221,241–266,300–322,343–350` as regression coverage. In particular, revalidate active producer links and checkout for indirect users, reject restored superseded QA and review results, and check pending receipt reconciliation after drift. A transient checkout mismatch can be restored only while the underlying authority is still current.

**Report classification.** Current QA parsing in `stage_evidence.py:139–172`, controlled response parsing in `reviewer.py:26–52` and first-false return in `checks.py:69–91` must converge on the single strict contract. Update prompt templates and handoffs together in 4.1. Test a malformed last review, both duplicate orders, a missing findings file and mismatched producers even when an earlier report is false. Blocked checks create neither a pass nor an actionable verdict. Keep full original pairs visible for unsupported targets. Only a typed negative Quality Gate can initiate remediation.

## 6. Worker isolation and human decision

| Level | Assessment and exit condition |
| --- | --- |
| A. Architecture | O220–241 and D63–77 make the boundary mandatory. Runner owns the database, lock inode and parents, sealed receipts, originals, retained objects, Git metadata, trusted index and publication. Worker sees verified read-only inputs and a bounded writable area. Reviewer tool restrictions remain in force. |
| B. Implementation | T2.1 says to qualify the worker. Explicitly include implementation of the restricted launch and verified import path in 2.1–2.3. Enforce the boundary for role preflight and prompt, including direct service calls. Current `orchestration.py:159–171` and `opencode.py:286–325` use the caller's project and environment. Ensure the trusted completion signal and seal cannot be supplied by the worker. |
| C. Environment qualification | The recorded WSL2 probe did not find Bubblewrap. Neither availability nor a successful containment test is established. Test the actual selected launch configuration on disposable WSL data with fake credentials. The tool's options define the protection achieved. [Bubblewrap security model](https://github.com/containers/bubblewrap/blob/main/README.md) |
| D. Live readiness | **Blocked.** The current review supplies no platform proof, approved credential path or provider-side effect qualification. A successful fake adapter cannot certify any of these. |

**Decision for the architect.** Approve a runner-controlled, restricted Linux worker on WSL2 as the qualification target, with a private attempt directory, scoped provider access and refusal when any required protection is missing. Bubblewrap is a candidate mechanism. If this cannot be demonstrated, keep live agent execution disabled and bring the specific failed capability back for review. No second runtime or platform needs to be designed now. Confirm F1–F3 and the clean operator-commit boundary before accepting the affected stages.

**Mandatory before first live dispatch**

1. Prove denied writes, replacement, rename, linking and deletion of the canonical state, parents, receipts, originals, retained source and Git refs. Test transient writes and escape via inherited handles, sockets, subprocesses, Windows interop and accessible host mounts. Check containment after exit and timeout. WSL exposes settings for both Windows process launch and mounted drives. [Microsoft WSL settings](https://learn.microsoft.com/en-us/windows/wsl/wsl-config)
2. Verify the allowed path too. Real restricted workers can read exact originals, write only owned attempt data and private temporary files, and return attributable results. The runner validates and publishes the complete group. No same-user fallback, broad home mount, canonical Git write path or agent-written seal.
3. Qualify equivalent OpenCode preflight and execution configuration, trusted role selection, plugin scope, effective read-only reviewer permissions and the actual credential and network boundary. Cover OpenAI OAuth refresh and DeepSeek API use without exposing credentials to project tools, logs or artifacts. Document how the chosen setup confines provider access and which effects remain unverifiable. Test refused access and late or missing completion using offline fixtures. Keep unknown operations held.
4. Require operator approval for the qualified profile and intended environment. Recheck the profile before use. Verify the selected model route for Todo Backend as `backend-developer` with `deepseek/deepseek-flash`. No automatic escalation. Start the later live E2E from scratch after the current lifecycle reaches the verification checkpoint.

Future Herdr integration must establish equivalent worker, completion and effect evidence before it can claim authority. A pane or worker directory cannot determine the canonical store. Herdr implementation stays deferred.

## 7. Implementation readiness and review checkpoints

The 18 open tasks form seven stages. T3 and T7 require human architecture approval. The following is an assessment of technical dependencies. This review supplies no substitute for that approval.

| Stage | Tasks | Earliest useful work and acceptance checkpoint |
| --- | --- | --- |
| 1 | 1.1–1.2 | Start offline after scoped approval. Verify both planning matrices, direct callers, F1 and the F3 baseline rule, unsupported-version preservation including WAL, canonical aliases, legal history and holds before enabling mutations. |
| 2 | 2.1–2.3 | After 1, implement under the approved boundary. Offline index, snapshot, path collision, publication and recovery tests can proceed before platform qualification. Split test evidence within 2.1 between implementation and real restricted-worker proof. Stage 2 acceptance requires both. |
| 3 | 3.1–3.3 | After 1 and 2 as written. Fake observations can test the reducer in isolation. Real preflight, descendant closure and any claimed effect exclusions depend on confirmed containment. Verify F2, stale claims, duplicate replay and closed holds before enabling retry. |
| 4 | 4.1–4.2 | Also depends on 1 and 2. Strict report validation and read-only route selection can be exercised with sealed fixtures independently of retry. Verify complete original delivery, incompatible targets, UI and security scope and stale maps. No remediation mutation. |
| 5 | 5.1–5.3 | After 3 and 4. Prove atomicity under faults. Keep 5.1 unavailable to callers until ownership and candidate checks pass. Test F3, alternating scopes, interrupted restoration, baseline reversion and fresh checks through final approval. |
| 6 | 6.1–6.2 | After 1–5. Expose one shared admission path. Check read-only inspection, duplicate authorization, reason codes, direct API parity, receipt reconciliation and one stage per advance. |
| 7 | 7.1–7.3 | After 1–6. Complete Backend and scoped full-stack fixtures, negative paths, offline suite, static checks and strict validation. Review the real boundary evidence separately from fake-adapter results. |

The written dependencies place 3–7 downstream of 2.1. Pure validator tests, in-memory history and disposable filesystem checks do not need a live provider or a working sandbox. Keep the formal checkpoints until qualified. Avoid extra milestones. Tests that assume files alone prove recovery or one final commit covers both writers must change, including `tests/test_approvals.py:395–443`. Retain the intent of the original approval, alias and gate provenance tests. Distinguish a worker's sealed import from the later clean operator commit. Reject a second writer while the first commit is missing, mismatched or partly restored.

## 8. Scope and validation record

The [pre-release policy](../../../AGENTS.md#pre-release-development-policy) at lines 20–34 applies. The current plan has a single schema and contract. O313–337 removes four former requirements and points to current replacements. The OpenSpec removal metadata requires no runtime conversion. No legacy reader, historical execution, old-binary test, transfer of approval authority or lineage admission is needed. Retain existing Todo evidence. The future E2E begins anew. F-E2E-01 and general planner prose validation remain deferred. Integration owns the diff. The verified original index addresses stale mapping visibility. Human Feedback, model escalation, parallelism and worktrees stay outside scope.

- Reused the completed Revision 2 strict checks for the same planning inputs. The named change passed, all five OpenSpec items passed, and all four planning artifacts were complete. The previous traceability check confirmed ten linked rows. Those results establish document structure. The findings above come from a separate semantic review.
- Compared the two deltas to their base requirement headings in memory. Orchestration has 4 modifications, 15 additions and 4 removals, yielding 40 requirements. Planning adds 3 for a total of 9. No historical execution obligation survived the effective-text check. Reviewed the surviving lock, approval, publisher, production and checkout requirements against D and T.
- Reused the original review's malformed-plan, QA duplicate and unchanged-file evidence at the same code revision. New local probes covered generic Release classification and serialization, external versus produced revision checkout verification, and the unsupported-version sidecar case. The checkout probe used a synthetic Git head. The SQLite probe used a standalone temporary database in WSL. No Harness run, adapter, provider or Todo state participated.
- This is an architecture review. No new runner, real worker isolation, approval flow or E2E has been certified. Only this follow-up report was added.
