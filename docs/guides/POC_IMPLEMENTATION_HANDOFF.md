# Sandbox Console POC implementation handoff

This file can be read offline. It describes the implementation at baseline `ae5ae92` and gives paths relative to the source root. Use an organization-approved channel to transfer the guide and, separately, an approved source snapshot at that revision. The guide explains how to rebuild the POC. A runnable replica also needs the actual source, dependencies, and approved images. No GitHub access is needed to read this file.

## Architecture

```text
Mac browser -> loopback console API + terminal relay -> Lima Linux VM
                                                        |
                                              managed worker (SQLite)
                                               /        |          \
                                       gVisor agent  TLS gateway   resident reconciler
                                          |              |              |
                                     owner workspace  approved HTTPS   cleanup and history
                                     files and chats  destinations
```

- **Host and VM.** The browser talks to the Python console on Mac loopback. Fixed worker operations and the terminal relay cross into a rootful Docker environment in the Lima Linux VM. The trusted worker controls Docker and is part of the administrative boundary.
- **Runtime.** Docker starts the managed agent under `runsc-stable-20261109`. gVisor handles agent system calls inside the Linux VM. The session also uses UID/GID 10001, a read-only root, dropped capabilities, no new privileges, and limits of 1 CPU, 1 GiB and 128 processes.
- **Network.** The agent joins an internal network. Its session gateway connects that network to an external path and applies HTTPS hostname policy. The agent receives the public trust certificate. The gateway keeps its CA private key in temporary storage. The original CONNECT-only experiment and its hostname gap are historical evidence. The managed worker uses `tls_gateway.py` and an explicit HTTPS Codex provider.
- **Session and terminal.** Create reserves a session in private SQLite under a worker lock, prepares storage, starts and checks the gateway and agent, then publishes login-ready. The console issues a one-use browser ticket and opens the selected fixed terminal action. Sign-in is private. Stop or expiry removes the session resources. Default limits are five active sessions and one hour per new session. The resident reconciler polls every 30 seconds while the VM is available.
- **Storage.** The same owner gets the same workspace on replacement. Saved Codex files and indices under `/workspace/.sandbox-console/chats` back the CLI's chat storage. Authentication and session MCP configuration live in temporary storage. The quota backend uses guest XFS project quotas for enrolled owners, including the migrated pilot's 5 GiB limit.
- **MCP and visibility.** The worker binds active owner grants during creation. Filesystem can read the packaged handbook through a fixed read-only tool. GitHub Issues read uses a fixed endpoint and a separately scoped token. The console samples policy and usage, and the resident service maintains selected event and alert history.

### Diagram locations

| Path | What it shows |
|---|---|
| `docs/diagrams/architecture.svg` | Original Mac/Lima, Docker runtime comparison and experiment data flow. |
| `docs/diagrams/network-architecture.svg` | Original CONNECT proxy and observed hostname validation gap. |
| `docs/diagrams/file-flow.svg` | Experiment runners, shared modules, profiles and evidence flow. |
| `docs/diagrams/poc-metrics.svg` | Selected original measurements and safety check outcomes. |
| `docs/guides/SANDBOX_FEATURE_GUIDE.md`, Implementation map | Current managed console, worker, gVisor, gateway, workspace and journal. Also contains the demo and screenshot links. |

## Rebuild order

1. **Prepare the target.** The reference setup used Apple Silicon macOS and an ARM64 Lima Ubuntu VM with rootful Docker. Check whether the target permits virtualization, dependency and image downloads, Codex sign-in, and any required systemd or XFS setup. A different OS or processor needs a verified host adapter and compatible images and runtime. Keep the approved environment local during acceptance.
2. **Stage source.** Extract the same reviewed revision to the Mac checkout and into a guest checkout while preserving the tree, including `tls_gateway.py`, `scripts/`, `deploy/`, Dockerfiles and profiles. Use the VM creation recipe in the root README's **Prepare the local VM** section. Its original benchmark copy command uses a smaller source set. The managed installers need the full relevant source tree. The reference VM name is `gvisor-poc`.
3. **Prepare runtime and images in the guest.** Register the verified stable gVisor build under the exact name in `RUNTIME` in `scripts/manage_codex_session.py`. The generic `install_gvisor.sh` installs the repository's available `runsc` package and uses its default registration, so it does not reproduce the managed pin by itself. Confirm the name using `docker info`. The worker selects an exact local `AGENT` image ID and a digest-pinned `GATEWAY` image. Use the reviewed pinned artifacts where available. If rebuilding the agent from `Dockerfile.agent`, verify the rebuilt image and update the worker pin in the target source if its ID differs. Build inputs and archived timings do not establish identical output. Keep the worker and MCP installer aligned with the same approved base image.
4. **Install the worker from the guest checkout.** With user lingering configured for the trusted guest user, run `bash scripts/install_worker_reconciler.sh`. This installs sources under `~/gvisor-managed-pilot` and starts the user reconciler. From the Mac, confirm worker and reconciler health with the commands below. Start with a fresh state and workspace.
5. **Enable optional storage and connectors.** Follow `docs/platform/WORKSPACE_QUOTAS.md` for quota installation and new-owner enrollment before the first workspace is created. If a target owner already has a volume, follow `docs/runbooks/WORKSPACE_MIGRATION.md` for prepare, verification and cutover. Install the Filesystem MCP image with `scripts/install_managed_mcp.sh` inside the guest and issue the Filesystem grant before creating the session. Use fresh local credentials for optional integrations. GitHub standard authenticated acceptance, real organization OIDC, remote HTTPS, real email delivery and operational backup rollout remain separate gates.
6. **Start and verify.** Run the console from the Mac checkout. Use the live console to create a session, verify the nine selected policy checks, complete private login and run the synthetic expense demo. Check the approved handbook read and the denied synthetic workspace note read with the Filesystem connector. Stop the original disposable session, create another as the same owner, sign in privately again and verify the original chat and retained app files. Stop test sessions and revoke any demo grant. See the guide's Five-minute demonstration and acceptance plan for expected results.

