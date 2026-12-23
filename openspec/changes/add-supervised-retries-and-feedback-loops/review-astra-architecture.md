# Independent architecture review — supervised retries and feedback loops

## 1. Final verdict

**CHANGES REQUIRED**

Keep the forward DAG, separate retry from product correction, and retain one explicit advance per stage. The main blocker is how a new attempt earns authority. A valid route, a clean Git checkout and matching file hashes can still describe the wrong work. The contract must let a second implementation reconstruct exactly the same legal next action, including after a crash.

I recommend withholding implementation approval until the blocking items in §12 have acceptance rules. This is a review of a proposal. The probes below describe today's v2 code. No v3 implementation was available to test.

## 2. Reviewed scope and source revision

Reviewed the working tree at `c256aa0460706aa1f35b60f2a1e7b98a9c074861`. The proposed change is untracked. Its SHA-256 prefixes identify the reviewed copies.

| Local shorthand | Reviewed file | SHA-256 prefix |
|---|---|---|
| P | [proposal](proposal.md) | 08427fe4181cf652 |
| D | [design](design.md) | 7045e350a9c17e40 |
| O | [orchestration delta](specs/workflow-orchestration/spec.md) | 90f2fd524a74c146 |
| W | [planning delta](specs/workflow-planning/spec.md) | d9a90da07e0515cd |
| T | [tasks](tasks.md) | 890582a30dc89eda |

References below use file line numbers. **Base** means [workflow-orchestration](../../specs/workflow-orchestration/spec.md). **Plan** means [workflow-planning](../../specs/workflow-planning/spec.md). Python, workflow, role and test paths are relative to [harness](../../../harness/). **E** means `/home/max/projects/harness-e2e-todo/records/todo-e2e-02`.

- Reviewed AGENTS.md, the existing working-tree ROADMAP.md update (85–100), workflows/sdlc.md and sdlc.json, both base specs, agent-execution, the planner, shared run boundary, SQLite validation, orchestration, evidence, publishers, approvals, adapter, CLI, role permissions and offline tests. The four existing line-ending differences are in .gitignore, AGENTS.md, harness/workflows/sdlc.md and opencode.jsonc.
- Traced the [supervised archive](../archive/2026-12-23-add-supervised-opencode-orchestration/design.md), tasks and original, follow-up, Stage 8 and [Stage 9](../archive/2026-12-23-add-supervised-opencode-orchestration/review-astra-stage9.md) reviews. Preserve H1–H5, M1–M6, L1–L2 and F1–F6 resolutions, especially strict outcomes, transitive checkout checks and inspection-only legacy passes.
- Checked the [foundation archive](../archive/2026-12-23-fix-foundational-workflow-contracts/design.md), tasks, foundation and follow-up findings, [Stage 4](../archive/2026-12-23-fix-foundational-workflow-contracts/review-astra-stage4.md) and [Stage 5](../archive/2026-12-23-fix-foundational-workflow-contracts/review-astra-stage5.md). Keep H1 controlled publication, M1–M4 original handoffs, task ownership and classification. L3 remains with [Herdr](../add-herdr-execution-adapter/tasks.md) 3.2. Reviewed that active proposal, design and agent-execution delta as future constraints.
- Strict OpenSpec validation passed. Built all 16 scope combinations in each planning mode in memory. Both gave two cases without implementation, two Backend-only, six Frontend-only and six with both. Ran focused in-memory v2 probes described in §12. No run creation, adapter execution, live database access, checkout changes or full test suite. The review uses saved E2E records. It does not certify today's live database or Git object availability.

**Independent evidence check.** E/stage-3.9/verification.json:2–37 and review-original-outputs.md:4–18 agree with the two originals. Code Review `e56b450129b84bb6b3c4d19172969686` succeeded as an execution. Its result was false. Findings lines 5–6 identify a schema that rejects a valid completion value and deeply nested JSON that bypasses the required 422 response. Testing `ee3eab36f24b49a1aef1c1b506cde54c` reported true.

E/stage-3.10/advance.json, verification.json:2–25, inspect.json and contract-and-recovery.md:3–38 show run `3a9d015ba762468c86561f2320d6f844`, gate `3b345009d62d4dbd995b86600560a930`, exit 1, nine successes, one failure, two pending, five skipped and no in-progress work. The verification PASS confirms that the gate failed safely. Its evidence has inputs, starting outputs and diagnostics. It lacks a typed negative checkpoint. Neither release stage started.

