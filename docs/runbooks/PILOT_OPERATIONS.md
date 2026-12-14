# Pilot operations and recovery

The pilot runs on one Lima worker with a local console, resident reconciler and quota mount service. The local operator owns incident response and recovery. Keep the console loopback-only while organization identity and remote access are pending.

## Alerts and response

| Signal | First response | Recovery evidence |
|---|---|---|
| Policy drift or mount rejection | Inspect the session lifecycle and the selected policy checks. Pause new work if the runtime or mount policy cannot be verified. Correct the deployment configuration before creating a replacement. | A fresh session passes policy checks and its approved filesystem and network controls. |
| Lost agent or failed cleanup | Use **Inspect** and **Lifecycle events** to distinguish `resource_lost` from a provisioning or cleanup failure. Check the reconciler before retrying a failed stop. | The old session is terminal and its agent, gateway and networks are gone. A replacement can read the saved workspace and has a fresh temporary home. |
| Collector gap or stale health | Check worker connectivity, VM suspension and the user reconciler. Treat the gap as missing visibility. | The reconciler records a fresh successful sweep and the console reports current samples. |
| Quota backing unavailable | Check the quota mount service and storage identity. Resume creates only after the worker verifies the expected mounted volume and hard quota. | The owner can read the expected workspace with the configured quota. |

The Alerts view is the local review queue. The optional email service forwards a short summary containing the rule, severity, timestamp and a redacted reference. [Current alert rules](../security/ALERT_REVIEW_RULES.md).

### Email alerts

