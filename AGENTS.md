# Engineering Guidelines

## Development Workflow

- Use OpenSpec for new features and changes to system behavior.
- Review relevant specifications before implementation.
- Obtain approval for significant architectural decisions before implementation.
- Implement changes incrementally.
- Keep OpenSpec tasks synchronized with verified implementation progress. During a supervised run, record progress in the run state and mapped verification reports. The operator reconciles the editable OpenSpec `tasks.md` after the run closes. Preserve all bound task evidence.
- Validate the implementation before archiving a change.

## Architecture

- Prefer simple, modular and maintainable solutions.
- Follow separation of concerns and explicit module boundaries.
- Avoid premature abstractions and unnecessary dependencies.
- Keep business logic independent of infrastructure where practical.
- Document significant architectural decisions.

## Pre-release development policy

The project is currently in pre-release development and has no production consumers requiring backward compatibility.

- Breaking changes are allowed.
- Backward compatibility is not required.
- Internal APIs, CLI contracts, database schemas, artifact formats, and workflow contracts may be redesigned or replaced.
- Remove obsolete implementations instead of maintaining compatibility layers.
- Do not introduce migrations, legacy adapters, deprecated interfaces, or compatibility branches unless explicitly requested.
- Existing test runs may be abandoned and recreated using the current architecture.
- Prefer the simplest correct architecture over preserving previous design decisions.
- Preserve correctness, security, integrity, and test coverage for the current contract.
- Do not silently delete existing user data or historical test evidence.

This policy remains in effect until an explicit decision to establish a stable release and backward compatibility guarantees.

## Code Quality

- Write readable, type-safe and testable code.
- Follow existing project conventions.
- Add tests for new functionality and bug fixes.
- Run relevant tests and static analysis after changes.
- Do not modify unrelated code.

## Security

- Never commit credentials, API keys or secrets.
- Treat external input as untrusted.
- Never execute untrusted user code directly on the host.
- Apply least privilege and resource isolation.

## Agent Collaboration

- Keep development workflows independent of specific AI providers and coding agents.
- Use repository files as the persistent source of shared context.
- Do not rely on context from previous agent sessions.
- Review active OpenSpec changes and unfinished tasks when resuming work.
- Avoid overwriting changes made by other agents.
- Report completed work, verification results and outstanding issues.
- Ask for clarification when requirements are ambiguous.

## SDLC Workflow

Follow the development lifecycle defined in `harness/workflows/sdlc.md`.

All agents must respect artifact dependencies, approval gates and applicable quality gates.
