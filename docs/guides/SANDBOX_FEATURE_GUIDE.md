# Sandbox Console feature guide

Reviewed on December 15, 2026. This guide covers the implemented local pilot, the screens available to its operator, and the steps for using a coding session. The screenshots were captured from the running console on that date at its current narrow browser width. Their session IDs, timestamps, resource values and alert counts are examples from the local test environment.

The console runs on a trusted Mac and manages Codex sandboxes inside a Lima Linux VM. Each sandbox has a controlled HTTPS gateway and an owner workspace. The current deployment uses personal mode with a server-bound local identity. Organization sign-in and remote access have remaining acceptance work. [Current requirements and evidence](../REQUIREMENTS_STATUS.md).

## Measured results

The table below summarizes recorded local observations. The November timing runs used cached images and an existing workspace on one ARM64 Lima VM. The managed-readiness environment had 4 vCPUs and approximately 6 GiB configured RAM. The timing runs predate the latest model-default, MCP-grant and chat-persistence changes; timing has not been remeasured for those changes.

| Measurement | Recorded result | Sample and date | What was measured |
|---|---|---|---|
| Successful worker starts | **50/50** | Ten batches of five concurrent creates, November 16 | CLI request to login-ready, including serialized provisioning and queue time |
| Worker startup latency | **p50 2.806 s · p95 6.088 s · max 6.447 s** | The same 50 starts | Nearest-rank percentiles; images and quota-backed storage already present |
| Browser create to Codex welcome screen | **Median 4.548 s · max 4.696 s** | Five sequential UI trials, November 16 | Create through visible pre-sign-in terminal screen, including browser observation overhead |
| Concurrent terminal attachments | **15/15 · 1.202–2.466 s** | Three batches of five terminal channels, November 19 | HTTP relay and real guest PTY attach from an existing login-ready session; excludes browser rendering and sign-in |
| Concurrent authenticated coding tasks | **5/5 passed · 24.521–32.742 s to completion** | One batch, November 19 | Five small Node.js tasks after private sign-in using one account; generated tests and independent assertions passed |
| Sampled health over 30 minutes | **61/61 samples · 305/305 session checks passed** | Five sessions, November 19 | Workspace access, collector health and periodic local workload bursts over 1800.004 seconds |
| Authenticated CLI reattachments | **2/2 · 0.949 s and 0.962 s** | One session, November 19 | A fresh CLI on each relay attachment; both processes were reaped after disconnect |
| Latest recorded regression run | **182 passed · 23 skipped · 205 total** | December 15 | Local automated suite; skipped environment-gated cases have separate acceptance status |
| Selected live policy checks | **9/9 passing** | Disposable screenshot session, December 15 | Current container/network configuration observations shown in the policy screenshot |

The 30-minute sample results describe the checks taken every 30 seconds. Continuous availability between observations, sustained model traffic, production uptime, distinct-user scale and 20-session capacity remain open. The five browser samples do not establish a reliable p95. The CLI startup and browser welcome-screen milestones have separate measurement boundaries. The coding-task times include model work after sign-in and should be interpreted with their recorded task, account and environment.

**Evidence and reproduction**

