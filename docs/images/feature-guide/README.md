# Screenshot provenance

Captured on December 15, 2026, from the running personal-mode Sandbox Console at `http://127.0.0.1:4180`. The browser viewport was approximately 561 CSS pixels wide. Some pages use full-page captures to include their controls and explanations.

| File | Captured state |
|---|---|
| sessions.jpg | Disposable session `7abd1d5d` at login-ready with its action controls |
| terminal.jpg | The same session's embedded Codex welcome screen before private sign-in |
| policy-checks.jpg | Nine passing selected configuration checks for disposable session `421666c3` |
| workspace.jpg | Actual owner workspace showing its enforced 5 GiB quota |
| telemetry.jpg | Live resource values for the disposable session and previously recorded coding-task timings |
| alerts.jpg | Existing local review history, including validation traffic and collection-gap signals |
| hostname-policy.jpg | Local lookup reporting `example.com` as blocked |
| detection-rules.jpg | Current versioned operator review rules |

Both disposable sessions were stopped after capture. The owner workspace was retained. The alert screenshot reflects pre-existing local observations. No alerts were acknowledged or resolved for the walkthrough. No device-login code, token, account credential or private coding prompt is included in these images.

The images are unedited browser captures. Captured values show that observation and can differ from a later deployment. The accompanying [feature guide](../../guides/SANDBOX_FEATURE_GUIDE.md) provides usage steps and validation scope.

## Sales demonstration captures

Captured live on December 15, 2026, at approximately 21:46 IST at the same default browser width.

| File | Captured state |
|---|---|
| demo-session.jpg | New disposable session `67ab4622`, login-ready, Filesystem assignment applied |
| demo-policy-checks.jpg | Nine passing selected configuration checks with that session as the sole active sandbox |
| demo-lifecycle.jpg | Creation at 21:45:43 and ready at 21:45:45, loaded by inspecting that session |

At this initial capture, the session was awaiting private Codex sign-in. The authenticated captures below show the subsequent app and MCP checks. The original session was then stopped; its Filesystem assignment expires at approximately 22:45 IST.

### Authenticated app and connector captures

Captured live at approximately 22:12–22:14 IST on December 15, 2026.

| File | Captured state |
|---|---|
| demo-app.jpg | Codex generated the expense app and ran Node tests; totals Travel 17, Meals 8, Total 25 |
| demo-mcp-allowed.jpg | Actual `approved_filesystem.read_text_file` call returned `MANAGED_MCP_HANDBOOK_OK` |
| demo-mcp-denied.jpg | Actual same-tool request for `/workspace/sandbox-demo/demo-note.txt` returned an out-of-root error |
| demo-stop-retain.jpg | Original `67ab4622` stop confirmation explaining retained files/chats |
| demo-replacement.jpg | New same-owner session `b61829e7`, after original stop completed |

The original session was authenticated and then stopped. The app and MCP results were observed in the live terminal; the screenshots are unedited viewport captures. Replacement sign-in and resumed-chat verification remain pending. The Filesystem grant still expires at approximately 22:45 IST and can end a bound replacement session.