```bash
# Mac, from the source checkout
limactl shell gvisor-poc -- systemctl --user status gvisor-poc-reconciler.service
limactl shell gvisor-poc -- bash -lc 'python3 "$HOME/gvisor-managed-pilot/scripts/manage_codex_session.py" health'
python3 scripts/serve_session_console.py --port 4180
```

Open `http://127.0.0.1:4180/`. In a separate shell, `python3 -B -m unittest discover -s tests` runs the repository suite. Record skips and run live acceptance separately in a disposable environment. This handoff was checked against source and tracked paths. A clean installation on an office laptop has not been exercised. Use a fresh guest state and transfer only reviewed material. Session homes, tokens, device codes, CA private keys, worker databases, workspaces and saved chats are local runtime data.

## File responsibilities

Each baseline source, test, configuration, document and asset is listed below. The evidence appendix indexes generated results individually by run and file. Read the worker, console server and gateway entries first when tracing runtime behavior.

### Contributor skills

| Path | Responsibility |
|---|---|
| `.agents/skills/api-contract-design/SKILL.md` | Contributor workflow for api contract design. |
| `.agents/skills/behavior-preserving-refactoring/SKILL.md` | Contributor workflow for behavior preserving refactoring. |
| `.agents/skills/ci-verification/SKILL.md` | Contributor workflow for ci verification. |
| `.agents/skills/code-review/SKILL.md` | Contributor workflow for code review. |
| `.agents/skills/coding-standards/SKILL.md` | Contributor workflow for coding standards. |
| `.agents/skills/concurrency-reliability/SKILL.md` | Contributor workflow for concurrency reliability. |
| `.agents/skills/database-change-safety/SKILL.md` | Contributor workflow for database change safety. |
| `.agents/skills/git-change-hygiene/SKILL.md` | Contributor workflow for git change hygiene. |
| `.agents/skills/implementation-planning/SKILL.md` | Contributor workflow for implementation planning. |
| `.agents/skills/observability/SKILL.md` | Contributor workflow for observability. |
| `.agents/skills/performance-profiling/SKILL.md` | Contributor workflow for performance profiling. |
| `.agents/skills/secure-coding/SKILL.md` | Contributor workflow for secure coding. |
| `.agents/skills/systematic-debugging/SKILL.md` | Contributor workflow for systematic debugging. |
| `.agents/skills/test-driven-development/SKILL.md` | Contributor workflow for test driven development. |
| `.agents/skills/unit-integration-testing/SKILL.md` | Contributor workflow for unit integration testing. |

### Root and configuration

| Path | Responsibility |
|---|---|
| `.dockerignore` | Excludes material from Docker build context. |
| `.gitignore` | Excludes local outputs and state from version control. |
| `AGENTS.md` | Repository conventions for changes, checks and development logging. |
| `DEVLOG.md` | Dated implementation history, evidence and open gates. |
| `Dockerfile` | Image for the synthetic benchmark and safety workloads. |
| `Dockerfile.agent` | Pinned Node based agent image with Codex, Claude Code and bubblewrap. |
| `README.md` | Project index, setup steps, feature guide and original experiment commands. |
| `allowlist_proxy.py` | Original CONNECT-only allowlist experiment proxy. |
| `config/okta.example.json` | Example settings for optional Okta OIDC mode. |
| `dns_rebind_server.py` | Controlled DNS responder for historical network validation. |
| `requirements-console-oidc.txt` | Python dependencies for optional OIDC mode. |
| `safety_validation.py` | Synthetic workload-side safety checks. |
| `tls_gateway.py` | Managed mitmproxy addon that enforces destination policy and records selected decisions. |
| `workload.py` | Dependency-free synthetic workloads for the runtime comparison. |

### Deployment definitions

| Path | Responsibility |
|---|---|
| `deploy/mcp/Dockerfile` | Builds the agent variant with the approved Filesystem server and document root. |
| `deploy/mcp/handbook.md` | Synthetic document and expected marker for the approved read. |
| `deploy/mcp/package-lock.json` | Locks MCP dependency resolution and package integrity. |
| `deploy/mcp/package.json` | Declares the pinned Filesystem MCP dependency. |
| `deploy/systemd/gvisor-poc-alert-email.timer` | Schedules email delivery checks when configured. |
| `deploy/systemd/gvisor-poc-alert-email@.service` | Runs the email sender with its configured instance. |
| `deploy/systemd/gvisor-poc-reconciler.service` | Keeps the worker cleanup and collection loop running. |
| `deploy/systemd/gvisor-workspace-backup@.service` | Runs the configured backup instance. |
| `deploy/systemd/gvisor-workspace-backup@.timer` | Schedules that backup instance. |
| `deploy/systemd/gvisor-workspace-quota.service` | Restores registered workspace mounts at boot. |

### Documentation and visual assets

