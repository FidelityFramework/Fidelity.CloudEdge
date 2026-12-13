# Fidelity.CloudEdge

Pure-NTU Clef Cloudflare Management library (Layer 0–1).

All legacy F#/.NET/Hawaii/Glutinum/Fable bindings have been retired and pruned. `Fidelity.CloudEdge` is built natively with `clef` (0.5.0+ self-hosted) and consumes Farscape-generated OpenAPI `.opcat` catalogs and `<Name>.Ops.clef` projections directly over `Fidelity.Platform`'s pure-Clef HTTP/1.1 + `TlsTransport` stack.

## Packages

- `clef/Fidelity.CloudEdge.Contracts.fidproj` — Pure Zone A error/exit-class contract (`0..7`), event stream types, closed auth-realm model (`ApiToken | PagesUploadJwt | WorkersAssetsJwt | R2SigV4`), pre-wire realm validator, and secret redactor.
- `clef/Fidelity.CloudEdge.Management.fidproj` — Layer 0–1 native Cloudflare Management core:
  - Farscape-generated `PosixSys.clef` (`getenv`, `lstat`/`fstat`, `fopen`/`fileno`/`pread`/`fclose`, `clock_gettime`, `nanosleep`) — zero C shims, zero variadic calls, zero multi-element `fread`.
  - Farscape-generated `Cloudflare.Ops.clef` lenient schema-verified projections bound to `cloudflare@2a1696ffbe`.
  - `CloudEdgeCreds.clef` — credential loader (`--token-env` -> `CLOUDFLARE_API_TOKEN` -> `~/.config/clef-cloud/credentials` with `lstat`+`fstat` `(st_dev, st_ino)` identity verification and strict `07777 == 0600` regular-file mode check).
  - `CloudEdgeSigV4.clef` — pure-Clef HMAC-SHA256 / AWS SigV4 request signing (with canonical sorted query string) and R2 content MD5 via `Fidelity.Cryptography.Hash.Md5`.
  - `CloudEdgeEnvelope.clef` — fail-closed `api-response-common` (`ENV_CLOUDFLARE`) envelope classifier and `result_info` parser.
  - `CloudEdgeRetry.clef` — `429` `Retry-After` (delta-seconds + all 3 RFC 9110 HTTP-date formats) + jittered exponential backoff (cap 30 s, max 5 attempts) + strict idempotent-only `502`/`503`/`504`/reset retry (unconditionally excluding D1 `/query`).
  - `CloudEdgeCatalog.clef` — random-access `pread(2)` `<5 ms` cold-open validated `.opcat` loader, streaming `OPCAT_SHA256` verifier, Okapi BM25 (`k1=1.2, b=0.75`) ranked search (`searchOps`), and fail-closed operation/parameter introspection.
  - `CloudEdgeExecutor.clef` — event-streaming operation executor over injected `HttpSendFn` (zero `Console.writeln`), pre-wire realm and `x-forge-require-confirmation` guards, flat-flag vs `--body`/`--set` request assembly, and `Page`/`Cursor` pagination with repeated-cursor fail-closed abort.
- `clef/Fidelity.CloudEdge.Tests.fidproj` — Pure-Clef discriminating control suite (unit + real loopback TLS fault server).

## License

Dual-licensed under Apache-2.0 (`LICENSE-APACHE`) and MIT (`LICENSE-MIT`).