I matched the SHA-256 values of the 14 recorded output files under E against the inspection snapshot, including the findings (`7a3480b05d1f0f86`), result (`036e8a15a5dc6e7b`) and diff (`4098cf7f489c172f`). The saved review publication equals the output pair. Both upstream receipts match the saved review IDs and inputs. Reconstructing the two added files in memory from E/code-review-diff.diff:4–1223 reproduced the Backend digests for 692 test lines and 516 source lines. Integration `37af44cd4c0e4f87b31604baa8f60ea0` has a version 1 pass.

## 3. Architecture assessment

P:9–14, D:21–34 and O:5–28 agree on operator control. Preserve a single validator at both the Python and CLI boundaries. The planner should describe allowed routes. The store should decide whether this history can take one. The runner should own external work and trusted publication. Adapters should report what they observed. A report, model response or CLI flag cannot choose a destination or grant approval.

O changes only Base:80–102 and preserves its four scenarios. The remaining requirements still apply. In particular, Base:39 forbids execution after a terminal outcome, Base:58–78 governs interrupted work, Base:243 keeps malformed adapter outcomes unresolved, and Base:288–298 requires a verified pass for deterministic success. Define a retryable **attempt** failure separately from a terminal **run**. Recovering a negative checkpoint closes a failed attempt. It cannot satisfy the pass rule. No existing provision permits a legacy upgrade.

Herdr's proposed cleanup failure can follow a successful worker. Its pane acknowledgment proves neither submission outcome nor completion (Herdr delta:26–40,71–93). Keep phase and effect evidence optional and backend-neutral. A missing capability yields unknown. Keep one project writer now. Store project identity, execution location, attempt identity and artifact owner separately so a future worktree or pane never becomes a new source of execution authority.

## 4. State machine and persistence assessment

Format 3 is justified. V2 keys a stage by run and stage, ties start order to plan position, and requires a succeeded prefix (run_state.py:33–55,798–817). A second Backend start breaks that representation. Keep SQLite schema version, saved lifecycle policy version, and evidence versions independent. A supported database can contain a plan without loop authority or evidence valid only for inspection.

**Simplest safe model.** Keep the fixed contract and ordered, typed facts for each run. Store starts, one final outcome per start, authorizations, effect resolutions, approvals, publication checkpoints and invalidations. Derive the small active schedule, iteration, budgets and next stage on read. A cached projection is optional. If persisted, compare it to the derivation before every mutation. No second editable stage history, generic event platform, global clock across projects or backward edges are needed. Unique attempt IDs and a strictly ordered sequence within the store suffice. Order decisions relative to starts too.

| Operation | Required condition and durable result |
|---|---|
| Inspect | Read a consistent snapshot. Report historical outcome, current eligibility and project hold separately. Drift observed only here cannot write an invalidation. |
| Authorize retry | Current eligible failed or timed-out predecessor, same stage, iteration and exact inputs. Reserve one retry in both budgets and one pending start. Preserve any remediation context. |
| Authorize correction | Current typed negative gate and complete target-compatible feedback. Create one child of the active iteration, consume the allowance and invalidate the closure atomically. |
| Advance | Under the project lock verify the exact next slot, held work, current inputs, checkout and trusted role. Claim any authorization, reserve paths and commit the start together. Dispatch once outside the SQLite transaction, still under the lock. |
| Finish or resolve | Close the named open attempt once. Commit output activation with success. Keep unresolved work on hold through crashes. Reconciliation of a closed failure appends facts and cannot change its outcome. |
| Stop or exhaust | Stop is final for this run. Preserve a project hold for unknown effects. Exhaustion blocks only the action that needs the spent allowance. No fallback to a parent candidate. |
| Complete | Require current Release and final decision with all evidence verified. Later drift can invalidate confirmation. Completion must not reopen execution. |

A rejected decision blocks its descendants. A pending receipt supports only the existing matching reconciliation. Reapproval before dependent work starts must use a new decision identity and preserve invalidations. Search the **whole history** for dependent starts, including failed and superseded work. A reset to pending cannot unfreeze an approval (Base:179–221, run_state.py:973–1055).

## 5. Technical retry assessment

D:53–64 correctly separates status from safety. The practical boundary should be explicit.