| Path | Responsibility |
|---|---|
| `docs/README.md` | Documentation index and reading order. |
| `docs/REQUIREMENTS_STATUS.md` | Scope, evidence and remaining acceptance gates. |
| `docs/diagrams/architecture.svg` | Original host, guest and runtime experiment diagram. |
| `docs/diagrams/file-flow.svg` | Original runner, source and result relationships. |
| `docs/diagrams/network-architecture.svg` | Historical CONNECT proxy path and hostname policy gap. |
| `docs/diagrams/poc-metrics.svg` | Original benchmark and safety result charts. |
| `docs/guides/SANDBOX_FEATURE_GUIDE.md` | Managed feature tour, measurements and illustrated sales demo. |
| `docs/images/feature-guide/README.md` | Provenance, capture dates and limitations for screenshots. |
| `docs/images/feature-guide/alerts.jpg` | Live screenshot showing local operational alerts. |
| `docs/images/feature-guide/demo-app.jpg` | Live screenshot showing generated expense app output. |
| `docs/images/feature-guide/demo-lifecycle.jpg` | Live screenshot showing demo session creation/readiness events. |
| `docs/images/feature-guide/demo-mcp-allowed.jpg` | Live screenshot showing approved handbook tool call. |
| `docs/images/feature-guide/demo-mcp-denied.jpg` | Live screenshot showing actual out-of-root tool error. |
| `docs/images/feature-guide/demo-policy-checks.jpg` | Live screenshot showing nine demo policy checks. |
| `docs/images/feature-guide/demo-replacement.jpg` | Live screenshot showing replacement session row. |
| `docs/images/feature-guide/demo-session.jpg` | Live screenshot showing original demo session row. |
| `docs/images/feature-guide/demo-stop-retain.jpg` | Live screenshot showing stop confirmation about retained workspace and chats. |
| `docs/images/feature-guide/detection-rules.jpg` | Live screenshot showing review rule definitions. |
| `docs/images/feature-guide/hostname-policy.jpg` | Live screenshot showing local hostname policy lookup. |
| `docs/images/feature-guide/policy-checks.jpg` | Live screenshot showing selected policy checks. |
| `docs/images/feature-guide/sessions.jpg` | Live screenshot showing session list and action controls. |
| `docs/images/feature-guide/telemetry.jpg` | Live screenshot showing live telemetry and recorded timings. |
| `docs/images/feature-guide/terminal.jpg` | Live screenshot showing pre-login terminal and enlargement controls. |
| `docs/images/feature-guide/workspace.jpg` | Live screenshot showing workspace storage and quota. |
| `docs/overview/EXECUTIVE_SUMMARY.md` | Summary for stakeholders deciding how to use the POC. |
| `docs/overview/POC_SUMMARY.md` | Summary of the original runtime comparison and findings. |
| `docs/platform/PLATFORM_ROADMAP.md` | Proposed rollout milestones and future platform work. |
| `docs/platform/SESSION_CONTROL_PLANE_SPEC.md` | Requirements and proposed architecture for session control. |
| `docs/platform/UI_PROTOTYPE.md` | Explains the historical static prototype. |
| `docs/platform/WARDYN_FIT_ASSESSMENT.md` | Assesses possible Wardyn integration and open checks. |
| `docs/platform/WORKSPACE_QUOTAS.md` | Explains XFS backend installation, enrollment and evidence. |
| `docs/reports/AUTHENTICATED_WORKLOAD_RESULTS.md` | Records authenticated coding, health and reconnect observations. |
| `docs/reports/BROWSER_READINESS_RESULTS.md` | Records browser startup and relay measurements. |
| `docs/reports/MANAGED_READINESS_RESULTS.md` | Records cached managed worker readiness measurements. |
| `docs/reports/REPORT.md` | Reports the original comparison methods, measurements and limitations. |
| `docs/reports/SESSION_READINESS_RESULTS.md` | Reports early agent CLI and terminal readiness observations. |
| `docs/reports/STREAM_FAILURE_RESULTS.md` | Reports synthetic transport failure results and recovery behavior. |
| `docs/runbooks/CODEX_TLS.md` | Explains the standalone TLS gateway and Codex validation procedure. |
| `docs/runbooks/LOCAL_CONSOLE.md` | Operator instructions and changes for the live browser console. |
| `docs/runbooks/MANAGED_WORKER.md` | Worker CLI, lifecycle commands and resident service installation. |
| `docs/runbooks/PILOT_OPERATIONS.md` | Operational drills, alert handling, backup and recovery procedures. |
| `docs/runbooks/WORKSPACE_MIGRATION.md` | Staged legacy storage migration, rollback and validation. |
| `docs/security/ALERT_REVIEW_RULES.md` | Documents triggers, priorities and operator review guidance. |
| `docs/security/AUTHENTICATION.md` | Documents local identity and optional OIDC boundaries. |
| `docs/security/TLS_GATEWAY.md` | Documents the gateway design and recorded validation scope. |
| `docs/security/USER_ISOLATION.md` | Documents owner isolation and authorization evidence. |
| `docs/validation/AGENT_SESSION_VALIDATION_PLAN.md` | Agent runtime, managed workspace, connector and persistence checks. |
| `docs/validation/SECURITY_VALIDATION_PLAN.md` | Threat model, selected tests and evidence criteria. |

### Experiment profiles

| Path | Responsibility |
|---|---|
| `profiles/README.md` | Explains profile sources, derivation and constraints. |
| `profiles/bwrap-seccomp-v29.9.3.json` | Derived test seccomp rules for bubblewrap. |
| `profiles/bwrap-seccomp-v29.9.3.metadata.json` | Records the source and derivation of the bubblewrap profile. |
| `profiles/docker-seccomp-default-v29.9.3.json` | Pinned upstream Docker seccomp profile used as a derivation base. |
| `profiles/syscall-probe-v29.9.3.json` | Derived seccomp rules for syscall compatibility tests. |
| `profiles/syscall-probe-v29.9.3.metadata.json` | Records the source and derivation of the syscall probe profile. |

### Runtime and operator scripts