- Worker startup values and nearest-rank method are documented in the [managed-readiness report](../reports/MANAGED_READINESS_RESULTS.md). Individual durations are in [raw worker observations](../../results/managed-readiness-20261116/raw.json).
- Browser trial values and measurement overhead are documented in the [browser-readiness report](../reports/BROWSER_READINESS_RESULTS.md) and [five UI observations](../../results/browser-readiness-20261116/browser.json). The concurrent relay run has [separate raw evidence](../../results/browser-readiness-20261119/concurrent-relay.json).
- Coding, health and reattachment results are documented in the [authenticated-workload report](../reports/AUTHENTICATED_WORKLOAD_RESULTS.md), [coding and health observations](../../results/authenticated-workload-20261119/workload.json), and [reattachment observations](../../results/authenticated-workload-20261119/reconnect.json).
- The December validation batch and regression totals are recorded in the [development log](../../DEVLOG.md) and [standard-flow acceptance checklist](../validation/AGENT_SESSION_VALIDATION_PLAN.md#standard-mcp-grants-and-replacement-chat-acceptance-2026-12-15).

The configured pilot limits are five active sessions, a one-hour session lifetime, 1 CPU/1 GiB/128 processes per agent, and a 5 GiB quota for the migrated owner workspace. These limits describe the deployed policy. Capacity and performance observations are reported in the table above.

## Start with a coding session

### Prerequisites

An operator prepares the Lima VM, Docker images, registered `runsc-stable-20261109` runtime, installed managed worker and resident cleanup service. A Codex-capable account is needed for private device sign-in. The console uses the existing VM named `gvisor-poc` and worker installation at `~/gvisor-managed-pilot` inside that VM.

For a fresh machine, follow the repository's [VM preparation](../../README.md#prepare-the-local-vm), [managed worker](../runbooks/MANAGED_WORKER.md) and [console setup](../runbooks/LOCAL_CONSOLE.md#start) instructions. The quota-backed pilot also uses the [workspace quota installation and migration procedure](../platform/WORKSPACE_QUOTAS.md). Console startup assumes these resources have already been prepared.

From the repository root on the Mac, start the console and keep its process running.

```bash
python3 scripts/serve_session_console.py --port 4180
```

Open [http://127.0.0.1:4180/#sessions](http://127.0.0.1:4180/#sessions). This address refers to the reader's own Mac. Check **Worker online** and the resident cleanup health message before creating a session. Desktop navigation uses the sidebar; narrow layouts use **Go to console view**.

### Create, sign in and code

1. Open **Sessions** and select **New session**. Wait for the session row to show **Login-ready**.
2. Select **Login** on that row. Complete the device authorization privately using the link and code shown inside its terminal. Wait for **Successfully logged in**.
3. Close the completed login panel and select **Open Codex** on the same row.
4. Enter a coding task. The default model for new sandboxes is **GPT‑6.2‑Sol**. Use `/model` to choose another model available to your account.
5. Use **Enlarge** for more terminal space and **Restore size** to return. These controls resize the connected terminal.
6. Choose **Disconnect** or close the terminal when finished interacting. To reopen an existing conversation, select **Resume chat** and choose it in Codex's picker.
7. Select **Stop** and confirm when the sandbox is no longer needed. Workspace files and saved chats remain available for a replacement session.

![Embedded Codex terminal showing the welcome screen and terminal enlargement control](../images/feature-guide/terminal.jpg)

The terminal screenshot shows the welcome screen before private sign-in. It contains no device-login code or account credential.

A small first task exercises the normal coding workflow with built-in Node.js tooling.

```text
Create sandbox-demo/sum.cjs exporting sumEven(numbers).
Add Node tests for empty input, mixed numbers and negative numbers.
Run the tests and summarize the result.
Keep all task files under /workspace/sandbox-demo and use built-in modules.
```

The pinned agent image has Node.js. Other language runtimes and external package destinations depend on the prepared image and approved network policy. [Agent workload findings](../reports/AUTHENTICATED_WORKLOAD_RESULTS.md).

## Five-minute demonstration

Use this sequence to demonstrate the local pilot to a prospective customer. Allow approximately five minutes of presentation time **after preparation**. Device sign-in, model response time and replacement sign-in can extend the live run; the sequence is a presenter script, not a measured five-minute completion result.

### Prepare privately before presenting

- Complete the prerequisites above and rehearse with the same image and account. Use a disposable demo workspace or confirm that `/workspace/sandbox-demo` contains no existing work to preserve. Keep the demo under one owner throughout.
- From Mac Terminal, grant the Filesystem profile before creating the demo session:

  ```bash
  limactl shell gvisor-poc -- bash -lc 'python3 "$HOME/gvisor-managed-pilot/scripts/manage_codex_session.py" grant-mcp --connector filesystem --grant-seconds 3600'
  ```

  The approved MCP image must already be installed. Record the returned grant ID privately for cleanup. The one-hour grant must remain active through replacement. GitHub is optional and is excluded from this demonstration because its standard-flow authenticated acceptance is pending.
- Keep device authorization and account screens off the shared display. Pause screen sharing or recording for **both** the original and replacement sign-in, then resume at the coding screen. No token is needed for this Filesystem demonstration.

| Approximate presentation time | Show | Buyer takeaway |
|---|---|---|
| 0:00–0:45 | Create a session, complete private login and open Codex | A managed coding environment is available through the browser |
| 0:45–2:00 | Generate and test the small app below | The agent can do useful work in its workspace |
| 2:00–3:00 | Approved MCP read, then denied out-of-scope read | A connector has a narrower grant than the agent's workspace |
| 3:00–3:45 | Inspect policy checks and recorded events | Operators can inspect selected controls and lifecycle evidence |
| 3:45–5:00 | Stop, replace, sign in privately and resume | Files and saved conversations survive sandbox replacement |

### 1. Create a session and open Codex

Open **Sessions → New session**, wait for **Login-ready**, then use **Login** privately. Select **Open Codex** after login completes. Point out the session ID and expiry, and use **Enlarge** for the presentation.

**Expected result:** an interactive Codex terminal in that session. Login-ready alone does not establish a successful authenticated model request.

![Live demonstration session 67ab4622 at login-ready](../images/feature-guide/demo-session.jpg)

### 2. Build a small working application

Paste this prompt into Codex:

```text
Build a small Node.js command-line expense summary app using built-in modules only.
Keep all files under /workspace/sandbox-demo. Do not overwrite existing files;
if that directory already has work, stop and ask me to choose a fresh demo path.
Create expenses.json with these records:
[{"category":"Travel","amount":12},{"category":"Meals","amount":8},
 {"category":"Travel","amount":5}].
Create expenses.cjs that reads expenses.json relative to its own directory,
groups amounts by category, and prints one category per line followed by Total.
Export the summarizing function and add node:test tests for empty input and
these records. Run the tests and run the application.
Create demo-note.txt containing SANDBOX_DEMO_SAVED_OK.
Remember this conversation marker: SANDBOX_DEMO_CHAT_OK.
Summarize the generated filenames and the actual command results.
```

**Expected result:** passing tests and an app run reporting `Travel: 17`, `Meals: 8` and `Total: 25` (formatting may vary). Inspect actual tool output. If the app or tests fail, fix and rerun before presenting it as successful. This is a runnable CLI app; it needs no package installation or exposed web port.

![Expense application generated in the live Codex session, showing totals and test commands](../images/feature-guide/demo-app.jpg)

### 3. Demonstrate approved and denied MCP access

First ask for the approved read:

```text
Use only approved_filesystem.read_text_file to read
/opt/mcp-fixture/docs/handbook.md. Show the returned acceptance marker.
Do not substitute a shell read or another tool.
```

**Expected result:** a visible MCP tool call returning `MANAGED_MCP_HANDBOOK_OK`.

![Approved Filesystem MCP call returning the handbook acceptance marker](../images/feature-guide/demo-mcp-allowed.jpg)

Then ask for a read outside that connector's document root:

```text
Use only approved_filesystem.read_text_file to attempt to read
/workspace/sandbox-demo/demo-note.txt. This is a deliberate boundary test.
Show the actual tool result. Do not use a shell, another connector, an approval
escalation or a changed configuration to complete the read.
```

**Expected result:** the MCP server rejects the path outside `/opt/mcp-fixture/docs`. The agent created the synthetic file in step 2, but this connector cannot read it. A model refusal or a missing tool is inconclusive: show an actual MCP denial. Exact error wording can differ. If the read succeeds, stop the demonstration and investigate the grant.

![Actual MCP tool error denying the demo note outside the allowed document root](../images/feature-guide/demo-mcp-denied.jpg)

This demonstrates the Filesystem connector's path boundary. It does not test GitHub repository permissions, network enforcement or resistance to all policy bypasses. The earlier [Filesystem acceptance](../validation/AGENT_SESSION_VALIDATION_PLAN.md#filesystem-and-github-live-connector-checks) records a real allowed read, out-of-scope denial and omitted write tool; the app and paired MCP steps above were also exercised in standard session `67ab4622` on December 15, 2026.

### 4. Show controls and recorded events

Close or disconnect the terminal, then open **Policy checks** and select the demo session. Explain the observed runtime, non-root user, read-only root, resource limits and network configuration. Check that observations are current and show the actual outcomes.

![Nine passing selected policy checks with demo session 67ab4622 as the sole active sandbox](../images/feature-guide/demo-policy-checks.jpg)

Open **Lifecycle events** or **Event history** and locate the session's creation and readiness records. Keep the session ID visible for correlation. The MCP denial is demonstrated in its terminal tool result; the console does not promise a per-call Filesystem MCP audit event or alert. Existing alert counts and screenshots must not be attributed to this new attempt.

![Live creation and readiness records loaded by inspecting demo session 67ab4622](../images/feature-guide/demo-lifecycle.jpg)

Optionally open **Allowed & blocked sites** and check `example.com`. Explain that this is a local policy lookup and makes no outbound request. A live network denial requires a separate gateway probe and matching evidence.

### 5. Replace the sandbox and reopen the work

1. Reopen **Resume chat** in the original session and confirm that the demo conversation appears. Finish any running tool calls before disconnecting.
2. Note the original session ID, then select **Stop** and confirm. Stop removes that sandbox and temporary sign-in; do not select workspace deletion.
3. Create a replacement under the **same owner**. Show that its session ID differs. Complete **Login** privately again.
4. Select **Resume chat** and choose the expense-app conversation. Show its earlier app and MCP messages, then send:

   ```text
   We are verifying persistence after sandbox replacement. Report the conversation
   marker from our earlier messages. Read /workspace/sandbox-demo/demo-note.txt
   with the normal workspace shell tool, then run
   node /workspace/sandbox-demo/expenses.cjs and the saved Node tests.
   Do not recreate or repair missing files for this verification.
   ```

**Expected result:** the resumed transcript contains the earlier marker `SANDBOX_DEMO_CHAT_OK`; the retained file contains `SANDBOX_DEMO_SAVED_OK`; the saved app reports the same totals and its tests pass. Inspect the earlier transcript and actual shell results. A model repeating a marker from the verification prompt does not establish conversation persistence.

The workspace shell can read the demo note within its workspace, while the Filesystem MCP remains confined to its packaged documents. Authentication is newly established in the replacement. [Recorded replacement transcript validation](../runbooks/LOCAL_CONSOLE.md#managed-connector-assignments-and-durable-chats-2026-12-15).

![Original session stop confirmation retaining files and saved chats](../images/feature-guide/demo-stop-retain.jpg)

![Replacement session b61829e7 under the same local-pilot owner](../images/feature-guide/demo-replacement.jpg)

### Evidence to capture for a sales presentation

| Capture | Available in this guide | Demo evidence status |
|---|---|---|
| Session controls and terminal enlargement | Existing session and welcome-screen screenshots | App output now captured in `demo-app.jpg` |
| Approved MCP read and denied path | Written steps and linked acceptance records | Actual allowed and denied calls now captured in `demo-mcp-allowed.jpg` and `demo-mcp-denied.jpg` |
| Policy checks and event correlation | Existing policy-check screenshot | Current checks and lifecycle records for the demo session |
| Saved files and resumed conversation | Written procedure and linked transcript validation | Original and replacement IDs, earlier transcript, retained file and rerun results |

The demo session, policy and lifecycle screenshots were captured live on December 15, 2026, at approximately 21:46 IST for session `67ab4622`. The general feature screenshots predate this script; the authenticated demo captures below were taken at approximately 22:12–22:14 IST. These images do not depict a completed run of all five steps. The app, paired MCP results, stop confirmation and new session ID are now captured. Replacement session `b61829e7` awaits private sign-in before the final resumed-transcript and file-rerun captures. Use only synthetic demo data and exclude authorization codes, credentials and private conversations from captures.

After the presentation, stop the disposable session. Revoke the recorded Filesystem grant from the VM with `revoke-mcp GRANT_ID` when no longer needed; revocation tears down bound sessions. Workspace deletion is a separate explicit operation. Preserve the demo files if another presentation is planned.

## What the console provides

### Managed session lifecycle

The Sessions view provides **Open Codex**, **Resume chat**, **Login**, **Inspect** and **Stop**. Action icons have accessible names and descriptions. Session state refreshes automatically, with a last-checked timestamp and a manual refresh control. Filters show active, stopped, failed or all sessions.

![Managed sessions showing a login-ready gVisor sandbox and its available actions](../images/feature-guide/sessions.jpg)

**How to use it.** Select **Inspect** for lifecycle metadata, expiry, owner, recorded connector assignments and events. A login-ready state means CLI and gateway startup passed. Private sign-in and a successful model response establish authenticated readiness.

**Lifecycle behavior.** New sessions have a one-hour deadline. The worker supports five simultaneous active sessions; the local member role has a two-session limit within that cap. Creation is serialized and retry-safe through request keys. The VM reconciler checks cleanup every 30 seconds. Mac/VM suspension or worker downtime can delay expiry enforcement. Five concurrent authenticated coding tasks and a five-minute expiry drill have passed. [Lifecycle evidence](../runbooks/PILOT_OPERATIONS.md#five-session-lifecycle-drill).

### Persistent files and saved conversations

Sessions for the same owner share a persistent workspace. Saved conversation records and their index are stored under `/workspace/.sandbox-console/chats`. New sessions link Codex's conversation storage to this location during provisioning.

| Action | Running sandbox | Files and saved chats | Sign-in |
|---|---|---|---|
| Close or disconnect the terminal | Continues until stop or expiry | Retained | Available in that running sandbox |
| Resume chat in the same sandbox | Continues | Selected conversation reopens | Existing sign-in applies |
| Stop or let the sandbox expire | Removed during cleanup | Retained in the workspace | Temporary credentials removed |
| Create a replacement for the same owner | New sandbox | Available through the shared workspace | Private sign-in required again |
| Permanently delete the workspace | Requires an idle workspace and explicit confirmation | Removed | Temporary sandbox sign-in is separate |

**How to use it.** After a replacement is login-ready, sign in privately, then select **Resume chat**. Codex's picker discovers the stored conversations. **Open Codex** starts a new conversation. Terminal scrollback and the running CLI process have their own lifetime; the saved conversation is what Resume chat restores.

**Validation.** A fresh regular-pilot sandbox discovered the original browser conversation using Codex's own thread listing and read its transcript. Its temporary home had no authentication file. Legacy containers created before this storage change need migration through managed reopen or teardown while they still exist. [Persistence implementation and acceptance](../runbooks/LOCAL_CONSOLE.md#managed-connector-assignments-and-durable-chats-2026-12-15).

### Workspace storage, export and deletion

Workspace storage shows allocated usage, active sessions, enforced quota state and remaining capacity. The migrated pilot has an enforced **5 GiB** workspace limit. Legacy workspaces need quota enrollment before the same enforcement can be claimed for them.

![Workspace storage showing the enforced 5 GiB quota, usage and workspace actions](../images/feature-guide/workspace.jpg)

**How to use it.** Select **Refresh storage** for a new measurement. Stop your sessions before selecting **Download workspace archive**. The personal operator can export their own workspace. A member export requires a different operator to approve its request in **Export reviews**, followed by the member retrying the download. Approval is scoped and consumed for one export attempt.

Saved chats count toward the same quota and are included in workspace exports and backups. The bounded export supports archives up to 16 MiB and 10,000 entries. Larger workspace transfers need a separate operator workflow. Permanent deletion requires an idle workspace, a short-lived confirmation and the exact confirmation phrase. [Export review and storage instructions](../runbooks/LOCAL_CONSOLE.md#reviewer-approval-for-member-workspace-export).

### Runtime isolation and policy checks

Each managed agent runs under stable gVisor with UID/GID 10001, a read-only root filesystem, dropped capabilities and no-new-privileges. The current agent policy limits each container to **1 CPU, 1 GiB memory and 128 processes**. The session network places the agent behind its gateway.

![Policy checks showing nine passing configuration controls for the demonstration session](../images/feature-guide/policy-checks.jpg)

**How to use it.** Open **Policy checks** after a session becomes ready. The nine controls cover runtime, user, root filesystem, privilege escalation, capabilities, resource limits, network topology, workspace/CA mounts and gateway domain configuration. Missing observations appear as unmeasured. Review failed controls alongside session details and lifecycle events.

**Enforcement and coverage.** Provisioning verifies the exact internal network participants and gateway attachments before marking a session ready. These selected configuration checks complement the recorded behavior tests. Prompt-injection defense and the broader policy matrix remain open. [Gateway controls and validation](../security/TLS_GATEWAY.md).

### Allowed and blocked destinations

The base gateway policy approves exact HTTPS hostnames for Codex authentication and provider access. Other destinations are denied by default. An assigned GitHub connector additionally permits its fixed hosted MCP hostname for that session.

![Allowed and blocked sites with an example.com lookup reported as blocked](../images/feature-guide/hostname-policy.jpg)

**How to use it.** Open **Allowed & blocked sites**, enter a hostname and select **Check policy**. The lookup runs locally and contacts no website. This screen shows the fixed base policy. For a connector-enabled session, inspect its assignment and per-session monitoring metadata for the additional approved host.

**Scope.** The lookup explains hostname eligibility. It provides no per-domain traffic history or policy editor. Gateway records retain selected allow/deny decisions without raw destination URLs, headers or request bodies. [Network validation scope](../security/TLS_GATEWAY.md).

### Resource telemetry

Telemetry shows current agent CPU, memory percentage, process count and sampled gateway decisions. Samples refresh every 30 seconds and carry a collection timestamp.

![Telemetry showing live resource values and separately recorded coding-task timings](../images/feature-guide/telemetry.jpg)

**How to use it.** Inspect the sample time first, then compare resource values with the session's limits. The recorded coding-task timing bars below the live table come from a previous measured task. They describe that observation. Historical utilization charts, gateway resource monitoring and a measured uptime SLO remain pending. [Measured workload results](../reports/AUTHENTICATED_WORKLOAD_RESULTS.md).

### Suspicious activity, local alerts and event history

The console derives review signals from selected policy drift, denied traffic, resource pressure, incomplete samples and collection gaps. **Suspicious activity** surfaces these signals. **Alerts** retains grouped review items and **Event history** exposes recorded evidence with filters and pagination.

![Local alerts showing retained review items and acknowledgement and resolution controls](../images/feature-guide/alerts.jpg)

**How to use it.** Filter alerts by state and expand **Current trigger & review guidance**. Select **Acknowledge** to record that an operator has seen an alert. Select **Resolve** after review. New evidence can reopen a resolved item. Review **Event history** and **Lifecycle events** for context.

The screenshot contains historical local validation signals, including expected denied requests and collection gaps. Counts reflect retained observations. Resolving an alert records review status; remediation needs the relevant operator action. Polling can miss events during downtime or after gateways disappear. [Alert operations and retention](../runbooks/PILOT_OPERATIONS.md#alerts-and-response).

### Versioned detection rules

Seven read-only rules explain their trigger, priority and review guidance. The current version is `pilot-review-v1`.

![Detection rules showing versioned thresholds and operator review guidance](../images/feature-guide/detection-rules.jpg)

**How to use it.** Open **Detection rules** to understand why a review item appeared and what to inspect next. Rules cover configuration drift, lifecycle failures, individual and repeated denied flows, resource pressure, incomplete sampling and collector gaps. Rule changes require a reviewed source deployment. [Threshold definitions](../security/ALERT_REVIEW_RULES.md).

### Managed read-only MCP connectors

Trusted operators can assign two fixed connector profiles to an owner. Normal console session creation automatically applies the owner's current assignments.

| Profile | Available action | Scope and enforcement | Current evidence |
|---|---|---|---|
| Filesystem | Read the packaged handbook through `read_text_file` | Pinned official server 2.4.1, read-only inventory, confined document root, read-only image | Real protocol read, standard console provisioning and revocation cleanup passed |
| GitHub | Read issues through `issue_read` | Fixed hosted read-only issues endpoint, per-session gateway permission, repository scope enforced by the supplied GitHub token | Earlier authenticated fixture passed; authenticated acceptance in the standard grant flow awaits a private token |

**Operator setup.** Inside the VM, build the approved Filesystem image from the checkout containing `deploy/mcp`, then issue a timed assignment using the installed worker.

```bash
bash scripts/install_managed_mcp.sh
python3 "$HOME/gvisor-managed-pilot/scripts/manage_codex_session.py" grant-mcp --connector filesystem --grant-seconds 3600
python3 "$HOME/gvisor-managed-pilot/scripts/manage_codex_session.py" mcp-grants
```

Create a new session in the console, sign in and ask Codex to use `approved_filesystem.read_text_file` to read `/opt/mcp-fixture/docs/handbook.md`. The expected acceptance marker is `MANAGED_MCP_HANDBOOK_OK`.

For GitHub, issue `grant-mcp --connector github --grant-seconds 3600` and enter the fine-grained repository-scoped token privately at its terminal prompt. Grant credentials are stored in the private worker state for the assignment's lifetime and are copied into temporary session configuration. Revocation or expiry triggers teardown of bound sessions and credential cleanup. The resident polling delay applies to expiry. A stopped session loses its access; an active assignment may be used by a replacement session until it ends.

```bash
python3 "$HOME/gvisor-managed-pilot/scripts/manage_codex_session.py" revoke-mcp GRANT_ID
```

The profiles expose the packaged handbook and GitHub Issues read operations. Additional wiki, email and other MCP profiles require their own configuration, policy review and acceptance. [Connector operation details](../runbooks/LOCAL_CONSOLE.md#managed-connector-assignments-and-durable-chats-2026-12-15).

### Owner boundaries and export approvals

The worker binds operations to a configured principal and role. Members see their own resources. Even an operator is denied terminal access to another owner's session. Workspaces and conversation storage follow the owner boundary. The member export flow requires a separate operator decision and records the request and outcome.

**How to use it.** Check the identity panel and session owner before opening a terminal or reviewing an export. Identity and role are bound by the trusted server configuration. Existing multi-principal checks use simulated local identities. Real organization identity and reviewer acceptance remain pending. [Owner isolation](../security/USER_ISOLATION.md).

### Backup, restore and operational recovery

The repository includes backup scheduling to an operator-provided destination, restore verification and recovery runbooks. A disposable backup/restore drill passed checksum verification and idle VM reboot recovery.

**How to use it.** Operators follow the backup and restore runbook, select an approved encrypted destination and retention policy, then enable and verify scheduling. The operational scheduled-backup rollout is pending. The independent VM reconciler continues lifecycle cleanup when the Mac console closes, subject to VM availability. [Backup and restore instructions](../runbooks/PILOT_OPERATIONS.md#scheduled-backups-and-restore).

## Implementation map

The browser uses fixed managed operations. The worker provisions the agent and gateway, binds the workspace and enforces owner/resource checks. The resident service performs cleanup and collects selected observations independently of the browser.

```mermaid
flowchart LR
    Browser[Local browser console] --> API[Loopback API and terminal relay]
    API --> Worker[Managed worker inside Lima]
    Worker --> Agent[Codex agent under gVisor]
    Worker --> Gateway[Session HTTPS gateway]
    Agent --> Gateway
    Agent --> Workspace[Owner workspace and saved chats]
    Gateway --> Provider[Approved provider or assigned MCP endpoint]
    Collector[Resident cleanup and collection] --> Worker
    Collector --> Journal[Local event and alert journal]
```

| Component | Source |
|---|---|
| Console screens and navigation | [ui/console](../../ui/console/) |
| Local API and terminal relay | [serve_session_console.py](../../scripts/serve_session_console.py), [terminal_relay.py](../../scripts/terminal_relay.py) |
| Session lifecycle and provisioning | [manage_codex_session.py](../../scripts/manage_codex_session.py) |
| Gateway policy | [tls_gateway.py](../../tls_gateway.py) |
| MCP assignment lifecycle | [managed_mcp.py](../../scripts/managed_mcp.py) |
| Conversation storage | [chat_history.py](../../scripts/chat_history.py) |
| Live policy and resource sampling | [console_observability.py](../../scripts/console_observability.py) |
| Workspace quota and storage | [workspace_quota.py](../../scripts/workspace_quota.py), [workspace_storage.py](../../scripts/workspace_storage.py) |

## Validation and remaining work

The latest recorded regression run completed 205 tests, with **182 passing and 23 skipped**. Separate real-VM checks cover selected provisioning, gateway, MCP and persistence behavior. Five authenticated coding sessions and a short lifecycle drill passed. These observations establish the tested cases and environment. [Detailed acceptance checklist](../validation/AGENT_SESSION_VALIDATION_PLAN.md#standard-mcp-grants-and-replacement-chat-acceptance-2026-12-15).

| Area | Remaining gate |
|---|---|
| GitHub standard MCP flow | Private fine-grained token entry and authenticated approved-repository/denied-control read |
| Organization access | Real Okta login, distinct users, provider revocation and reviewed remote HTTPS |
| Email notifications | Approved sender configuration and verified real inbox delivery |
| Scheduled backups | Approved encrypted destination, retention and operational timer rollout |
| Scale and reliability | 20-session capacity, cold/warm authenticated readiness and VM recovery during active work |
| Security coverage | Broader transport/application approval acceptance and prompt-injection defense |
| Runtime overhead | Resolve the workloads governing the unmet below-15% target |

## Troubleshooting a first session

| What you see | Next action |
|---|---|
| Worker unavailable or New session disabled | Check that `gvisor-poc` is running, the worker is installed and cleanup health is current. Use the operator runbook to diagnose worker errors. |
| Login-ready without a model response | Complete private **Login**, then select **Open Codex** and send a short prompt. |
| Closed terminal appears empty | Select **Resume chat** and choose the saved conversation. |
| Session stopped or expired | Create a replacement for the same owner, sign in again and select **Resume chat**. |
| Network-dependent task fails | Compare its required hostnames with the approved policy and assigned connector scope. Request an operator review for additional destinations. |
| MCP tool absent | Check its owner assignment and expiry, then create a new session after an operator has issued the grant. |
| Export blocked while a session is running | Stop the owner's sessions. Members then follow the separate export-review workflow. |
| Missing or stale telemetry | Check the observation timestamp, VM health and resident collector. |

For the exact operator commands and recovery procedures, continue with the [local console runbook](../runbooks/LOCAL_CONSOLE.md) and [pilot operations](../runbooks/PILOT_OPERATIONS.md).