| Observation | Safe first-version action |
|---|---|
| Invalid timeout or argument before start | Refuse without spend or dispatch. Preserve an already reserved authorization. |
| Proven failure before any external call | A typed, retryable launch failure can qualify after inputs and checkout verify. A committed start with no outcome still needs named resolution. |
| Role preflight launched, prompt absent | Check the preflight itself. Allow only proven bounded effects. A missing role or unsupported contract needs correction outside retry. |
| Provider or network error, late timeout, child still possible, lost acknowledgment | Hold across runs. Require independently verifiable finality for every relevant local and remote action. Unknown stays blocked. |
| Invalid stream or malformed structured reviewer text | A trusted adapter failure or a distinct completion failure may qualify after effect checks. An invalid adapter object leaves the attempt unresolved. |
| Partial source or publication | Retain bytes and disposition before any restoration. Require a verified return to the exact start, owned paths only, and no surviving writers. Quarantine incomplete files. |
| Release | Allow only proven pre-effect failure or an enforced local-only attempt with quarantined output. No retry on uncertain external delivery. Human release approval remains mandatory. |

One extra attempt per stage per iteration, eight per run and two correction iterations are defensible pilot ceilings, pending human approval. They limit authorizations. Total agent cost also depends on the scope and model. A full-scope happy path has 11 agent stages. Two one-target correction rounds add up to ten agent calls and eight technical retries can take the total to 29. Gates, approvals and retries of deterministic checks do not add LLM calls. A failed correction consumes its iteration. Retrying it keeps that iteration. A second product correction needs a new negative candidate. Reject Boolean, negative, unsupported or overflowing limits and do not restore allowances on restart.

## 6. Product remediation assessment

Keep the negative Quality Gate for the first version. It is local and deterministic. Its value is a single complete set of findings and one authorization point. Today the handler returns on the first false result. Input resolution validates result identities but the gate does not receive all findings (checks.py:69–91, stage_evidence.py:58–82, workflows/sdlc.json:181–190). Resolve both halves from each successful producer. Validate the entire set before classifying any negative. A false QA result plus a malformed Security report is an integrity or completion problem until both are trustworthy.

| Source | Permitted target within the approved implementation scope |
|---|---|
| Testing or Code Review | Applicable Backend or Frontend with ownership of the entire correction |
| Design Review | Frontend when UI applies, with original design system, UI artifacts and approval |
| Security Review | Applicable owner of the implementation defect only |
| No applicable writer, conflicting owners, shared writes, ambiguity or change of approved contract | No route. Explain the blocker and retain every finding. |

Intersect the target sets of **all** negative sources. The operator must classify content and accept responsibility for scope. Harness can verify source identity, ownership, route, receipts and changed paths. It cannot infer semantic correctness from Markdown. Pass the originals as untrusted task data, separate from operator intent and trusted instructions. Test a finding that requests another role, path, approval or shell action. Reject any resulting boundary violation even if the agent follows that text.

**Direct remediation alternative.** After QA false, an early return can save one Code Review and up to two optional reviews on a doomed candidate. After the last applicable review it saves zero LLM calls. The cost of waiting is real if a later reviewer fails technically and exhausts its allowance. No gate can then form, even with a verified earlier defect. Show that terminal reason. Direct return needs a partial report set, explicit cancellation of pending reviews, a new authority source and a rule for later conflicting findings. It offers no model saving in this E2E. Do not add both paths now.

## 7. Artifact integrity assessment

Use the saved map as a template. Give every generated file an immutable producer and an exact path, with separate destinations for decisions. Keep mutable source paths distinct from immutable originals. Pin baseline, failed commits and later candidates against Git collection. Snapshot uncommitted starting, final and partial files, including absence and file type. Serve retained bytes by digest and purpose. An archived source reference must never trigger a checkout of that revision during current work.

For a controlled group, reserve all destinations and persist trusted expected bytes or digests and the validated decision before publication. After writing, verify every file and input. Commit complete evidence and activation together. Preserve the following boundaries (D:80–91,109, O:78–99, reviewer.py:57–125, tests/test_reviewer.py:250–274,358–410).

| Last durable fact when the runner dies | Permitted recovery |
|---|---|
| Reservation, one file, or two loose files without a complete trusted checkpoint | No activation or inferred success. Retain the group. Resolve safely as failed or stopped. No publication replay. |
| Complete trusted checkpoint before final commit | Recheck ownership, full bytes, attempt, inputs, checkout and effects. Finalize only that attempt. A negative gate can finalize only as failed. |
| Committed outcome and bindings | Return the recorded state. No second publication or start. |
| Pending approval receipt | Existing explicit reconciliation by the same operator for the same decision and review. Preserve conflicts. Never resurrect a superseded pending decision. |