| Path | Responsibility |
|---|---|
| `scripts/alert_rules.py` | Defines versioned review rules and their guidance. |
| `scripts/chat_history.py` | Prepares and migrates saved Codex records into the owner workspace. |
| `scripts/check_five_session_pilot.py` | Exercises a five-session batch, private login and fixed probes. |
| `scripts/check_pilot_reliability.py` | Measures the short lifecycle and reliability drill. |
| `scripts/console_auth.py` | Implements console identity and local request authentication helpers. |
| `scripts/console_observability.py` | Samples runtime policy, resource usage and selected gateway decisions. |
| `scripts/console_oidc.py` | Implements optional OIDC login and token handling. |
| `scripts/generate_bwrap_seccomp_profile.py` | Derives the test profile used for nested bubblewrap compatibility. |
| `scripts/generate_syscall_probe_profile.py` | Derives the test profile used by the syscall matrix. |
| `scripts/install_gvisor.sh` | Installs and registers generic runsc in the Linux guest. |
| `scripts/install_managed_mcp.sh` | Builds and records the approved Filesystem MCP agent image. |
| `scripts/install_worker_reconciler.sh` | Stages managed worker modules and installs its systemd user unit. |
| `scripts/install_workspace_quota.sh` | Installs the root quota helper and registers the worker. |
| `scripts/manage_codex_session.py` | Owns session state, Docker provisioning, authorization, terminal launch and cleanup. |
| `scripts/managed_mcp.py` | Stores and binds timed grants, builds tool configuration and enforces revocation. |
| `scripts/measure_agent_startup.py` | Times cached agent CLI startup across runtime choices. |
| `scripts/measure_managed_pilot.py` | Measures managed worker provisioning and queue time. |
| `scripts/measure_pilot_health.py` | Samples health under a managed session workload. |
| `scripts/measure_session_readiness.py` | Measures CLI and interactive readiness milestones. |
| `scripts/probe_tls_gateway.py` | Runs the TLS gateway validation client. |
| `scripts/run_agent_boundary_smoke.sh` | Runs selected process and filesystem boundary checks. |
| `scripts/run_agent_isolation_smoke.sh` | Checks isolation between disposable agent sessions. |
| `scripts/run_agent_model_smoke.sh` | Prepares a temporary session for private authenticated model checks. |
| `scripts/run_agent_provider_proxy_probe.sh` | Checks provider CONNECT routing through the original proxy. |
| `scripts/run_codex_tls_session.sh` | Starts the standalone Codex TLS gateway experiment. |
| `scripts/run_dns_rebinding_smoke.sh` | Runs the controlled DNS change validation. |
| `scripts/run_experiments.sh` | Builds and runs alternating Docker runtime benchmarks. |
| `scripts/run_launch_policy_negative_controls.sh` | Checks detection of intentionally weakened launch configurations. |
| `scripts/run_negative_controls.sh` | Checks that selected safety tests detect deliberately weakened controls. |
| `scripts/run_network_allowlist.sh` | Runs the original CONNECT allowlist validation. |
| `scripts/run_safety_checks.sh` | Runs workload security configuration and behavior checks. |
| `scripts/run_stream_failure_smoke.py` | Orchestrates local stream and transport failure fixtures. |
| `scripts/run_syscall_compatibility_smoke.sh` | Exercises selected syscall compatibility checks. |
| `scripts/run_syscall_matrix.sh` | Collects results from the syscall compatibility matrix. |
| `scripts/run_tls_gateway_smoke.sh` | Orchestrates the standalone TLS gateway validation. |
| `scripts/run_worker_reconciler.py` | Runs periodic cleanup, observation collection and health reporting. |
| `scripts/security_history.py` | Stores selected security events, review signals and alert state. |
| `scripts/send_alert_email.py` | Processes the configured SMTP alert outbox when enabled. |
| `scripts/serve_session_console.py` | Serves loopback UI and API, validates requests and dispatches fixed worker operations. |
| `scripts/terminal_exec.py` | Launches the local terminal handoff for a fixed managed action. |
| `scripts/terminal_programs.py` | Defines fixed Codex terminal modes and in-container process cleanup. |
| `scripts/terminal_relay.py` | Issues browser-bound tickets, manages PTYs and bounds terminal input/output. |
| `scripts/terminal_ssh.sh` | Bridges the Mac terminal handoff to the guest command. |
| `scripts/test_alert_rules_live.py` | Exercises review rules against live pilot observations. |
| `scripts/test_managed_coding_task.py` | Exercises an authenticated managed coding task and verifies the result. |
| `scripts/test_managed_quota_live.py` | Exercises quota enforcement through the managed worker. |
| `scripts/test_managed_worker.py` | Checks worker lifecycle and provisioning against disposable Docker resources. |
| `scripts/test_security_alerts_live.py` | Exercises event and alert recording in the live pilot. |
| `scripts/test_worker_reconciler.py` | Checks resident cleanup and service recovery. |
| `scripts/test_worker_vm_recovery.py` | Stages and verifies a disposable VM restart drill. |
| `scripts/test_workspace_migration_live.py` | Checks workspace migration and retention with real guest storage. |
| `scripts/test_workspace_quota_live.py` | Checks guest XFS quota behavior. |
| `scripts/workspace_backup.py` | Creates and verifies workspace backup and restore artifacts. |
| `scripts/workspace_copy.py` | Copies and verifies workspace data under bounded copy rules. |
| `scripts/workspace_export.py` | Produces bounded, owner-scoped workspace archives. |
| `scripts/workspace_export_approval.py` | Stores and consumes separate reviewer decisions for member exports. |
| `scripts/workspace_lifecycle.py` | Handles workspace deletion consent and lifecycle bookkeeping. |
| `scripts/workspace_migration.py` | Orchestrates legacy workspace staging, cutover and rollback. |
| `scripts/workspace_quota.py` | Binds worker quota operations to verified owner storage. |
| `scripts/workspace_quota_service.py` | Privileged guest helper for XFS allocation, verification, recovery and deletion. |
| `scripts/workspace_storage.py` | Reports workspace usage and validates backing volume identity. |

### Tests and fixtures

