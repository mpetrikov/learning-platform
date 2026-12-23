# ai-harness

Harness is infrastructure for controlled AI execution. It coordinates work through explicit artifact handoffs, persistent run state, and human approval gates. SDLC Harness is the first specialized workflow and supports supervised software development.

The Python package is `harness`. From the repository root, preview an SDLC plan without invoking an agent or model provider.

```sh
python3 -m harness plan --mode opencode
```

- [Setup, operation, and offline verification](harness/README.md)
- [Harness development roadmap](harness/ROADMAP.md)