Use no-follow traversal and fresh no-clobber creation. Reject absolute paths, traversal, reserved directories, normalized aliases, parent/child collisions, symlink swaps, hardlinks and tracked destinations. Check against all retained paths, inputs, receipts and other runs. Validate at reservation, publication and use. A Git ignore rule or an identical pre-existing file does not prove ownership. Compare artifacts.py:39–55,81–162 with reviewer.py:67–105. Distinguish matching receipt reconciliation from fresh publication.

## 8. Revision invalidation and release safety

The shipped graph is suitable. A correction invalidates the target, its outputs, every stage and artifact consumer to a fixed point, Integration and its diff, Testing, every applicable review, Quality Gate, Release and final decision. Traverse approval uses too. Do this before any new dispatch. Never traverse a historical feedback input as an active prerequisite. For the same failed gate there cannot already be a valid downstream Release or pending final decision under this graph. Reject such a history. Test stale receipt substitution separately.

Backend-only and Frontend-only replace only that owner. UI alone activates Frontend. Keep UX inputs and approvals current and repeat Design Review. Security-sensitive scope always repeats Security Review. With both writers, retain only an independent producer whose inputs, committed files and check report still verify. Test a second iteration that switches target. Skipped stages stay skipped. Without a writer, Integration still requires the baseline and no remediation is possible.

Require a clean changed descendant of the **failed** commit. Check permitted paths against the failed tree, then publish the **original baseline** to new candidate diff including additions, edits and deletions. Check the active producer chain on direct and indirect reads, recovered completion, Release dispatch, approval inspection, decision, reconciliation and final completion. Verify fresh Release outputs too. No receipt or gate file alone has authority. A clean checkout restored after temporary drift can satisfy the same still-current evidence (Base:252–257). Restoring bytes after recorded invalidation, an old path or the parent checkout cannot undo supersession (Base:129–134,193–198). Tests in test_gate_provenance.py:83–147,274–305,382–439,496–556 are the regression floor.

## 9. Legacy compatibility

Use one canonical database and lock per root for v1 of this feature. Create v3 only at an eligible fresh root. A v2 root remains v2. Allow inspection with the compatible reader and original operations with the matching build. Refuse v3 initialization there. Probe version read-only before any writable open, preserve database and recovery files together, and fail closed on missing, ambiguous, corrupt or unsupported state. Never select a store from a run ID or fall back on lookup failure.

Use the existing database path so the current v2 binary rejects v3 at its version check. Verify this with an actual previous build against disposable data. Keep the same canonical lock, including aliases. No side-by-side stores, downgrade, silent conversion or deletion to roll back. Resume only with the matching build and intact state. A separate root still requires verified cessation of earlier work and separation of external effects. A root change cannot cancel an uncertain deployment. See run_state.py:606–702 and tests/test_run_state.py:92–182,295–383.

## 10. Recommended E2E continuation strategy

| Option | Integrity, compatibility and implementation cost | Operator work, approvals and time |
|---|---|---|
| A. In place | Unsupported. A v2 row loses the original outcome on reset. No authorized reverse input, versioned negative gate or safe second output namespace. | No lawful call count or completion time. Reusing old approvals cannot authorize an edited plan. |
| B. Migration or separate continuation record | An in-place importer must prove the entire old history and fence old binaries. An append-only continuation can avoid rewriting v2 but must define which old decisions still authorize new work, bind two clocks and validate the handoff. High cost for one case. | A narrow bridge could resume with Backend, QA, Code Review and Release, four agent calls. Skipping fresh upstream approvals requires an explicitly approved transfer rule. New contract approval and source validation remain necessary. |
| C. New v3 run with verified lineage | Keep v2 immutable. Import historical inputs only. Reuse the normal scheduler and fresh receipts. Lower migration risk and reusable for other successors. Still needs a small admission contract. | Seven normal Backend-only agent calls from Requirements through Release, including three upstream calls. Fresh Requirements, Architecture and final approvals. More operator time per run, less special recovery logic. |

Counts assume success on the first try, exclude deterministic gates and human decisions, and count stage executions rather than provider-internal calls. No wall-clock guarantee follows. The recorded Requirements, Architecture and Planning intervals alone total about 6 minutes 40 seconds (E/stage-executions.tsv), plus human review. B saves these calls but adds a new trust path. A recurring large volume of verified continuations could change the trade-off.

