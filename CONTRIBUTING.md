# Contributing to ITOps AI Agent

**Author & Maintainer:** Subrit Dikshit  
**Email:** subrit@gmail.com · subrit@quectosofttech.com

Thank you for contributing. Issues, pull requests, discussions, documentation fixes, and testing feedback all help improve the project.

---

## Before You Start

- Read the [README](README.md) to understand the architecture, capabilities, and deployment model.
- Check the repository issues for existing bug reports or feature requests.
- For larger features, new integrations, or workflow changes, open a discussion before implementation.
- Review the [LICENSE](LICENSE) to understand permitted free use and commercial use terms.

---

## Setup

```bash
git clone https://github.com/YOUR_USERNAME/itops-ai-agent.git
cd itops-ai-agent

python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -e ".[dev]"

cp .env.example .env
make test
```

If the repository includes Docker-based local infrastructure, you can also use:

```bash
make docker-run
```

---

## Ways to Contribute

| Type | Examples |
|---|---|
| 🐛 Bug fixes | Agent execution, approval flow, tool wrappers, API behaviour |
| 🔌 Integrations | New LLM backends, alerting systems, cloud connectors, local runtime support |
| 🛡️ Safety improvements | Guardrails, approval policies, prompt injection handling, command controls |
| 📈 Observability | Metrics, logging, tracing, dashboards, reliability tooling |
| 🧪 Tests | Unit, integration, workflow, and regression coverage |
| 📝 Documentation | Setup guides, architecture notes, usage examples, operational runbooks |
| ⚡ Performance | Latency, concurrency, caching, and orchestration improvements |

---

## Commit Convention

Use clear, scoped commit messages:

```text
feat(scope): add a new capability
fix(scope): resolve a bug
docs(scope): update documentation
test(scope): add or improve tests
refactor(scope): internal code improvement without behaviour change
chore(scope): tooling, CI, dependency, or maintenance updates
```

Examples:

```text
feat(approvals): add policy-aware escalation for destructive commands
fix(api): handle timeout propagation in streaming execution endpoint
docs(readme): update deployment and local model setup steps
test(tools): add regression tests for file and network tool wrappers
```

---

## Pull Request Checklist

- [ ] The change is focused and clearly described.
- [ ] `make test` passes.
- [ ] `make lint` passes, if available.
- [ ] New configuration is documented.
- [ ] API or workflow changes are reflected in `README.md` or `docs/`.
- [ ] No secrets, tokens, or credentials are committed.
- [ ] New behaviour includes tests where practical.

---

## Code Standards

- Prefer clear, typed, maintainable Python.
- Keep modules focused and avoid large, tightly coupled changes.
- Preserve safety controls for command execution, approvals, and sensitive resources.
- Add comments only where they improve clarity around non-obvious logic.
- Keep user-facing examples accurate and runnable.

---

## Community Standards

By participating in this project, you agree to follow the [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

---

## Questions

Open a repository discussion or contact: **subrit@quectosofttech.com**