| Path | Responsibility |
|---|---|
| `tests/fixtures/stream_gateway/client.py` | Local transport test client. |
| `tests/fixtures/stream_gateway/mcp_fixture.py` | Synthetic MCP endpoint for transport fixtures. |
| `tests/fixtures/stream_gateway/route.py` | Test routing for local upstream fixtures. |
| `tests/fixtures/stream_gateway/server.py` | Synthetic upstream stream response server. |
| `tests/test_alert_email.py` | Regression coverage for alert email. |
| `tests/test_alert_rules.py` | Regression coverage for alert rules. |
| `tests/test_browser_terminal_live.py` | Regression coverage for browser terminal attachment against a live worker. |
| `tests/test_chat_history.py` | Regression coverage for saved chat setup and retention. |
| `tests/test_console_auth.py` | Regression coverage for console identity and request authentication. |
| `tests/test_console_observability.py` | Regression coverage for policy sampling and sanitization. |
| `tests/test_console_oidc.py` | Regression coverage for simulated provider login and token validation. |
| `tests/test_managed_mcp.py` | Regression coverage for connector grant scope, lifecycle and cleanup. |
| `tests/test_security_history.py` | Regression coverage for security history. |
| `tests/test_session_console.py` | Regression coverage for console API and request boundaries. |
| `tests/test_session_ownership.py` | Regression coverage for worker operation authorization by owner. |
| `tests/test_terminal_relay.py` | Regression coverage for terminal relay. |
| `tests/test_tls_gateway_dns.py` | Regression coverage for gateway DNS decisions. |
| `tests/test_user_isolation_live.py` | Regression coverage for live owner isolation. |
| `tests/test_workspace_backup.py` | Regression coverage for workspace backup. |
| `tests/test_workspace_copy.py` | Regression coverage for workspace copy. |
| `tests/test_workspace_export.py` | Regression coverage for workspace export. |
| `tests/test_workspace_export_approval.py` | Regression coverage for workspace export approval. |
| `tests/test_workspace_lifecycle.py` | Regression coverage for workspace lifecycle. |
| `tests/test_workspace_migration.py` | Regression coverage for workspace migration. |
| `tests/test_workspace_migration_service.py` | Regression coverage for quota-backed migration service. |
| `tests/test_workspace_quota.py` | Regression coverage for workspace quota. |
| `tests/test_workspace_quota_probe.py` | Regression coverage for quota filesystem inspection. |
| `tests/test_workspace_quota_service.py` | Regression coverage for workspace quota service. |
| `tests/test_workspace_storage.py` | Regression coverage for workspace storage. |

### Browser assets

| Path | Responsibility |
|---|---|
| `ui/console/app.js` | Live console navigation, data refresh, actions and terminal dialog. |
| `ui/console/console.css` | Live console styles and responsive layouts. |
| `ui/console/index.html` | Live console page and view/dialog markup. |
| `ui/console/login.html` | Optional OIDC sign-in page. |
| `ui/console/terminal.html` | Embedded terminal markup and xterm asset loading. |
| `ui/console/terminal.js` | Terminal connection, input, output polling and resize client. |
| `ui/console/vendor/addon-fit.LICENSE` | License for vendored fit addon. |
| `ui/console/vendor/addon-fit.js` | Vendored addon for sizing the terminal. |
| `ui/console/vendor/manifest.json` | Versions and provenance for vendored terminal assets. |
| `ui/console/vendor/xterm.LICENSE` | License for vendored xterm. |
| `ui/console/vendor/xterm.css` | Vendored terminal styling. |
| `ui/console/vendor/xterm.js` | Vendored terminal emulator. |
| `ui/prototype/app.js` | Static prototype interactions and sample data. |
| `ui/prototype/index.html` | Static prototype markup. |
| `ui/prototype/styles.css` | Static prototype styling. |

## Evidence appendix

These files record prior runs. Use the reports and validation plans to interpret them. Summaries report outcomes, raw JSON/JSONL contains observations, environment records describe the run conditions, and fixture logs capture selected component behavior. Preserve the run directory when locating a file with a repeated name.

### `results/20261110T151337Z/`

- `medians.json`
- `raw.jsonl`
- `runsc-smoke.json`
- `runtimes.json`

### `results/20261110T152643Z/`

- `environment.json`
- `raw.jsonl`
- `runtimes.json`
- `summary.json`
- `warmup.jsonl`

### `results/20261111T094933Z/`

- `environment.json`
- `raw.jsonl`
- `runtimes.json`
- `summary.json`
- `warmup.jsonl`

### `results/20261111T111816Z/`

- `environment.json`
- `raw.jsonl`
- `runtimes.json`
- `summary.json`
- `warmup.jsonl`

### `results/20261111T112440Z/`

- `environment.json`
- `raw.jsonl`
- `runtimes.json`
- `summary.json`
- `warmup.jsonl`

### `results/agent-proxy-20261111/`

- `agent-proxy-20261111T133313Z-121194/checks.txt`
- `agent-proxy-20261111T133313Z-121194/policy.json`
- `agent-proxy-20261111T133313Z-121194/proxy-decisions.jsonl`
- `agent-proxy-20261111T133645Z-123825/checks.txt`
- `agent-proxy-20261111T133645Z-123825/policy.json`
- `agent-proxy-20261111T133645Z-123825/proxy-decisions.jsonl`

### `results/agent-session-20261111/`

- `authenticated-smokes.json`
- `proxy-authenticated-pair.jsonl`
- `smoke-results.json`
- `startup.json`
- `workspace-tool-pair.json`

### `results/agent-session-20261112/`