**Recommendation for Todo.** Choose C in a separate, narrowly reviewed admission change before any live execution. The current change can demonstrate real in-run remediation on a disposable offline fixture. It cannot finish this v2 run. A successor can finish the product E2E while the old run remains failed. It will not demonstrate a live v3 negative-to-positive loop unless a new negative actually occurs.

1. Verify the source root, store integrity and absence of unresolved effects under compatible tooling. Bind both failed-run history and the reviewed run ID, Integration, Backend, QA, review and failed gate attempts. Verify plans, approvals, receipts, artifacts, Git objects, baseline `032cbcedfe78875f88912e86795a460ed3d560ca` and candidate `38605227a53b06ba694b0dec84c33a5912d4f06a`. Recompute the original diff. Refuse missing proof. Never convert the diagnostic into a v3 gate.
2. Use an isolated fresh root with a verified clean copy of the failed candidate as the successor baseline. Preserve the older baseline and full original diff as history. The successor's normal diff then covers corrections only. Supply both comparisons to review if whole-product review is required. Do not silently substitute one range for the other.
3. Bind a read-only, content-verified source manifest to the **first ordinary Backend attempt**. Include the original result, complete findings, failed revision and diff, prior implementation, tests, check report and prior plan. Resolve relative links safely. Provide new approved inputs, separate operator intent and fresh output paths. The existing change reference string cannot provide this provenance. Verify the effective backend-developer route to `deepseek/deepseek-flash` before dispatch. Record actual model only with attributable evidence.
4. Follow normal Integration, QA, Code Review, Quality Gate, Release and approval. No inherited pass, counter reset within a run, manual repair of v2 or synthetic negative. If completing the same run ID is essential, C cannot meet that objective. Only a separately approved versioned continuation could address it.

## 11. Scope and implementation sequence assessment

All 20 tasks have useful coverage. The main dependency error is that 4.2 makes authorization available before 5.1 supplies its mandatory transaction. Keep 4.2 read-only until that transaction exists. Do not expose a partial service through Python while waiting for the CLI.

| Stage and task references | Acceptance review |
|---|---|
| 1 · T:7–11 | 1.1 needs plan topology tests through direct callers. 1.2 needs legal-history replay and corruption tests before storing a cache. 1.3 needs a concrete admission rule first. Test v2 inspection on unchanged bytes and v2 execution on a different copy. |
| 2 · T:15–19 | 2.1 must reserve a fresh namespace at creation, including direct API calls. 2.2 needs enforced history protection, retention after Git collection and partial source restoration. 2.3 needs crashes both before and after the complete checkpoint, including agent-written outputs. |
| 3 · T:23–27 | 3.1 should establish observable phases before eligibility logic. 3.2 should test duplicate keys after progress and concurrent different keys. 3.3 should prove holds on closed attempts across runs and real recovery without replay. |
| 4 · T:31–35 | 4.1 can proceed after 1 and 2 independently of retry authorization. 4.2 can compute allowed targets. Couple its mutation to 5.1. 4.3 needs a Frontend/UI fixture and a retry of a correction with all historical inputs preserved. |
| 5 · T:39–43 | 5.1 must share the authorization transaction. 5.2 needs path ownership, unchanged target files and extra tree changes. 5.3 must test an early Release plan as well as fresh evidence on the shipped graph. |
| 6 · T:47–50 | 6.1 can expose read-only views earlier. 6.2 needs namespace creation options, explicit check selection, effect evidence schema and refusal exit tests. Preserve existing advance behavior including waiting for approval (__main__.py:47–58,77–101). |
| 7 · T:54–58 | 7.1 is a good first vertical fixture. 7.2 needs a Frontend-only run, no-writer refusal, alternating targets, and an interrupted second correction. 7.3 should preserve both planning matrices, full offline tests, static checks and strict validation. |

Deferring human comments and rejection loops is justified. E/e2e-findings.md:3–25 confirms F-E2E-01 is about delivery of human comments. Do not treat comments or remediation notes as amendments. For F-E2E-02, E/implementation-tasks.md:73–79 assigns the diff to review. Preserve the plan, show the conflict and enforce Integration ownership. General validation of planner prose can wait. F-E2E-03 is in scope. An attempt-specific path can break relative links in the immutable plan (E/implementation-tasks.md:55,73). Give agents a verified index of originals and distinguish stale references, including links inside historical material. A root map must never satisfy a missing binding.

