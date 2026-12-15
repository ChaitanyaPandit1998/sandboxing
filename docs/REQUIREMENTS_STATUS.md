# POC Requirements and Evidence Status

**Delivery checklist reviewed:** 2026-12-15. The detailed whiteboard matrix below includes earlier evidence and dated follow-ups.
**Source:** requirements captured on the project whiteboard and evidence in this repository.
**Status key:** **Demonstrated** = evidence meets the stated requirement; **Partial** = some relevant cases were exercised, but the requirement is not fully met; **Not tested** = no direct evidence yet.

## Delivery checklist

**8 of 16 milestones complete within their listed scope.** Six are partial, one is deferred, and one missed its measured target. This delivery count includes the local pilot and its validation milestones. The broader whiteboard requirements are tracked separately below.

| # | Milestone | Status | Evidence or remaining acceptance |
|---:|---|---|---|
| 1 | Local managed Codex lifecycle | Complete | Create, inspect, attach and stop through the [console](runbooks/LOCAL_CONSOLE.md). |
| 2 | Session UI and terminal usability | Complete | Action icons and labels, automatic refresh, terminal enlargement, and authenticated chat resume within the same running sandbox, and retained conversation discovery/readback in a same-owner replacement sandbox. [Console history](../DEVLOG.md). |
| 3 | Workspace persistence and quota | Complete | Retained files, measured storage and an enforced 5 GiB quota for the migrated pilot. [Quota and validation](platform/WORKSPACE_QUOTAS.md). |
| 4 | Local monitoring, alerts and export review | Complete | Policy checks, resource telemetry, allowed/blocked-site lookup, review signals, local alert history and approve/deny for member export. [Console runbook](runbooks/LOCAL_CONSOLE.md). |
| 5 | Five concurrent authenticated coding sessions | Complete | Five real Codex tasks passed and all ten generated files persisted after cleanup. [Workload report](reports/AUTHENTICATED_WORKLOAD_RESULTS.md). |
| 6 | Five-minute lifecycle drill | Complete | Five sessions expired and cleaned up. Blocked traffic triggered both expected local alerts. [Operations runbook](runbooks/PILOT_OPERATIONS.md#five-session-lifecycle-drill). |
| 7 | Backup and restore drill | Complete | A disposable timer produced an archive, restored files matched their checksums, and the restored data survived an idle VM reboot. [Development log](../DEVLOG.md). |
| 8 | Read-only Filesystem and GitHub MCP acceptance | Complete | The managed console read the approved handbook and private issue. GitHub denied the private control. Separate harness tests verified filesystem scope, write denial and gateway hostname denial. [Connector checks](validation/AGENT_SESSION_VALIDATION_PLAN.md#filesystem-and-github-live-connector-checks). |
| 9 | Managed MCP provisioning | Partial | Scoped files, token permissions and gateway rules were demonstrated in the fixture. The standard worker now assigns owner-scoped, expiring Filesystem/GitHub profiles at create and tears down sessions on revocation or expiry. Real Filesystem read and synthetic GitHub lifecycle checks passed. Authenticated GitHub acceptance in this standard flow awaits a private repository-scoped token. [Connector checks](validation/AGENT_SESSION_VALIDATION_PLAN.md#filesystem-and-github-live-connector-checks). |
| 10 | Broader policy acceptance | Partial | Selected HTTPS, filesystem and workspace approval controls passed. The broader egress matrix, prompt-injection defense and approval for other high-risk actions remain open. [Security validation](validation/SECURITY_VALIDATION_PLAN.md). |
| 11 | End-to-end startup and 20-session capacity | Partial | Warm provisioning passed 50/50 with p95 of 6.09 seconds. Cold/warm authenticated browser readiness and 20-session capacity still need measurement. Reconcile the pilot and whiteboard latency targets. [Managed readiness](reports/MANAGED_READINESS_RESULTS.md). |
| 12 | Sustained availability and recovery | Partial | The five-session run passed 61 sampled checks over 30 minutes. Full-hour expiry and whole-VM recovery during active work still need verification. [Workload report](reports/AUTHENTICATED_WORKLOAD_RESULTS.md). |
| 13 | External email alerts | Partial | SMTP delivery is implemented and tested with fixtures. Sender configuration and real inbox delivery remain pending. [Email setup](runbooks/PILOT_OPERATIONS.md#email-alerts). |
| 14 | Scheduled backup rollout | Partial | The timer and restore path passed a drill. An approved encrypted destination and operational retention remain open. [Backup runbook](runbooks/PILOT_OPERATIONS.md#scheduled-backups-and-restore). |
| 15 | Okta and remote organization access | Deferred | The OIDC candidate exists. Real sign-in, distinct-user acceptance, provider revocation and remote HTTPS remain pending. [Authentication](security/AUTHENTICATION.md). |
| 16 | Runtime overhead below 15% | Target missed | Fresh-connection HTTP and end-to-end container wall time exceeded the threshold. Confirm which workloads govern acceptance. [Benchmark report](reports/REPORT.md). |

### Active delivery order

| Priority | Workstream | Next acceptance gate |
|---:|---|---|
| 1 | Policy validation | The pinned gateway passed controlled DNS, upstream certificate, redirect and client tunnel reuse checks on both runtimes. Actual upstream reuse was not observed in the fixture. The broader transport matrix and approval for privileged actions beyond the workspace workflows remain open. [Redirect validation](security/TLS_GATEWAY.md#redirects-and-client-tunnel-reuse) · [Security validation](validation/SECURITY_VALIDATION_PLAN.md). |
| 2 | Managed MCP provisioning | Complete authenticated GitHub read and denied-control acceptance with a privately entered token. Standard connector assignment, Filesystem reads, revocation and synthetic GitHub expiry are validated. [Connector acceptance](validation/AGENT_SESSION_VALIDATION_PLAN.md#filesystem-and-github-live-connector-checks). |
| 3 | Capacity and reliability | Capture authenticated browser readiness under a defined cold/warm mix, then verify 20-session capacity and recovery during active work. Keep the measured short drill and full-hour coverage as separate evidence. [Managed readiness](reports/MANAGED_READINESS_RESULTS.md) · [Recovery runbook](runbooks/PILOT_OPERATIONS.md#recovery-acceptance). |
| 4 | Email and backup rollout | Verify a real delivery with an approved SMTP sender, then configure the backup timer with an approved encrypted destination and retention policy. On December 15, both timers were inactive, SMTP configuration was incomplete, and the backup destination configuration was absent. [Operations runbook](runbooks/PILOT_OPERATIONS.md). |

## Whiteboard requirements summary

| Group | Total | Demonstrated | Partial | Not tested |
|---|---:|---:|---:|---:|
| Functional requirements | 4 | 0 | 4 | 0 |
| Non-functional requirements | 3 | 0 | 3 | 0 |

These are status counts for the four functional and three non-functional top-level items. The policy requirement contains five separate controls, detailed below. **No top-level requirement is fully demonstrated yet.**

## Functional requirements

| ID | Requirement | Status | Evidence and remaining work |
|---|---|---|---|
| FR-1 | Support up to 20 concurrent sessions, starting with 5 | **Partial** | The cached-image sandbox benchmark passed 50/50 starts per runtime. The managed local worker also held five sessions, rejected a sixth, and passed a separate single-session authenticated persistence test. Five concurrent authenticated reply-only probes passed on one account (36.284–38.690s after login). Full service/attach readiness, distinct-user behavior and 20-session scaling remain unverified. See [worker results](runbooks/MANAGED_WORKER.md) and [baseline readiness](reports/SESSION_READINESS_RESULTS.md). |
| FR-2 | Apply the required policy checks | **Partial** | The POC verifies selected configuration and network controls, but not the complete policy set. See the five subcontrols below. |
| FR-3 | Provide a dashboard for session and suspicious-activity monitoring | **Partial** | A [live local console](runbooks/LOCAL_CONSOLE.md) manages real worker create/list/inspect/stop state and lifecycle events. Personal-mode login/attach now use an embedded browser terminal, with legacy Mac Terminal fallback. The UI now shows selected live policy checks and filterable drift/egress-denial/lifecycle review signals. Durable local event history and acknowledge/resolve/reopen alerts are implemented. Owner-scoped workspace usage, active-session counts and a 5 GiB budget (enforced for the migrated pilot, advisory for unenrolled legacy volumes) are visible; bounded owner-only export is fixture-validated; owner-confirmed deletion with an audit and in-use protection is fixture-validated; opt-in managed 5 GiB quotas passed a 22-check canary, including quota-aware export/deletion, expiry and recovery. [Existing-owner migration](runbooks/WORKSPACE_MIGRATION.md) passed a 16-check canary and actual-pilot cutover; the pilot now has an enforced 5 GiB quota with its original retained for rollback. One authenticated browser coding task, disconnect/reopen and retained-file checks passed; organization terminal access, attack detection and central delivery remain pending. |
| FR-4 | Add telemetry | **Partial** | Live Docker agent CPU/memory/PIDs, bounded gateway decision counts, lifecycle events and recorded timing charts are exposed in the local console. A bounded durable lifecycle/security journal and local alert action trail are now available. Historical resource collection, central telemetry, organization actor attribution, attack detection and external delivery remain pending. |

### FR-2 policy subcontrols

| Control | Status | Evidence and remaining work |
|---|---|---|
| Allow approved websites | **Partial** | Basic allowlisted CONNECT behavior was tested. A TLS SNI/HTTP Host mismatch succeeded inside an allowed CONNECT tunnel, so strict hostname allowlisting is not achieved. |
| Block disallowed websites | **Partial** | Basic unlisted-host and direct-egress denial probes passed. The TLS tunnel result means the current proxy does not reliably block a different encrypted hostname inside an allowed tunnel. |
| Defend against prompt injection | **Not tested** | No prompt-injection threat cases, detection, mitigation, or recovery behavior have been evaluated. Runtime isolation alone is not a prompt-injection defense. |
| Deny access to critical filesystems | **Partial** | Read-only root, no host mounts, synthetic host-marker isolation, and selected sensitive-path write probes passed. New worker code rejects unapproved or inherited mounts, host devices and unsafe temporary storage before readiness. A disposable quota-backed run verified denial for a synthetic guest marker and selected Docker socket, root SSH and gateway-private reads. Broader path coverage remains open. [Live checks](../results/quota-backup-20261120/live.json). |
| Require human approval where policy requires it | **Partial** | Synthetic egress requests were held for approval; approve and deny outcomes were observed. Workspace deletion now has verified, audited, one-use owner confirmation. Member workspace export now has a validated, separate-operator, single-use review flow with a console queue for operator decisions. Organization reviewer identity and coverage for other privileged actions remain open. [Runbook](runbooks/LOCAL_CONSOLE.md#reviewer-approval-for-member-workspace-export). |

## Non-functional requirements

| ID | Requirement | Status | Evidence and remaining work |
|---|---|---|---|
| NFR-1 | p95 latency to start a new container/session is below 20 seconds | **Partial** | Baseline five-container starts measured p95 0.486s runc / 0.444s stable runsc. Five concurrent managed-worker create requests reached login-ready in 1.117–5.707s, including queueing. A subsequent [quota-backed worker run](reports/MANAGED_READINESS_RESULTS.md) passed 50/50 starts (ten batches of five): p50 2.8055s, p95 6.0878s, max 6.4472s, including queue time with cached images. Five actual sequential [browser trials](reports/BROWSER_READINESS_RESULTS.md) reached the pre-login Codex welcome screen in 4.344–4.696s (median 4.548s). Neither sample establishes authenticated browser/attach p95. See [worker results](runbooks/MANAGED_WORKER.md). Resolve the whiteboard <20s versus agreed pilot <25s target before acceptance. |
| NFR-2 | `runc` and `runsc` benchmark difference is below 15% | **Partial; not consistently met** | In the 20-trial workload benchmark, `runsc` median was 7.7% slower for CPU, 15.0% for `/tmp` I/O, and 28.2% for fresh-connection HTTP. End-to-end container wall time was 22.2–25.7% higher. Keep-alive results were highly sensitive to TCP settings. The target is not met across all measured workloads. |
| NFR-3 | Container uptime is above 90% | **Partial** | A [30-minute pilot observation](reports/AUTHENTICATED_WORKLOAD_RESULTS.md) passed 61/61 sampled checks of five sessions and the reconciler after an authenticated coding batch. All seven local workload bursts passed. Continuous and longer-window availability and reboot during active work remain unverified. |

## Evidence boundaries and next steps

- The benchmark compares selected synthetic workloads in one Lima VM. It does not measure production application latency or full session readiness.
- The security checks are targeted configuration probes, not a security certification. A passing probe does not establish that `runsc` is more secure than `runc`.
- Close the TLS hostname enforcement gap, define prompt-injection and critical-filesystem policies, then test those controls with bypass and negative cases.
- Run five-session and then 20-session startup/load tests. Record request-to-ready p50/p95, queue time, failure rate, CPU, memory, and cleanup separately.
- Run an uptime/soak test over an agreed period and report actual availability and recovery behavior.
- Resolve the whiteboard `<20s` latency target versus the agreed pilot `<25s` target before setting a release gate.

## Related documentation

- [POC summary](overview/POC_SUMMARY.md) and [detailed experiment report](reports/REPORT.md) contain runtime and policy evidence.
- [Executive summary](overview/EXECUTIVE_SUMMARY.md) gives the leadership-level result.
- [Platform roadmap](platform/PLATFORM_ROADMAP.md) and [session control-plane spec](platform/SESSION_CONTROL_PLANE_SPEC.md) describe proposed product work and the agreed pilot scope.
- [UI prototype notes](platform/UI_PROTOTYPE.md) explain which dashboard behavior is simulated.
- [Wardyn fit assessment](platform/WARDYN_FIT_ASSESSMENT.md) records the separate control-plane compatibility checks; those do not count as a POC concurrency, latency, or uptime benchmark.

The [strict HTTPS egress plan](security/TLS_GATEWAY.md#enforcement-design-and-remaining-acceptance) defines the gateway and acceptance cases; an initial candidate is implemented with 16 passing checks per runtime, while the full matrix and default-runner integration remain pending.

**Expiry/UI follow-up (2026-11-13):** New sessions receive the agreed one-hour deadline; legacy sessions remain unchanged. Twenty-two worker checks and thirteen API/background tests passed, including injected overdue-session cleanup and workspace retention. The UI displays deadlines and sweep health, and live Inspect/layout were reviewed. Resident cleanup now runs under a supervised VM user service independently of the Mac backend (11 isolated service checks and 14 API tests passed). External alerts, SSO, full authenticated service/attach readiness and uptime remain pending; the later VM restart check is recorded below.


**Recovery follow-up (2026-11-13):** Nine actual VM stop/start checks passed with isolated synthetic resources; automatic service startup, overdue/lost-session cleanup and workspace retention were verified. Five new concurrent sessions reached login-ready in 0.788–4.259 seconds in one cached-image batch. Subsequent independent private sign-ins and five concurrent authenticated reply-only probes passed; post-login completion took 36.284–38.690s, excluding provisioning and manual login. Mac sleep recovery, sustained uptime, and statistically meaningful p95 readiness remain open; these observations do not close the top-level NFRs. [Recovery evidence](../results/vm-recovery-20261113/restart.json), [timings](../results/five-session-pilot-20261113/login-ready.json).


**Authenticated concurrency follow-up (2026-11-13):** [Five of five model probes passed](../results/five-session-pilot-20261113/authenticated.json) with zero recorded error events. This is a reply-only task in five sessions on one account, after manual login. It improves FR-1 evidence but does not close the 20-session requirement or the service-readiness p95/uptime gates. Median post-login reply completion was 37.648s; provisioning remains a separate measurement. Test sessions were stopped with workspace retained.


**Coding follow-up (2026-11-13):** One authenticated Node coding/tool task passed independent correctness checks and five generated tests. First message event: **4.233s**; first tool: **5.121s**; CLI completion: **22.099s**, excluding provisioning and login. One intermediate command failed before final success; its cause is unclassified. An initial Python task could not run because Python is absent from the image. This improves agent compatibility evidence but does not close any concurrency, latency-p95, critical-filesystem or uptime acceptance gate. [Evidence](../results/coding-task-20261113/summary.json).


**UI observability follow-up (2026-11-13):** Four local console sections now expose nine selected configuration checks, live agent resource snapshots, filterable review signals and default-deny hostname lookup. The live sample verified all nine checks, resource data and bounded egress decisions. Fourteen API tests and three sanitization/policy tests passed; browser behavior was reviewed. Live monitoring remains read-only and sampled; the later local durable journal/alert follow-up below adds a review workflow. Hostname history, a prompt-injection detector, policy editor and central alerts remain absent. FR-3/FR-4 remain partial. [Runbook](runbooks/LOCAL_CONSOLE.md#security-and-observability-views-2026-11-13).


**Durable alert/history follow-up (2026-11-13):** Resident collection now persists deduplicated lifecycle/security events, local alert state and actor-labeled action history. Real rejected-flow tests verified open → acknowledge → resolve → reopen, deduplication after collector restart and retained state after console restart. Browser controls and filters passed. Six journal, four sanitization/policy and 16 API tests passed, along with 11 isolated service checks. Retention is bounded and traffic sampling can miss events; actor attribution remains a trusted local label. FR-3/FR-4 remain partial pending detection coverage, external delivery, centralized telemetry and organization identity. [Runbook](runbooks/LOCAL_CONSOLE.md#durable-history-and-local-alerts-2026-11-13), [evidence](../results/security-history-20261113/live-workflow.json).


**Threshold follow-up (2026-11-14):** Versioned review rules now detect observed denial bursts, sustained Docker resource pressure, repeated incomplete samples and resumed collector gaps/clock changes. The UI shows triggers/review criteria and new history filters. Eight rule, seven journal, four sanitization/policy and 17 API tests passed, plus isolated service and real blocked-burst checks. Resource/gap behavior used injected unit samples. These remain pilot observation rules, not complete attack detection or uptime proof; FR-3/FR-4 remain partial. [Rule criteria and limitations](security/ALERT_REVIEW_RULES.md).


**Ownership foundation (2026-11-14):** Owner-scoped CRUD, terminal authorization, monitoring/history/alerts, per-owner persistent volumes, scoped idempotency and member/global quotas are implemented. Six ownership unit tests, 18 API tests, 19 real simulated-principal workflow checks and 22 legacy worker checks passed. Legacy rows/storage are preserved. This is a trusted local identity binding, **not SSO, real distinct-user authentication or permission for multi-user exposure**; organization identity and secure attach remain pending, so top-level statuses stay partial. [Boundary and evidence](security/USER_ISOLATION.md).


**Authentication profile preparation (2026-11-14):** Personal loopback mode remains the default; optional Okta settings, stable issuer/subject ownership mapping and explicit member/operator assignments now have offline validation and a no-fallback startup gate. Okta sign-in, verified per-request identity, expiry/logout/revocation and distinct-user authentication remain unimplemented/unverified. No top-level requirement moves to complete. [Authentication modes and delivery gates](security/AUTHENTICATION.md).


**OIDC candidate follow-up (2026-11-14):** Optional Okta code/PKCE login, signed ID-token/OIDC validation, independent browser sessions, per-request worker identity and local assignment/role reload are now implemented. Twenty simulated-provider/signed-token/loopback HTTP tests, 12 profile tests, six ownership tests and 18 API regressions passed (one live VM test skipped). The running pilot remains personal mode; real Okta login, distinct real-user resource acceptance, provider revocation and secure attach are still pending. No top-level acceptance status moves to complete. [Current authentication contract](security/AUTHENTICATION.md).


**Local browser terminal follow-up (2026-11-15):** Personal-mode owner-bound ticket/PTY relay and embedded xterm.js now support fixed Codex login/attach commands, keyboard input, resize, disconnect and stop revocation. Synthetic negative controls and an isolated real runsc/HTTP/Codex startup/cleanup test passed; browser Create/Open/keyboard/Disconnect/Stop also passed. Workspace retention was verified and disposable resources removed. No device login/model task or org/remote terminal acceptance was performed. FR-3 improves but remains partial; NFR targets and other acceptance gaps are unchanged. [Implementation and evidence](runbooks/LOCAL_CONSOLE.md#browser-terminal-for-the-local-personal-pilot-2026-11-15).

**Authenticated browser acceptance (2026-11-15):** A real personal-mode browser session completed private Codex login and a bounded Node coding task. Eight generated tests and 11 independent edge cases passed. Browser disconnect reaped the CLI, reopen retained identical file hashes, and UI stop removed both test sessions’ containers/networks and memory-backed homes. A read-only, network-disabled probe verified workspace file hashes after stop. This is one local authenticated workflow, not five-session readiness p95, uptime, comprehensive security or real SSO acceptance; top-level statuses remain unchanged. [Evidence](../results/browser-acceptance-20261115/status.json).