- `boundary-isolation-smokes.json`
- `dns-rebind-controlled-p1-20261112/check-runc.json`
- `dns-rebind-controlled-p1-20261112/check-runsc.json`
- `dns-rebind-controlled-p1-20261112/dns-answers.jsonl`
- `dns-rebind-controlled-p1-20261112/proxy-decisions.jsonl`
- `dns-rebind-controlled-p1-20261112/topology.json`
- `launch-negative-cleanup-20261112/launch-negative-controls.jsonl`
- `launch-negative-cleanup-20261112/runc-device-access/inspect.json`
- `launch-negative-cleanup-20261112/runc-host-network/inspect.json`
- `launch-negative-cleanup-20261112/runc-host-pid/inspect.json`
- `launch-negative-cleanup-20261112/runc-privileged/inspect.json`
- `launch-negative-cleanup-20261112/runc-writable-bind/inspect.json`
- `launch-negative-cleanup-20261112/runsc-device-access/inspect.json`
- `launch-negative-cleanup-20261112/runsc-host-network/inspect.json`
- `launch-negative-cleanup-20261112/runsc-host-pid/inspect.json`
- `launch-negative-cleanup-20261112/runsc-privileged/inspect.json`
- `launch-negative-cleanup-20261112/runsc-writable-bind/inspect.json`
- `negative-20261111T193320Z-142269/negative-controls.jsonl`
- `negative-20261111T193320Z-142269/proxy-decisions.jsonl`
- `negative-20261111T193320Z-142269/runc-added-capability/container-stderr.txt`
- `negative-20261111T193320Z-142269/runc-added-capability/inspect.json`
- `negative-20261111T193320Z-142269/runc-added-capability/probe.json`
- `negative-20261111T193320Z-142269/runc-dual-homed/container-stderr.txt`
- `negative-20261111T193320Z-142269/runc-dual-homed/inspect.json`
- `negative-20261111T193320Z-142269/runc-dual-homed/probe.json`
- `negative-20261111T193320Z-142269/runc-root-user/container-stderr.txt`
- `negative-20261111T193320Z-142269/runc-root-user/inspect.json`
- `negative-20261111T193320Z-142269/runc-root-user/probe.json`
- `negative-20261111T193320Z-142269/runc-synthetic-bind/container-stderr.txt`
- `negative-20261111T193320Z-142269/runc-synthetic-bind/inspect.json`
- `negative-20261111T193320Z-142269/runc-synthetic-bind/probe.json`
- `negative-20261111T193320Z-142269/runc-writable-rootfs/container-stderr.txt`
- `negative-20261111T193320Z-142269/runc-writable-rootfs/inspect.json`
- `negative-20261111T193320Z-142269/runc-writable-rootfs/probe.json`
- `negative-20261111T193320Z-142269/runsc-added-capability/container-stderr.txt`
- `negative-20261111T193320Z-142269/runsc-added-capability/inspect.json`
- `negative-20261111T193320Z-142269/runsc-added-capability/probe.json`
- `negative-20261111T193320Z-142269/runsc-dual-homed/container-stderr.txt`
- `negative-20261111T193320Z-142269/runsc-dual-homed/inspect.json`
- `negative-20261111T193320Z-142269/runsc-dual-homed/probe.json`
- `negative-20261111T193320Z-142269/runsc-root-user/container-stderr.txt`
- `negative-20261111T193320Z-142269/runsc-root-user/inspect.json`
- `negative-20261111T193320Z-142269/runsc-root-user/probe.json`
- `negative-20261111T193320Z-142269/runsc-synthetic-bind/container-stderr.txt`
- `negative-20261111T193320Z-142269/runsc-synthetic-bind/inspect.json`
- `negative-20261111T193320Z-142269/runsc-synthetic-bind/probe.json`
- `negative-20261111T193320Z-142269/runsc-writable-rootfs/container-stderr.txt`
- `negative-20261111T193320Z-142269/runsc-writable-rootfs/inspect.json`
- `negative-20261111T193320Z-142269/runsc-writable-rootfs/probe.json`
- `network-20261111T192638Z-140900/check-runc.json`
- `network-20261111T192638Z-140900/check-runsc.json`
- `network-20261111T192638Z-140900/proxy-decisions.jsonl`
- `network-20261111T192638Z-140900/topology.json`
- `network-final-20261112/check-runc.json`
- `network-final-20261112/check-runsc.json`
- `network-final-20261112/proxy-decisions.jsonl`
- `network-final-20261112/topology.json`
- `outer-container-only-runc.json`
- `outer-container-only-runsc.json`
- `runsc-next-allowlist/check-runsc-next.json`
- `runsc-next-allowlist/proxy-decisions.jsonl`
- `runsc-next-allowlist/topology.json`
- `runsc-next-boundary-isolation-recheck.json`
- `runsc-next-codex-approval-boundary.json`
- `runsc-next-codex-interactive-approval.json`
- `runsc-next-codex-workspace-smoke.json`
- `runsc-next-dns-rebind/check-runsc-next.json`
- `runsc-next-dns-rebind/dns-answers.jsonl`
- `runsc-next-dns-rebind/proxy-decisions.jsonl`
- `runsc-next-dns-rebind/topology.json`
- `runsc-next-provider-proxy/checks.txt`
- `runsc-next-provider-proxy/policy.json`
- `runsc-next-provider-proxy/proxy-decisions.jsonl`
- `runsc-next-regression-summary.json`
- `runsc-next-safety/checks.jsonl`
- `runsc-next-syscall-compat/checks.jsonl`
- `runsc-next-syscall-compat/docker-engine-version.txt`
- `runsc-next-syscall-compat/probe-runsc-next.json`
- `runsc-next-syscall-compat/runsc-version.txt`
- `runsc-next-syscall-compat/validation-runsc-next.json`
- `runsc-next-syscall-matrix/engine.json`
- `runsc-next-syscall-matrix/host-state.jsonl`
- `runsc-next-syscall-matrix/matrix.jsonl`
- `safety-20261111T192635Z/checks.jsonl`
- `safety-p0-20261112/checks.jsonl`
- `stable-20261109/20261112-stable-20261109-dns-rebind/check-runc.json`
- `stable-20261109/20261112-stable-20261109-dns-rebind/check-runsc-stable-20261109.json`
- `stable-20261109/20261112-stable-20261109-dns-rebind/dns-answers.jsonl`
- `stable-20261109/20261112-stable-20261109-dns-rebind/proxy-decisions.jsonl`
- `stable-20261109/20261112-stable-20261109-dns-rebind/topology.json`
- `stable-20261109/20261112-stable-20261109-network-expanded/check-runc.json`
- `stable-20261109/20261112-stable-20261109-network-expanded/check-runsc-stable-20261109.json`
- `stable-20261109/20261112-stable-20261109-network-expanded/proxy-decisions.jsonl`
- `stable-20261109/20261112-stable-20261109-network-expanded/topology.json`
- `stable-20261109/20261112-stable-20261109-network/check-runc.json`
- `stable-20261109/20261112-stable-20261109-network/check-runsc-stable-20261109.json`
- `stable-20261109/20261112-stable-20261109-network/proxy-decisions.jsonl`
- `stable-20261109/20261112-stable-20261109-network/topology.json`
- `stable-20261109/20261112-stable-20261109-provider-proxy/checks.txt`
- `stable-20261109/20261112-stable-20261109-provider-proxy/policy.json`
- `stable-20261109/20261112-stable-20261109-provider-proxy/proxy-decisions.jsonl`
- `stable-20261109/20261112-stable-20261109-safety/checks.jsonl`
- `stable-20261109/20261112-stable-20261109-syscall-compat/checks.jsonl`
- `stable-20261109/20261112-stable-20261109-syscall-compat/docker-engine-version.txt`
- `stable-20261109/20261112-stable-20261109-syscall-compat/probe-runc.json`
- `stable-20261109/20261112-stable-20261109-syscall-compat/probe-runsc-stable-20261109.json`
- `stable-20261109/20261112-stable-20261109-syscall-compat/runsc-version.txt`
- `stable-20261109/20261112-stable-20261109-syscall-compat/validation-runc.json`
- `stable-20261109/20261112-stable-20261109-syscall-compat/validation-runsc-stable-20261109.json`
- `stable-20261109/20261112-stable-20261109-syscall-matrix/engine.json`
- `stable-20261109/20261112-stable-20261109-syscall-matrix/host-state.jsonl`
- `stable-20261109/20261112-stable-20261109-syscall-matrix/matrix.jsonl`
- `stable-20261109/codex-workspace-smoke.json`
- `stable-20261109/expanded-network-syscall-summary.json`
- `stable-20261109/gvisor.tar.zstd.sha512`
- `stable-20261109/regression-summary.json`
- `stable-20261109/syscall-compat-20261112T103719Z-464018/checks.jsonl`
- `stable-20261109/syscall-compat-20261112T103719Z-464018/docker-engine-version.txt`
- `stable-20261109/syscall-compat-20261112T103719Z-464018/probe-runc.json`
- `stable-20261109/syscall-compat-20261112T103719Z-464018/probe-runsc-stable-20261109.json`
- `stable-20261109/syscall-compat-20261112T103719Z-464018/runsc-version.txt`
- `stable-20261109/syscall-compat-20261112T103719Z-464018/validation-runc.json`
- `stable-20261109/syscall-compat-20261112T103719Z-464018/validation-runsc-stable-20261109.json`
- `stable-20261109/syscall-compat-20261112T105459Z-464444/checks.jsonl`
- `stable-20261109/syscall-compat-20261112T105459Z-464444/docker-engine-version.txt`
- `stable-20261109/syscall-compat-20261112T105459Z-464444/probe-runc.json`
- `stable-20261109/syscall-compat-20261112T105459Z-464444/probe-runsc-stable-20261109.json`
- `stable-20261109/syscall-compat-20261112T105459Z-464444/runsc-version.txt`
- `stable-20261109/syscall-compat-20261112T105459Z-464444/validation-runc.json`
- `stable-20261109/syscall-compat-20261112T105459Z-464444/validation-runsc-stable-20261109.json`
- `syscall-20261111T193643Z-144750/engine.json`
- `syscall-20261111T193643Z-144750/host-state.jsonl`
- `syscall-20261111T193643Z-144750/matrix.jsonl`
- `syscall-compat-p0-20261112/checks.jsonl`
- `syscall-compat-p0-20261112/docker-engine-version.txt`
- `syscall-compat-p0-20261112/probe-runc.json`
- `syscall-compat-p0-20261112/probe-runsc.json`
- `syscall-compat-p0-20261112/runsc-version.txt`
- `syscall-compat-p0-20261112/validation-runc.json`
- `syscall-compat-p0-20261112/validation-runsc.json`