## 12. Findings ordered by severity

### AR-01 · High · Blocking · Incomplete plan validation can admit early Release

**Contract and evidence.** Confirmed v2 acceptance gap and v3 architectural risk. D:27,72–76, W:7–22, O:103–113, Plan:38–43, run_state.py:496–600,826–834,941–952, workflow.py:150–159, orchestration.py:104–138,167–172.

**Scenario and impact.** I built a Backend plan, gave Release only Integration and integrated-revision, and moved it before Testing. The same classification, serialization, reload and SDLC validators used by create accepted it. A second plan with Code Review output_contract cleared also passed. No store or dispatch was used. A policy may list every recheck while the actual graph makes Release ready first or uses direct-file review. The current runner follows that order and the configured handler map.

**Resolution.** Check effective scope, unique producers, exact stage kinds, roles, controlled publication, mandatory approval and artifact edges, check identities and ordering at creation and reload. Enforce a separate active-candidate prerequisite at Release, recovery and final approval even for malformed plans. Reject missing required producers, skipped applicable checks and weaker handler substitution. Require zero adapter calls. Preserve valid generic and historical contracts.

### AR-02 · High · Blocking · History lacks a complete authority derivation

**Contract and evidence.** Architectural risk. D:29–49,107–109, O:80,117–136, T:10,25–27,41, Base:25–40,198. Compare run_state.py:798–817,973–987 and tests/test_run_state.py:206–294.

**Scenario and impact.** Two authorization IDs name the same failed attempt with different request IDs. Both fit the run cap. Or iteration 2 branches from 0 while a plausible active row carries a success from 1. Unique IDs, monotonic starts and a matching current status do not prove eligibility at each start. An apparently valid projection can allow two retries, skip a review or reopen an upstream decision.

**Resolution.** Specify §4 as a replay invariant. Require one linear parent chain, one current slot, one eligible predecessor per repeat, one accepted successor per failure, one claim per authorization, no overlaps, legal outcome/checkpoint combinations, exact input and producer links and budgets derived from accepted authorizations. Recompute invalidations and decision use at each step. Reject orphan, foreign, future, conflicting or post-terminal facts and cache disagreement before writes. Bind request key to run, operator and canonical intent. Look up an exact duplicate before stale-token rejection. Return the original result without recreating authority. Compare-and-set new requests against the inspected version.

### AR-03 · High · Blocking · Store selection is still an open architecture decision

**Contract and evidence.** Open decision with a concrete failure mode. D:147–153, O:138–145, T:11, Base:44–49,58–68, run_state.py:159–162,613–615,649–677,855–870.

**Scenario and impact.** A v3 attempt leaves uncertain work after the lock is released. A v2 binary later acquires the same lock and queries only its own stages in runs.sqlite3. A second database and a v3-only cross-store check cannot stop that binary. A closed timeout can be invisible even to an in-progress-only query. Concurrent external work is possible despite serialized commands.

**Resolution.** Adopt §9 or prove bidirectional exclusion before implementation. Define root ownership, version selection, handling of recovery files, read-only behavior, old-binary refusal and rollback. Test old-after-new and new-after-old, missing state, lock alias, crash, finished hold and unrelated root. Do not make the safety property conditional on an undocumented deployment choice.

### AR-04 · High · Blocking · No verifiable effect clearance contract

**Contract and evidence.** Open decision and interface gap. D:53–64,109–123,153, O:33–48,124–127, T:25–27. execution.py:45–55,65–106, opencode.py:43–76,289–380, tests/test_opencode.py:290–348,385–474, agent-execution:158–177.

**Scenario and impact.** Prompt launch fails after role preflight loaded plugins. A preflight timeout can explicitly report no prompt submission. Neither proves no activity. A timeout after submission may leave a descendant or remote action alive. A user-supplied file plus a stopped flag cannot establish finality. The opposite interpretation would block even a verified missing executable. The existing result has no trusted phase fields and its validator checks an exact field set.

**Resolution.** Define a versioned, attempt-bound observation with phase, dispatch certainty, effect domains, operation IDs, verifier, terminal evidence and disposition. Record intent before each external boundary. Only trusted observations or independent checks can clear a domain, for example a verified empty execution sandbox that prevents process escape plus excluded remote capabilities, or authoritative final status for the matching remote operation. Reject stale, unrelated, self-asserted or unverifiable claims. Without a verifier, limit eligibility to proven safe cases in §5. Make the project hold atomic with failure and independent of stop or exhaustion. Specify how a held finished attempt can only append reconciliation. Keep old adapter evidence decodable.

