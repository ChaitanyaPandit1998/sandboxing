# Five-session authenticated coding and health check

On 19 November 2026, five sessions signed in privately using the same account. A concurrent batch asked each Codex CLI to implement and test a small Node.js function in its own directory within the pilot workspace. The worker used its existing sandbox and network policy. Each result was checked with the generated test suite and five independent assertions.

| Session | First Codex message | Completion | Generated tests and independent checks |
|---|---:|---:|---|
| 1 | 13.728 s | 25.573 s | Passed |
| 2 | 12.099 s | 24.521 s | Passed |
| 3 | 14.236 s | 31.308 s | Passed |
| 4 | 12.223 s | 27.202 s | Passed |
| 5 | 13.199 s | 32.742 s | Passed |

Times run from CLI launch after sign-in. The first message is the first observable agent message event. All five tasks completed with exit code zero and zero reported error events. This is one batch on one VM with one signed-in account. [Earlier browser and relay readiness results](BROWSER_READINESS_RESULTS.md).

## Terminal reconnect

One authenticated session was opened, disconnected, reopened with a fresh CLI, and disconnected again via the console HTTP relay. Both attachments showed authenticated CLI output, and both terminal processes were reaped. Attach times were 0.949 and 0.962 seconds. The reconnect check covers reattaching to the same session and opening a fresh CLI. Browser rendering and resumption of in-flight work remain separate checks. [Reconnect evidence](../../results/authenticated-workload-20261119/reconnect.json).


## Thirty-minute observation

After the initial coding batch, the harness sampled non-root workspace access and reconciler health every 30 seconds. At the start and every five minutes, it also repeatedly ran the generated function on a fixed array for approximately one second per session. All **61/61** samples and **305/305** per-session checks passed over **1800.004 seconds**. The seven local workload bursts passed across all five sessions. The largest spacing between observations was **30.009 seconds**. This is sampled availability for the defined pilot workload. Sustained model traffic, continuous availability between samples, and VM reboot during an active workload remain untested. [Workload and health evidence](../../results/authenticated-workload-20261119/workload.json).

## Cleanup and storage

All five test sessions were stopped and their agent containers, gateways and temporary networks were verified absent. A fresh read-only, network-disabled container found all ten expected generated files under `pilot-coding-042ecf8f2166` in the persistent workspace. The 5 GiB quota was enforced. The retained pre-migration copy now differs from the active workspace because the coding tasks added files. The rollback guard requires handling newer data before switching back. [Cleanup evidence](../../results/authenticated-workload-20261119/cleanup.json).
