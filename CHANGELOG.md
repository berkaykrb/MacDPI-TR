# Changelog

[English](CHANGELOG.md) · [Türkçe](CHANGELOG.tr.md)

## 1.4.0

- Added a saved, opt-in automatic reconnect checkbox in English and Turkish.
- Reconnects established sessions after engine exits, network changes and repeated DNS-path failures, in the background without repeated authorization.
- Added bounded retry backoff, attempt/countdown status and live setting changes over the owner-verified local socket.
- Manual Stop, disabling during backoff and cleanup/configuration failures cannot trigger unwanted reconnects.

## 1.3.0

- English is the default UI language; Turkish is available from a saved in-app language menu.
- Localized connection states, controls, authorization/recovery messages and access diagnostics.
- English and Turkish README, release notes, validation notes and compatibility issue forms.

## 1.2.0

- Added a custom macOS app icon and standard Finder/Dock ICNS sizes.
- Removed provider-specific profile names and documented tested versus untested providers.
- Successful status messages use neutral styling.

## 1.1.0

- Fixed a restrictive root umask hiding status from the ordinary UI.
- Replaced Terminal windows with macOS authorization and a detached supervisor.
- Added startup/stop states, cancellation/error handling, heartbeat checks and UID-verified local control.
- Moved diagnostics/logs into application windows and added build/test scripts and licenses.
