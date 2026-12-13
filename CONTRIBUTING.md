# Contributing to Fidelity.CloudEdge

`Fidelity.CloudEdge` is a pure-NTU Clef library (Layer 0–1 Cloudflare Management core). All legacy F#/.NET/Fable/Hawaii/Glutinum bindings have been retired and pruned.

## Prerequisites

- Native self-hosted `clef` compiler (`0.5.0-selfhost` or newer)
- `Farscape` CLI (for regenerating `clef/Generated/PosixSys.clef` from `clef/posix_sys.farscape.toml` or `clef/Generated/Cloudflare.Ops.clef` from a pinned OpenAPI manifest)
- Sibling Fidelity Framework primary checkouts (`Fidelity.Data`, `Farscape`, `Fidelity.Platform`, `Fidelity.Cryptography`) on `main`

## Repository Rules

1. **Pure Clef only.** Do not add `.fs`, `.fsproj`, `.sln`, `package.json`, `.NET`/BCL dependencies, `try`/`with` exceptions, raw pointers, or hand-written C shims.
2. **All work on `main`.** Do not create long-lived feature branches or scratch clones.
3. **Zero `Console.*` in library modules.** Library code under `clef/CloudEdge*.clef` emits typed `CloudEdgeEvent` values over injected callbacks; stdout/stderr rendering belongs in `ClefCloudCLI`.
4. **Farscape-generated FFI only.** Any POSIX symbol addition goes through `clef/posix_sys.farscape.toml` and `Farscape generate` (non-variadic symbols only, byte-bounded `pread` buffers).

## Building & Testing

Run builds and tests under a Bozzetto lease on the primary checkout:

```bash
clef build clef/Fidelity.CloudEdge.Contracts.fidproj
clef build clef/Fidelity.CloudEdge.Management.fidproj
clef build clef/Fidelity.CloudEdge.Tests.fidproj
python3 clef/loopback_tls_harness.py clef/build/Fidelity.CloudEdge.Tests <path-to-cloudflare.opcat>
```

## Governance

Project decisions, Architectural Decision Ledger (ADL) rulings, and Working Agreements live on the Forgejo wikis and issues. Every merged increment passes independent blind audit (`AUDITED-CLOSURE`).
