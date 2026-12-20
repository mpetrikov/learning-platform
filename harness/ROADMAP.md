# Harness development roadmap

## Completed

1. WSL2 development environment.
2. OpenSpec initialization.
3. Shared [AGENTS.md](../AGENTS.md) instructions.
4. OpenAI and DeepSeek provider configuration.
5. [SDLC workflow](workflows/sdlc.md) design.
6. Reusable [agent roles](roles/).
7. Herdr integration and smoke testing.

## In progress

### 8. SDLC orchestration

- [x] [Workflow planning engine](../openspec/specs/workflow-planning/spec.md). OpenCode and Herdr plans include stage dependencies, artifact handoffs, and approval gates.
- [x] OpenCode execution adapter.
- [ ] Herdr execution adapter.
- [ ] Persistent execution state.
- [ ] Runtime approval gates, retries, and feedback loops.
- [ ] Deferred execution hardening (M3). Add bounded subprocess output handling and resource limits before enabling unattended or concurrent agent execution.

## Remaining

9. Quality gates and CI/CD.
10. Harness observability and LLM cost tracking.
11. Learning platform requirements and architecture.
12. Python execution environment MVP.

## Architectural requirements

- Keep the harness independent of agents and model providers.
- Use OpenSpec as the shared source of requirements.
- Support interchangeable OpenCode and Herdr execution modes.
- Keep UX/UI design and design review independent.
- Give agents direct access to original artifacts so requirements, decisions, and design details survive handoffs.
- Use isolated Git worktrees for parallel source changes.
- Route models based on agent role and task complexity.
- Require human approval for significant decisions.

## Maintaining this roadmap

Work on one milestone at a time. Implement it in tested increments and update this roadmap and the related OpenSpec tasks as work is verified. After each completed milestone, suggest a Conventional Commit message and leave the commit to the maintainer.
