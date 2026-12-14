<p align="center"><img src="assets/AppIcon.png" width="128" alt="MacDPI TR app icon"></p>

# MacDPI TR

[English](README.md) · [Türkçe](README.tr.md)

A native macOS interface for [SpoofDPI](https://github.com/xvzc/spoofdpi), with English and Turkish UI. It offers three profiles for trying to reach services such as Discord and Roblox on networks using DPI-based blocking in Türkiye. It is not a port of Windows GoodbyeDPI.

**[Download the latest release](https://github.com/berkaykrb/MacDPI-TR/releases/latest)** · Apple Silicon · macOS 13+

## Quick start

1. Download and unzip the application, then open **MacDPI TR**.
2. Keep the **Recommended** profile and choose **Start**. Complete the macOS administrator authorization dialog.
3. Wait for **Connected**, then fully quit and reopen Discord/Roblox.
4. Choose **Stop** when finished. Previous DNS settings and the engine's network changes are restored.

No Terminal window opens. The connection runs in a detached background process. When quitting, choose **Disconnect and quit** or **Keep in background**. Reopen the app to manage an existing session. Choose **English** or **Türkçe** in the top-right language menu; the choice is saved.

If macOS blocks the local build, use the app-specific **Open Anyway** option in **System Settings → Privacy & Security**. The release is ad hoc signed and **not notarized by Apple**.

When upgrading from 1.0, use **Sync status** if prompted. It fixes access to the old status directory without stopping the connection. Keep the old Terminal session open until you stop that old connection; subsequent starts use the background workflow.

## Automatic reconnect

Enable **Automatically reconnect after interruptions** to recover an established connection after the engine exits, the physical network/IP changes, or three consecutive DNS-path checks fail. The checkbox is off by default and its preference is saved. On a current active session, changing it takes effect immediately without another administrator prompt; sessions started by older versions apply it on the next manual start.

The background supervisor restores the previous settings before retrying the same profile. Retry delays increase from 2 to 4, 8, 16 and at most 30 seconds. The UI shows **Reconnecting…**, the attempt number and countdown, with **Stop** available. A healthy connection lasting at least a minute resets the retry delay.

**Stop always cancels retries**, even while waiting. Turning the checkbox off during a retry wait also cancels that wait. An unsuccessful initial setup, a configuration error or an incomplete cleanup is not retried automatically. The initial connection still requires normal macOS authorization. The feature works while the app window is closed if you choose **Keep in background**; a reboot or killed supervisor requires a manual start.

While enabled, connection monitoring queries `example.com` through the local encrypted-DNS path. A single failed check or an individual blocked site does not trigger a reconnect.

## Network compatibility

The app does not restrict operation by provider name. It uses TLS fragmentation, UDP/QUIC techniques and encrypted DNS. It may work on other networks using similar blocking methods, but results depend on the provider's regional infrastructure and filtering.

| Provider | Verification |
| --- | --- |
| Turkcell Superonline | Live TUN start/stop and Discord/Roblox HTTPS access verified with Recommended |
| Türk Telekom / TTNET | Not tested yet |
| TurkNet | Not tested yet |
| Vodafone Net | Not tested yet |
| Türksat Kablonet | Not tested yet |
| Other fixed or mobile networks | Not tested yet |

This is not a guarantee for every subscriber. Report the provider, connection type, macOS/app version and profile using the compatibility issue form. Do not post passwords, IP addresses or unredacted logs. Discord voice chat and Roblox game sessions must be tested separately from HTTPS access.

## Profiles

| Profile | TLS split | Primary DoH | Fallback DoH |
| --- | --- | --- | --- |
| Recommended | 1 byte | Google | Cloudflare |
| Balanced | 8 bytes | Cloudflare | Google |
| Alternative SNI | SNI | Google | Cloudflare |

TUN mode uses four fake preflight packets for UDP and QUIC. In the 1.1.0 live test, the app started/stopped a TUN connection and received TLS/HTTP responses from Discord, Gateway, CDN, Roblox web, Auth and Asset Delivery. See [validation](VALIDATION.md).

## Requirements and scope

- Apple Silicon, macOS 13+, `/usr/bin/python3`, and an administrator account. This release does not include an Intel build.
- Official SpoofDPI **1.7.0** engine. Exact download URL and SHA-256 hashes are pinned in `vendor/engine.json`.
- TUN mode is experimental upstream. This is **not a VPN** and does not hide your IP address. IP-level blocks may remain.
- The local DNS bridge listens only on `127.0.0.1:53` over UDP/TCP and forwards queries to Google/Cloudflare over HTTPS.
- No certificates are installed and TLS content is not decrypted. DHCP, static IP and firewall settings are not modified.
- Stop other VPN/TUN software before starting. Stop this connection before switching Wi-Fi/Ethernet.

## Build and test

Requires Xcode Command Line Tools and Python 3. No Homebrew or pip dependency is required.

```sh
python3 scripts/fetch_engine.py
python3 scripts/test.py
python3 scripts/build.py
```

Output: `dist/MacDPI TR.app`. The engine is fetched only from the official GitHub release, and both archive and executable hashes are checked. Standard ICNS sizes are built from `assets/AppIcon.png` using macOS tools. Build products, cached engine binaries and logs are excluded from Git.

## Status and authorization

The UI reads an atomic public status file and checks the supervisor's heartbeat. Start stays disabled while authorization/startup is pending and while connected. Stop becomes available for an active session. A stale process triggers recovery instead of a false Connected state.

Starting uses a short privileged launcher, which detaches the supervisor with redirected standard streams and an inherited session lock. Only one connection can own the lock. Stop and active-session log requests use a root-owned Unix socket. The server checks the client's UID with `getpeereid` and accepts only the session owner or root. No network management port or arbitrary-command API is exposed. Administrator passwords are not stored. No login LaunchDaemon/LaunchAgent is installed.

`/var/db/macdpi-tr` is root-owned with `0755` permissions. Public status is `0644`; DNS backup and logs remain `0600`. This lets the ordinary UI read status without exposing private backup/log contents to other users.

The current release starts its privileged Python controller from the application bundle, so use a trusted build. Developer ID signing, notarization and a separately signed privileged helper are not configured in this release.

## Recovery and diagnostics

Use **Restore network settings** after a forced termination or stale session. The backup survives reboot. DNS changes made later by another application are preserved. **Test access** and **Logs** open inside the app. Raw engine logs retain upstream wording and can contain visited domains; review them before sharing.

## License

The interface/controller is MIT licensed. SpoofDPI is Apache-2.0 licensed; its license is included in `vendor/SPOOFDPI-LICENSE.txt` and in the app. English and Turkish documentation accompany the release.
