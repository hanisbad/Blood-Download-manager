# BloodBridge in Blood Download Manager

The [upstream library](https://github.com/hanisbad/BloodBridge) supplies the MIT-licensed native messaging code. See `notices/BloodBridge.txt`. BloodDM builds offline from the checked-in workspace and browser scripts.

The Blood package includes the SDK's message, compact, wire, platform, store and receipts modules. Standard streams go through `std.sys.Stdio` on Windows and Linux. The wire adapter keeps BloodDM's 64 KiB request cap, recognizes the existing Firefox installer manifest (`firefox-host.json`) and exposes the first frame, session dispatch and reply writer so older extensions can still use the same executable. BloodDM handles queue persistence and acknowledgement in `src/bridge.blood`.

Linux data folders created by the library use mode 0700. Manifest registration refuses symbolic links and foreign manifests and rolls back a partial batch.

To regenerate the two classic scripts, extract the upstream SDK ZIP and run the following from the BloodDM root. The generator checks the client source hash before wrapping it with `adapter.js`.

```powershell
node vendor/bloodbridge/bundle.mjs path/to/bloodbridge-client-0.8.0.tgz
node --test tests/extensions.cjs
```

The popup and worker each create ports on demand. The worker can negotiate while the browser pauses an eligible download and looks up its icon. Only the final eligibility check permits dispatch. Up to four hosts handle overlapping requests. The next available host takes the oldest unsent request, even while a new host starts. Each idle connection closes after 15 seconds. Only an unsupported session can trigger a legacy request. No operation is retried after posting.