### AR-05 · High · Blocking · Historical originals are writable by the actor being checked

**Contract and evidence.** Architectural risk. P:29, D:80–91,103, O:71,80–90, T:17–18. harness/README.md:272–281, root opencode.jsonc:33–61, artifacts.py:39–78, reviewer.py:57–105.

**Scenario and impact.** An implementation worker with the caller's access follows an instruction in genuine findings and overwrites an ignored original or deletes a retention ref. Later comparison can detect permanent loss but cannot recover the bytes. Temporary replacement and restoration can escape comparisons. Same-user private paths also leave SQLite, lock identity and approval receipts exposed. Read-only reviewer configuration does not constrain the developer.

**Resolution.** Define the trust boundary before promising immutable history. Keep canonical state, receipts, pinned objects and retained bytes under runner-only control. Give workers read-only original views and a bounded writable area for owned outputs. Protect parent directories, Git metadata and lock paths as well as files. Import verified output through the runner. Test denied writes, rename/link swaps, transient replacement and deletion by a real restricted worker. A prompt-only fixture cannot prove this guarantee. If isolation is unavailable, explicitly narrow the trust claim and obtain architecture approval for the residual risk.

### AR-06 · High · Blocking · Agent recovery can certify files without a producer

**Contract and evidence.** Confirmed gap if v2 recovery is reused. D:91,109, O:94–99, Base:72–78,161–166. run_state.py:312–331,872–925, stage_evidence.py:228–254, tests/test_run_state.py:329–369 and test_gate_provenance.py:677–698.

**Scenario and impact.** The runner commits a Testing start and crashes before dispatch. The attempt ID, revision and fresh destinations are inspectable. Someone later supplies a matching positive JSON and a defect file with their digests. Starting absence, new content and matching identity all hold. The existing crash test even creates files after the worker exits. An unexecuted check could become current and enable Release.

**Resolution.** Require trusted attempt-bound production evidence for agent-written groups as well as controlled publication. Use a runner-sealed manifest from an attributable completed execution or an equivalently verified isolated worker handoff. No dispatch proof or no trusted completion record means no recovered success. Specify the safe failure or stop path for that case. Test a fabricated post-crash group and a genuine sealed group with a failed SQLite commit. Preserve legacy semantics separately.

### AR-07 · High · Blocking · A valid descendant can contain unauthorized edits

**Contract and evidence.** Architectural risk. D:70–74,103, O:65–76,103, T:42, checks.py:26–42, artifacts.py:213–240, workflows/sdlc.json:81–121.

**Scenario and impact.** Backend fixes an owned file and also changes an unmapped shared configuration. The new tree is different, the recorded Frontend files still match and all declared Backend changes appear in the baseline diff. The current subset check accepts extra changes. The review diff exposes the extra file only after the scope decision. An unrelated edit can travel under unchanged approvals.

**Resolution.** Require the full failed-to-new tree delta to be within approved target ownership, including deletions, both ends of renames, modes, links and extra files. Reject ambiguous overlap before dispatch and verify again at completion and Integration. Compare the approved starting tree with the actual start again after authorization. Preserve the independent full baseline diff. Add a clean descendant with an extra unrelated change as a refusal test.

### AR-08 · High · Blocking · Ambiguous QA results and incomplete feedback pairs

**Contract and evidence.** Confirmed parser behavior and missing acceptance rule. D:68–70, O:52–67, T:33–35, stage_evidence.py:117–160, reviewer.py:26–52, checks.py:74–83, roles/qa-engineer.md:12–22.

**Scenario and impact.** With the saved QA identity and an in-memory report containing duplicate passed fields, false followed by true, verify_report returned True with the matching digest. The controlled reviewer parser rejects duplicates. A false result with an empty defect file or a coverage blocker also lacks a verified implementation defect. Depending on the reader, the same evidence could permit Release or route unnecessary changes.

**Resolution.** Use one unambiguous versioned result schema at production, recovery, gate evaluation and reload. Reject duplicate keys, ambiguous identity and malformed values. Require a distinct nonempty current findings binding for every negative, including QA. Define how blocked or unrun checks are distinguished from actionable defects. Reject mixed or unsupported dispositions. Require every applicable report to validate before saving the typed negative. Test both duplicate orders, a missing last pair and multiple incompatible targets.