### `results/alert-rules-20261114/`

- `api-tests.txt`
- `journal-tests.txt`
- `live-api-ui.json`
- `live-burst.json`
- `rule-tests.txt`
- `sanitization-tests.txt`
- `service-checks.json`
- `summary.json`

### `results/auth-profiles-20261114/`

- `api-tests.txt`
- `okta-preflight.json`
- `ownership-tests.txt`
- `personal-preflight.json`
- `profile-tests.txt`
- `summary.json`

### `results/authenticated-workload-20261119/`

- `cleanup.json`
- `reconnect.json`
- `workload.json`

### `results/browser-acceptance-20261115/`

- `cleanup.json`
- `disconnect.json`
- `independent.json`
- `reconnect.json`
- `status.json`

### `results/browser-readiness-20261116/`

- `browser.json`
- `health.json`
- `verification.json`

### `results/browser-readiness-20261119/`

- `browser.json`
- `concurrent-relay.json`

### `results/browser-terminal-20261115/`

- `api-tests.txt`
- `deployed.json`
- `live-tests.txt`
- `live.json`
- `oidc-regressions.txt`
- `ownership-tests.txt`
- `profile-regressions.txt`
- `relay-tests.txt`
- `summary.json`

### `results/codex-https-authenticated-20261113/`

- `cancellation.json`
- `gateway-decisions.jsonl`
- `live-policy.json`
- `summary.json`
- `workspace-tasks.json`

### `results/codex-tls-authenticated-20261112/`

- `cancellation.json`
- `gateway-decisions.jsonl`
- `post-cancel-processes.json`
- `summary.json`
- `workspace-smoke.json`

### `results/coding-task-20261113/`

- `attempt-1.json`
- `login-diagnostic.json`
- `node-task.json`
- `preparation.json`
- `summary.json`

### `results/console-monitoring-20261113/`

- `api-tests.txt`
- `live-api.json`
- `live-sample.json`
- `sanitization-policy-tests.txt`
- `summary.json`

### `results/console-ui-refresh-20261120/`

- `verification.json`

### `results/export-review-console-20261120/`