Choose a sender account or authenticated SMTP relay with implicit TLS. For a personal Gmail sender, use `smtp.gmail.com:465`, enable 2-Step Verification and create an app password for the pilot if the account supports it. [Google app passwords](https://support.google.com/accounts/answer/185833).

Install `send_alert_email.py` alongside the worker scripts and copy `gvisor-poc-alert-email@.service` and `gvisor-poc-alert-email.timer` from `deploy/systemd/` into `~/.config/systemd/user/` on the VM. Create `~/.config/gvisor-poc/` with mode `0700`. Save the following settings in `alert-email.env` in that directory and replace the example addresses with the chosen sender and approved recipient.

```ini
SMTP_HOST=smtp.gmail.com
SMTP_PORT=465
SMTP_FROM=pilot-sender@example.com
SMTP_USERNAME=pilot-sender@example.com
SMTP_TO=operator@example.net
```

Save the app password in a separate `smtp-password` file with mode `0600` in the same directory. The user service reads it through a systemd credential. Enter it privately in the guest, without putting it in the shell command line or terminal history:

```sh
umask 077
read -rsp 'SMTP app password: ' pilot_smtp_password
printf '\n'
printf '%s' "$pilot_smtp_password" > "$HOME/.config/gvisor-poc/smtp-password"
unset pilot_smtp_password
```

Send one synthetic test and check the recipient inbox before enabling the timer.

```sh
systemctl --user daemon-reload
systemctl --user start gvisor-poc-alert-email@test.service
journalctl --user -u gvisor-poc-alert-email@test.service -n 10
systemctl --user start gvisor-poc-alert-email@dispatch.service
systemctl --user enable --now gvisor-poc-alert-email.timer
```

The first dispatch establishes a baseline. Later runs forward new and reopened alerts, with up to ten per batch. Failed deliveries retry from the last accepted message. A crash after SMTP acceptance can repeat a message with the same Message-ID. SMTP acceptance records the relay handoff. Check the inbox for delivery confirmation. To pause email, disable and stop `gvisor-poc-alert-email.timer`. The local Alerts view continues to collect and show events.

Read-only checks from Mac Terminal:

```sh
limactl list
limactl shell gvisor-poc -- systemctl is-active gvisor-workspace-quota.service
limactl shell gvisor-poc -- systemctl --user is-active gvisor-poc-reconciler.service
limactl shell gvisor-poc -- bash -lc 'python3 "$HOME/gvisor-managed-pilot/scripts/manage_codex_session.py" health'
```

## Backups and retention

- Workspace data survives session stop and replacement. Login homes expire with their sessions. Agree on backup frequency, retention and recovery objectives before onboarding other users.
- For a small, idle workspace, use the local console's bounded owner export. Store it in approved encrypted storage and verify a restore in a disposable workspace before relying on it. The current exporter supports regular files and directories up to 16 MiB. Larger or link-containing workspaces require a separately validated backup path.
- The retained migration copy is a snapshot from before cutover. New files in the active workspace can prevent rollback. Check the migration record and preserve newer data before choosing rollback or finalization. [Migration runbook](WORKSPACE_MIGRATION.md).
- Keep backup files according to the approved retention policy. The timer creates one new archive per successful run. Monitor the destination's free space.

### Scheduled backups and restore

The optional user timer backs up one explicitly selected, idle workspace once a day using the existing 16 MiB archive limit. Backups run on the Lima worker and exclude the temporary login home. The browser export approval flow applies to browser downloads. The timer runs as a trusted worker operator and writes the archive to a private operator-owned directory. Use an encrypted backup destination outside the VM's primary storage and set its permissions to `0700`.

After deploying `workspace_backup.py` and `workspace_export.py` to the worker scripts directory, install the service and timer templates from `deploy/systemd/` into `~/.config/systemd/user/` on the VM. Create `~/.config/gvisor-poc/backup-local-pilot.env` with `BACKUP_DIRECTORY` set to the absolute path of the private destination. Then run on the VM:

```sh
systemctl --user daemon-reload
systemctl --user enable --now gvisor-workspace-backup@local-pilot.timer
systemctl --user list-timers gvisor-workspace-backup@local-pilot.timer
journalctl --user -u gvisor-workspace-backup@local-pilot.service -n 20
```

The successful job reports the archive filename, byte count, and SHA-256 hash. An active workspace, unreadable content, an unsupported file type, a missing destination, or an archive above the limit fails the run. Check the worker journal and retry during an idle window.

For a restore drill, provision a separate workspace for a disposable principal, stop its session, and confirm the destination workspace is empty. Run the operator CLI below from inside the guest with that principal and the chosen archive path. It checks the archive hash against its filename and places recovered files under `/workspace/restored`. The target must be stopped and empty. Start a session for that principal and compare the recovered files with their expected checksums.

```sh
python3 "$HOME/gvisor-managed-pilot/scripts/workspace_backup.py" \
  --principal restore-drill restore /path/to/backup/workspace-TIMESTAMP-SHA256.tar
```

## Recovery acceptance

The 20 November isolated drill simulated loss of a disposable agent while a Node process was active. The worker marked the old session `resource_lost`, removed its resources and created a replacement with the saved workspace marker and a fresh home. A separate simulated policy rejection exercised failed-create cleanup. This drill used an ordinary fixture volume. A planned whole-VM restart during active work and central alert delivery remain open. [Live checks](../../results/security-operations-20261120/live.json).

### Five-session lifecycle drill

Run the [reliability check](../../scripts/check_pilot_reliability.py) on an idle pilot VM using a new fixture directory. Copy the script and `test_security_alerts_live.py` into the same guest directory. From there run:

```sh
drill_root=$(mktemp -d "$HOME/.local/state/reliability-drill.XXXXXXXX")
drill_unit="poc-reliability-${drill_root##*.}"
systemd-run --user --unit="$drill_unit" \
  --setenv="PYTHONPATH=$HOME/gvisor-managed-pilot/scripts" \
  /usr/bin/python3 "$PWD/check_pilot_reliability.py" --fixture-dir "$drill_root/run" --minutes 5
journalctl --user -u "$drill_unit.service" -n 10 --no-pager
```

The guest service writes progress to the journal and survives the launching terminal closing. The drill provisions five disposable sandboxes across three test principals. It samples local file writes and reads every 30 seconds, sends five policy-denied probes that never reach the external site, and observes the reconciler expire sessions and remove their resources. It uses no Codex sign-ins or model requests. A five- or ten-minute run shortens the fixture deadlines after provisioning and verifies the expiry and cleanup path over that interval. Use `--minutes 60` to leave the normal one-hour deadlines in effect and measure full-hour coverage. Run a separate loopback console bound to the fixture's `worker` state directory to see and acknowledge the resulting alerts as a test operator. Keep the Mac and VM awake for the run. A sampling gap above 90 seconds fails the coverage check even if expiry and cleanup succeed. The drill records its results in `$drill_root/run/worker/reliability-result.json` and removes the disposable workspace volumes.


### Quota-backed backup and agent recovery drill

The disposable quota drill verified loss of an active agent, removal of its resources and replacement access to the saved file with a fresh temporary home. An export attempt while the replacement ran was refused. After it stopped, the bounded archive contained only the two expected fixture files. The drill released the disposable source allocation, restored the validated archive as UID 10001 into a fresh, empty quota-backed workspace, and verified both files byte for byte and the absence of the old temporary home marker. Cleanup removed the two fixture workspaces and isolated registration. The production pilot separately reported zero sessions, an active reconciler and an enforced 5 GiB quota. [Drill results](../../results/quota-backup-20261120/live.json) · [Pilot status](../../results/quota-backup-20261120/pilot-after.json).

This demonstrates file-content recovery for the bounded export format. Retention enforcement, large-workspace coverage, and whole-VM recovery during active work remain open. The drill restored a disposable source archive into a fresh workspace.