### AR-09 · Medium · Blocking · Normal source corrections can never complete under existing production rules

**Contract and evidence.** Confirmed compatibility conflict. D:64,74,85, O:71,103, T:18,25,42, stage_evidence.py:228–254, README.md:228 and tests/test_approvals.py:414–443.

**Scenario and impact.** A two-file Backend mapping starts with A and B. Only A needs correction. The in-memory production validator rejected this case because B retained its digest. Rewriting every file or test to satisfy freshness creates unrelated changes. Also, the existing full-stack fixture commits both scopes immediately before Integration. A mandatory clean start for the second writer would block that fixture.

**Resolution.** Separate immutable file carry-forward from generated report freshness. Bind unchanged owned files to verified prior evidence and record the changed subset with a fresh implementation report. Require actual permitted tree change for remediation. Define how a source file reverted to baseline is handled. Decide whether a clean operator commit is needed between writers or a precise protected snapshot suffices. Document who restores and verifies HEAD, index, tracked and untracked paths after preserving partial work. Never discard unrelated edits. Test restart during restoration and an unchanged sibling test file.

### AR-10 · Medium · Non-blocking · Staging can expose half of the correction transaction

**Contract and evidence.** Confirmed task ordering discrepancy. D:43,72, O:52, T:31–43.

**Scenario and impact.** A service that accepts 4.2 independently can consume a budget or publish an authorization before 5.1 invalidates the old schedule. Tests or direct callers can observe an impossible intermediate state even if CLI work is deferred.

**Resolution.** Keep 4.2 as inspection and validation only until 5.1 is available. Enable the mutation and its crash tests in one checkpoint. No separate subsystem or additional milestone is required.

## 13. Required changes before implementation

1. Specify the state derivation and hard admission rules in both deltas. Include the malformed-plan and contradictory-history cases in AR-01 and AR-02. Require atomic budget spend, request replay semantics, and revalidation on claim.
2. Decide the root/store policy, trusted effect proofs, hold release and worker protection model with the human architect (AR-03–05). Approve the pilot ceilings or replace them with explicit supported limits. Keep validation independent of future defaults.
3. Define which publication and recovery evidence can establish success, failure and an actionable product verdict (AR-06, AR-08). A complete durable negative must never become a technical retry of the same verdict.
4. Specify the ownership delta, per-file provenance, restore procedure and full-stack checkout boundary (AR-07, AR-09). Add normative cases for Frontend/UI, Security, no writer, alternating targets and direct Release before checks. W:12 covers only Backend and O:103 alone does not require a changed descendant or define carry-forward.

These decisions affect behavior and authority. SQL table names, serialization of the trusted index and the private Git ref prefix can wait.

## 14. Non-blocking improvements

- Combine the mutation checkpoints in AR-10. Keep a single implementation of eligibility for inspect, authorization and start, with read-only inspection and explicit mutation modes.
- Report action-specific reasons such as unresolved remote effects, incompatible target sets, failed upstream verification and exhausted allowance. Distinguish a historical failure from the current block.
- Keep lineage, human feedback, planner prose validation, automatic model selection, parallel writers and Herdr execution outside this change. Preserve the existing deferred subprocess limits before any unattended execution.

## 15. Recommended implementation checkpoints

| Review point | Evidence required to proceed |
|---|---|
| Before mutation | Approved policy and store rules, both scope matrices, direct-plan probes, legal and illegal history fixtures, old binary isolation and no writes on refusal. |
| Before external dispatch | Worker access tests, immutable history after source changes and Git collection, path attacks, all publication crash boundaries and a forged recovery rejection. |
| Before enabling retry | One safe pre-launch retry, independent effect checks, stopped-but-held project, crash before and after dispatch, duplicate requests, competing advances, restart and both budget limits. |
| Before enabling remediation | Full negative matrix, original handoffs to both roles, atomic supersession and no old authority after failure. Verify a retry of remediation preserves the same feedback. |
| Before CLI acceptance | Fresh descendant and independently reproduced diff, carried scope verified, all required checks repeated, zero early Release calls, fresh decision and receipt, drift and restoration tests. |
| Before close | Backend and scoped full-stack end-to-end fixtures through normal entry points, additional scope refusals, legacy regressions, offline suite, static checks, strict OpenSpec validation and independent review of recorded outcomes. |

This report grants no execution, migration, replacement-run or release authority.
