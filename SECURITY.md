# Security Policy

## Dynamic tool discovery

`progressive` keeps selection and plan state per MCP session. Treat every published tool as potentially reachable by an authorized client, even if it is absent from the initial list. Enforce access rules on each actual call. Review the exact action, target and arguments before approving a change. Keep script execution restricted. Never put credentials in a plan, trace or diagnostic report. See the [call contract](docs/reference/CALL_CONTRACT.md).

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 0.5.x   | :white_check_mark: |
| < 0.5   | :x:                |

## Reporting a Vulnerability

We take the security of Isaac Sim MCP Server seriously. If you believe you have found a security vulnerability, please report it to us as described below.

**Please do not report security vulnerabilities through public GitHub issues.**

Instead, please use [GitHub's private vulnerability reporting](https://github.com/Tim0320/isaacsim-mcp-server/security/advisories/new) to submit your report.

### What to Include

Please include the following information in your report:

- Type of issue (e.g., buffer overflow, command injection, etc.)
- Full paths of source file(s) related to the issue
- The location of the affected source code (tag/branch/commit or direct URL)
- Any special configuration required to reproduce the issue
- Step-by-step instructions to reproduce the issue
- Proof-of-concept or exploit code (if possible)
- Impact of the issue, including how an attacker might exploit it

### Response Timeline

- **Acknowledgment**: We will acknowledge receipt of your vulnerability report within **48 hours**.
- **Initial Assessment**: We will provide an initial assessment of the report within **1 week**.
- **Resolution**: We aim to resolve confirmed vulnerabilities within **30 days** of the initial report.

### Disclosure Policy

- We follow a coordinated disclosure process.
- We will work with you to understand and resolve the issue before any public disclosure.
- We will credit reporters who follow responsible disclosure practices (unless you prefer to remain anonymous).

## Security Best Practices for Users

When using Isaac Sim MCP Server:

1. **Keep your installation up to date** with the latest version.
2. **Do not expose** the MCP server to untrusted networks without proper authentication.
3. **Review tool calls** before executing them, especially when using with AI assistants.
4. **Use virtual environments** to isolate the server dependencies.

Thank you for helping keep Isaac Sim MCP Server and its users safe!
