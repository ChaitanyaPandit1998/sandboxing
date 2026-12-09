# Browser terminal readiness and sampled health

## Browser measurements — 2026-11-16

Five sequential trials through the actual loopback personal-mode UI passed **Create → Open Codex → visible welcome screen → Close terminal → Stop**. One exploratory warm-up was excluded because manual inspection time contaminated its timing. The migrated 5 GiB workspace was already present, agent/gateway images were cached and the console was already loaded.

| Trial | Create to login-ready | Login-ready to welcome screen | Create to welcome screen |
|---|---:|---:|---:|
| 1 | 1.632 s | 3.064 s | 4.696 s |
| 2 | 1.505 s | 3.043 s | 4.548 s |
| 3 | 1.615 s | 3.047 s | 4.662 s |
| 4 | 1.304 s | 3.040 s | 4.344 s |
| 5 | 1.507 s | 3.041 s | 4.548 s |

Median create-to-screen: **4.548 seconds**; maximum: **4.696 seconds**. The host wall-clock measurements include browser action/locator observation overhead; they are exploratory user-flow measurements, not precision browser performance marks. No reliable p95 or concurrent browser-terminal SLO is established from five sequential samples. The earlier [50-start managed-worker run](MANAGED_READINESS_RESULTS.md) measures a separate CLI/login-ready milestone; do not combine its observations with these values.

The terminal milestone is **“Welcome to Codex” visible inside the iframe**. It is the pre-authentication welcome screen, not a logged-in model session. No device-login flow, credentials or model request was initiated; terminal text was not retained in the evidence. All five measured sessions and the warm-up were stopped through the UI. Closing the terminal disconnects its CLI process; session Stop then removes temporary sandbox resources and keeps the persistent workspace.

[Sanitized browser measurements](../../results/browser-readiness-20261116/browser.json).

## Five-minute sampled health and service restart

All **21/21 samples** passed across **300.005 seconds** with five sessions each (105 successful session-access observations). Every sample found the collector active, its health record non-stale and error-free, and the quota service active. Sampling was approximately every 15 seconds; the largest observed gap was below 16 seconds. The user reconciler was restarted at approximately 150 seconds, and all subsequent samples passed.

This is idle/read-access and service health, not five concurrent coding/model workloads or continuous availability. Sampling may miss short interruptions. Five minutes does not establish the >90% sustained-uptime requirement; agree a longer observation window and recovery scenarios before acceptance. The run did not reboot the VM, unmount storage, restart the gateway, disconnect the provider or test browser channels during the health window.

The [bounded helper](../../scripts/measure_pilot_health.py) requires an idle, verified quota-backed pilot. It creates five sessions, checks non-root workspace access and service/collector health, then stops only its tagged sessions. No workspace writes, login homes, credentials or model calls are inspected. Final migration verification found unchanged source/target contents and an enforced 5 GiB quota. Zero active sessions and an independent zero-running-container check passed. The original rollback copy remains. [Raw health samples and cleanup](../../results/browser-readiness-20261116/health.json), [verification/source hashes](../../results/browser-readiness-20261116/verification.json).

```sh
limactl copy scripts/measure_pilot_health.py gvisor-poc:/tmp/measure_pilot_health.py
limactl shell gvisor-poc -- python3 /tmp/measure_pilot_health.py --allow-pilot-check
```

Do not run alongside unrelated pilot workloads. An interruption requires reviewing the tagged request keys before cleanup; never delete the actual workspace or rollback volume.

## Concurrent terminals and VM startup recovery — 2026-11-19

Three batches each opened five terminal channels concurrently through the console HTTP interface and real guest PTYs. All **15/15** delivered the Codex welcome output in **1.202–2.466 seconds** from the start of terminal attach. Each batch confirmed all five channels were open together and reaped all five before the next batch. The relay timings begin with existing login-ready sessions and exclude browser rendering and sign-in.

A separate five-tab run through the personal browser console confirmed **5/5 Codex welcome screens connected at the same time**. The original browser tab was still showing a connection error after the host console restarted. A fresh tab resolved it. The browser run verified simultaneous rendering and closed all five panels. Five login-ready sessions were left for private sign-in for the authenticated workload follow-up.

The VM was initially stopped. After startup, the quota service and reconciler were active, the exact 5 GiB quota was enforced, and the migrated workspace matched the retained original. The repeated relay test stopped all its sessions with zero active sessions and zero cleanup errors. This startup check covers recovery from a stopped VM with idle storage. Recovery of in-flight coding work and the 30-minute workload run still require testing.

[Relay timings and recovery checks](../../results/browser-readiness-20261119/concurrent-relay.json) · [Browser evidence](../../results/browser-readiness-20261119/browser.json).

## Remaining acceptance

Run repeated browser timing batches, include cold-image and first-storage conditions where relevant, and run concurrent authenticated tasks after fresh private user logins. An authenticated workflow already passed previously, but these measurements do not retest it. Recovery of interrupted sessions, provider disconnection/reconnection, sustained availability, distinct organization identities and the 20-session requirement remain open. Retain the actual migration rollback copy until workspace acceptance.
