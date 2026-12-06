# Validation

[English](VALIDATION.md) · [Türkçe](VALIDATION.tr.md)

## 1.1.0 live baseline — 5 December 2026

Tested on Apple Silicon/macOS with Turkcell Superonline:

- Fixed old status directory access without stopping the existing connection.
- The UI detected the old active session, disabled Start and enabled Stop.
- Stopped the old session from the app and restored previous settings.
- Started a detached TUN session without opening Terminal.
- Stopped the new session through UID-verified IPC without requesting another administrator password.
- Access diagnostics opened inside the app and reported:

| Host | HTTP response |
| --- | --- |
| example.com | 200 |
| discord.com | 200 |
| gateway.discord.gg | 404 |
| cdn.discordapp.com | 403 |
| www.roblox.com | 200 |
| auth.roblox.com | 404 |
| assetdelivery.roblox.com | 404 |

403/404 responses establish TLS/HTTP reachability, not successful sign-in, voice chat or joining a game.

## Automated checks

The Python suite covers DNS UDP/TCP forwarding, DoH fallback, original DNS restoration, preserving external DNS changes, private backups, restrictive-umask migration, engine integrity, stale heartbeats, peer-UID authorization and a detached supervisor that survives its launcher and stops over IPC. It does not alter real DNS/routes or require root.

Swift tests cover authorization polling, duplicate-start prevention, connected/stopping controls, persistent cancellation errors, legacy sessions, stale/dead supervisors and English/Turkish translations. App signatures, bundle metadata and icon packaging are checked during build.

Other providers and Discord voice/Roblox game sessions have not been independently verified.
