# Managed quota-backed pilot readiness

**Recorded:** 2026-11-16T20:09:13+05:30. **Result:** 50/50 login-ready starts passed across ten batches of five concurrent CLI create requests. This measures the integrated worker and existing quota-backed storage, including queue time. It is not an authenticated browser/PTY or model-readiness measurement.

| Metric | Observed |
|---|---:|
| Request-to-login-ready p50 | 2.8055 s |
| Request-to-login-ready p95 | 6.0878 s |
| Maximum | 6.4472 s |
| Successful starts | 50/50 |
| Short health samples | 9/9, five sessions each |
| Observation window | 121.49 s |
| Model requests / workspace writes | 0 / 0 |
| Cleanup errors / remaining active sessions | 0 / 0 |

Percentiles use nearest rank over the 50 grouped observations. All measured starts were below both the whiteboard 20-second and agreed pilot 25-second thresholds for this narrow definition. These correlated cached-image observations on one VM do not establish a reliable production p95, cold-start behavior or an authenticated end-to-end SLO. They do not measure UI/API latency or terminal attach; no runtime performance comparison or optimization gain is claimed.

## Method and recovery scope

The [bounded helper](../../scripts/measure_managed_pilot.py) checks that the real pilot is idle and quota-backed before starting. Ten batches each launch five independent worker CLI processes. The worker serializes provisioning, verifies the quota binding, starts the fixed hardened agent/gateway policy, tests workspace writability and runs `codex --version`. An extra concurrent Node probe verifies UID 10001 and read/write access permission without writing workspace data. Previous batches are stopped before the next batch. The existing owner workspace and rollback copy are retained throughout.

The final five sessions are sampled nine times at approximately 15-second intervals. Both services stayed active and all five session access probes passed. The user reconciler was restarted before sample five and subsequent samples passed; final health was active, non-stale and error-free. This is a short process/service health smoke. It does not test gateway/provider recovery, authenticated Codex reconnection, storage remount, VM reboot, crash, suspension or sustained uptime above 90%. Samples cannot establish uninterrupted availability between observations.

The helper resolves only its unique request keys for cleanup, stops test sessions, and verifies zero active sessions, the 5 GiB hard limit and an unchanged source/target migration snapshot. An independent final inventory found zero running managed containers. No provider login, credentials, prompts or model traffic were needed; no workspace files were changed. Retained worker rows/events are test history, not active resources. The original migration rollback copy remains and ordinary workspace deletion is still guarded.

## Environment and reproduction

ARM64 Lima VM, 4 vCPUs, 6,044,124 KiB RAM, kernel **7.0.0-43-generic**, Docker **29.9.3**. Images and quota filesystem were already present. This environment supersedes earlier kernel observations only for this run; historical benchmarks retain their original environments. Captured source hashes and selected fields are in [environment evidence](../../results/managed-readiness-20261116/environment.json); individual timings and health samples are in [raw evidence](../../results/managed-readiness-20261116/raw.json).

Only run when the trusted local pilot has no active sessions and a verified migration record with unchanged copies. This creates 50 short-lived sessions, restarts the user reconciler during the final observation and retains the workspace. Do not run against unrelated workloads.

```sh
limactl copy scripts/measure_managed_pilot.py gvisor-poc:/tmp/measure_managed_pilot.py
limactl shell gvisor-poc -- python3 /tmp/measure_managed_pilot.py --allow-pilot-check
```

A failed/interrupted run requires reviewing the worker's tagged request keys and state before cleanup; never remove unrelated sessions or the actual quota/rollback volumes. This fixed helper is a pilot validation tool, not an unattended load generator or production monitor.

**Next:** Measure repeated browser-terminal attach readiness and an agreed cold/warm mix, then define and run a longer uptime/recovery window. Authenticated five-session model acceptance needs fresh private user logins. Full VM reboot recovery and the 20-session scale requirement remain open. See [requirements](../REQUIREMENTS_STATUS.md) and [migration recovery](../runbooks/WORKSPACE_MIGRATION.md).
