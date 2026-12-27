# Contributing to Isaac Sim MCP Server

Thank you for your interest in contributing to Isaac Sim MCP Server! We welcome contributions from the community and are grateful for any help you can provide.

## How Can You Contribute?

- Reporting bugs
- Suggesting new features or tools
- Improving documentation
- Submitting pull requests with bug fixes or new features
- Adding support for new Isaac Sim versions or robots

## Getting Started

### Prerequisites

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) (recommended) or pip
- NVIDIA Isaac Sim installed
- Git

### Setting Up the Development Environment

1. Fork the repository and clone your fork:

   ```bash
   git clone https://github.com/<your-username>/IsaacSim-MCP.git
   cd IsaacSim-MCP
   ```

2. Install dependencies:

   ```bash
   uv sync
   ```

3. Install pre-commit hooks (runs Ruff lint and format on every commit):

   ```bash
   uv run pre-commit install
   ```

### Code Style

This project uses [Ruff](https://docs.astral.sh/ruff/) for linting and formatting. Please ensure your code passes all checks before submitting:

```bash
uv run ruff check .
uv run ruff format .
```

## Did You Find a Bug?

- **Ensure the bug was not already reported** by searching the existing [GitHub Issues](https://github.com/Tim0320/isaacsim-mcp-server/issues).
- If you cannot find an open issue addressing the problem, [open a new one](https://github.com/Tim0320/isaacsim-mcp-server/issues/new/choose). Use the **Bug Report** template and fill in as much detail as possible.

## Do You Want to Request a Feature?

- Check the [existing feature requests](https://github.com/Tim0320/isaacsim-mcp-server/issues?q=label%3A%22Feature+request%22) to see if someone has already proposed it.
- If not, [open a new feature request](https://github.com/Tim0320/isaacsim-mcp-server/issues/new/choose) using the **Feature Request** template.

## Create a Pull Request

1. **Create a branch** from `main` for your changes:

   ```bash
   git checkout -b feature/my-new-feature
   ```

2. **Make your changes** and commit with clear, descriptive messages.

3. **Run the linter** to ensure code quality:

   ```bash
   uv run ruff check .
   uv run ruff format .
   ```

4. **Run the tests**:

   ```bash
   uv run pytest
   ```

5. **Test with a running Isaac Sim instance** (required):

   Unit tests alone are **not sufficient**. You must open Isaac Sim and verify your changes work correctly in the simulator. Use the dev server with hot-reload to iterate quickly without restarting Isaac Sim:

   ```bash
   # Start Isaac Sim with the MCP extension enabled
   ./scripts/run_isaac_sim.sh

   # In a separate terminal, start the dev MCP server (watches for file changes)
   ./scripts/dev_mcp_server.sh
   ```

   The dev server automatically hot-reloads extension handlers when files in `isaac.sim.mcp_extension/` change on disk, so you don't need to restart Isaac Sim between code changes.

6. **Push your branch** and open a Pull Request against `main`.

7. Fill in the PR template with a clear description of your changes.

### PR Guidelines

- Keep PRs focused on a single change.
- Include relevant tests for new features or bug fixes.
- **Manually test your changes in a running Isaac Sim instance.** Specify which Isaac Sim version(s) you tested against in the PR.
- Update documentation if your change affects user-facing behavior.
- Link any related issues in the PR description.

## Project Structure

```
IsaacSim-MCP/
├── ARCHITECTURE.md          # Runtime chain and layer ownership
├── isaac_mcp/               # Python MCP server and source tool registry
├── isaac.sim.mcp_extension/ # Isaac Sim runtime extension, handlers, adapters
├── .agents/                 # Project skill and routed 1.x-6.x references
├── docs/
│   ├── getting-started/     # Install and first connection
│   ├── concepts/            # Shared protocol and lifecycle models
│   ├── reference/           # Current API and capability contracts
│   ├── development/         # Test and release procedures
│   └── research/            # Dated tasks and evidence snapshots
├── scripts/                 # Launchers, generators, and guarded verifiers
└── tests/                   # Offline, contract, launcher, and opt-in live tests
```

## Adding a New Tool

For [progressive discovery](docs/reference/PROGRESSIVE_DISCLOSURE.md), assign each canonical tool to exactly one group in `isaac_mcp/disclosure/catalog.py`. Review read-only exceptions explicitly. Define applicable selectors in `schemas.py` and check cross-field constraints in `plan.py`. Test the selected schema, stale arguments and failure paths. Keep the previous alias mapping in `tool_profiles.py` consistent with the [migration table](docs/reference/TOOL_PROFILES.md).

Regenerate the fixed and progressive inventories with `python scripts/generate_tool_inventory.py` and `python scripts/generate_disclosure_inventory.py`. Run both with `--check` and follow the [read-only MCP test](docs/development/LIVE_TEST_HARNESS.md).

If you're adding a new MCP tool:

1. Create or update the appropriate file in `isaac_mcp/tools/`.
2. Follow the existing tool patterns for consistency.
3. Add tests for your new tool.
4. Run `scripts/generate_tool_inventory.py` and commit the generated reference.
5. Verify the tool works in a guarded scratch Stage when the change affects live behavior.
6. Update the relevant contract and migration documentation. Do not hand-maintain a tool count in README or package metadata.

## License

By contributing, you agree that your contributions will be licensed under the [MIT License](LICENSE).

## Questions?

If you have questions about contributing, feel free to open a [Discussion](https://github.com/Tim0320/isaacsim-mcp-server/discussions) or an issue.

Thank you for helping improve Isaac Sim MCP Server!