- `live.json`
- `verification.json`

### `results/five-session-pilot-20261113/`

- `authenticated.json`
- `cleanup.json`
- `login-ready.json`
- `login-timeout-diagnostic.json`
- `summary.json`

### `results/https-approval-20261120/`

- `live.json`
- `regressions.json`

### `results/managed-readiness-20261116/`

- `environment.json`
- `raw.json`

### `results/managed-worker-20261113/`

- `authenticated.json`
- `checks.json`
- `environment.json`

### `results/negative-20261110T185453Z-24675/`

- `negative-controls.jsonl`
- `proxy-decisions.jsonl`
- `runc-added-capability/container-stderr.txt`
- `runc-added-capability/inspect.json`
- `runc-added-capability/probe.json`
- `runc-dual-homed/container-stderr.txt`
- `runc-dual-homed/inspect.json`
- `runc-dual-homed/probe.json`
- `runc-root-user/container-stderr.txt`
- `runc-root-user/inspect.json`
- `runc-root-user/probe.json`
- `runc-synthetic-bind/container-stderr.txt`
- `runc-synthetic-bind/inspect.json`
- `runc-synthetic-bind/probe.json`
- `runc-writable-rootfs/container-stderr.txt`
- `runc-writable-rootfs/inspect.json`
- `runc-writable-rootfs/probe.json`
- `runsc-added-capability/container-stderr.txt`
- `runsc-added-capability/inspect.json`
- `runsc-added-capability/probe.json`
- `runsc-dual-homed/container-stderr.txt`
- `runsc-dual-homed/inspect.json`
- `runsc-dual-homed/probe.json`
- `runsc-root-user/container-stderr.txt`
- `runsc-root-user/inspect.json`
- `runsc-root-user/probe.json`
- `runsc-synthetic-bind/container-stderr.txt`
- `runsc-synthetic-bind/inspect.json`
- `runsc-synthetic-bind/probe.json`
- `runsc-writable-rootfs/container-stderr.txt`
- `runsc-writable-rootfs/inspect.json`
- `runsc-writable-rootfs/probe.json`

### `results/network-20261110T180956Z-19376/`

- `check-runc.json`
- `check-runsc.json`
- `proxy-decisions.jsonl`
- `topology.json`

### `results/oidc-console-20261114/`

- `api-tests.txt`
- `oidc-tests.txt`
- `ownership-tests.txt`
- `personal-mode-restored.json`
- `private-launch-preparation.json`
- `profile-tests-optional-env.txt`
- `profile-tests.txt`
- `public-discovery.json`
- `summary.json`

### `results/quota-backup-20261120/`

- `live.json`
- `pilot-after.json`

### `results/resident-cleanup-20261113/`

- `api-tests.txt`
- `live-health.json`
- `service.json`
- `summary.json`

### `results/safety-20261110T155834Z/`

- `checks.jsonl`

### `results/safety-20261110T180847Z/`

- `checks.jsonl`

### `results/safety-20261110T185500Z/`

- `checks.jsonl`

### `results/security-history-20261113/`

- `api-tests.txt`
- `journal-tests.txt`
- `live-workflow.json`
- `sanitization-tests.txt`
- `service-checks.json`
- `summary.json`

### `results/security-operations-20261120/`

- `live.json`
- `regressions.json`

### `results/session-console-20261113/`

- `api-checks.json`
- `assets.json`
- `automated-pty-attempt.json`
- `terminal-attach.json`

### `results/session-expiry-20261113/`

- `api-background.json`
- `live-review.json`
- `worker.json`

### `results/session-readiness-20261112/`

- `environment.json`
- `raw.jsonl`
- `summary.json`

### `results/skill-adoption-20261115/`

- `installed.json`

### `results/stream-failures-20261113/`

- `environment.json`
- `runc.json`
- `runsc-stable-20261109.json`
- `summary.json`

### `results/syscall-20261110T195338Z-29350/`

- `engine.json`
- `host-state.jsonl`
- `matrix.jsonl`

### `results/tls-gateway-20261112/`

- `client-image.txt`
- `environment.json`
- `gateway-decisions.jsonl`
- `gateway-image.txt`
- `runc.json`
- `runsc-stable-20261109.json`
- `source-sha256.txt`

### `results/user-isolation-20261114/`

- `api-tests.txt`
- `journal-tests.txt`
- `legacy-worker.json`
- `live-isolation.json`
- `live-tests.txt`
- `ownership-tests.txt`
- `pilot-migration.json`
- `rule-tests.txt`
- `sanitization-tests.txt`
- `summary.json`

### `results/vm-recovery-20261113/`

- `restart.json`

### `results/workspace-deletion-20261115/`

- `check_live.py`
- `deployment.json`
- `http-browser.json`
- `initial-http-failure.json`
- `live.json`
- `personal-workspace.json`
- `regressions.json`

### `results/workspace-export-20261115/`

- `browser.json`
- `check_live.py`
- `deployment.json`
- `live.json`
- `regressions.json`

### `results/workspace-export-review-20261120/`

- `live.json`
- `regressions.json`

### `results/workspace-export-rollout-20261120/`

- `live.json`

### `results/workspace-migration-20261116/`

- `deployment.json`
- `existing-quota-regression.json`
- `live.json`
- `pilot-cutover.json`
- `precommit.json`
- `regressions.json`

### `results/workspace-quota-20261115/`

- `diagnostic.json`
- `host-errno-diagnostic.json`
- `initial-live-failure.json`
- `live.json`
- `pilot-storage.json`
- `regressions.json`
- `verification.json`

### `results/workspace-quota-integration-20261115/`

- `deployment.json`
- `legacy-pilot.json`
- `live.json`
- `regressions.json`
- `reservation-format.json`

### `results/workspace-storage-20261115/`

- `deployed.json`
- `initial-live-failure.json`
- `live.json`
- `regressions.json`

Inventory coverage at the baseline revision is **579 tracked files**, including **381 generated evidence files**.
