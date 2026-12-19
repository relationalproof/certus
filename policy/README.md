# Network policy

The [policy library](src/lib.rt) implements a pure decision function for each connection in Rattle with `#![total]`. Inputs include the scheme, port, whether the request chain has used HTTPS, the number of redirects followed, and the current array of resolved addresses. Every check must pass.

- Allow HTTP on port 80 or HTTPS on port 443. Once a chain uses HTTPS, require HTTPS on port 443 for all subsequent requests.
- Start at hop 0 and follow at most five redirects.
- Require at least one address. Every address must satisfy the family and prefix rules below. A single disallowed address rejects the entire request.

## Proofs and assumptions

The [AnTT specification](specs/Lib.antt) defines the integer intervals and full decision predicate. Rattle checks each function's return value against that specification. [Loop invariants](proofs/Invariants.antt) relate the remaining address checks to the original array. [Two theorems](proofs/Lib.antt) establish additional properties.

| Theorem | Verified property |
| --- | --- |
| `no_downgrade` | If the chain has used HTTPS, approval implies HTTPS on port 443 and at most five redirects. |
| `every_address` | If the entire array passes `all`, the address at every valid index passes `address`. |

These properties assume correct inputs. The proofs exclude [text protocol parsing](../gate/src/main.rt) and the [worker's](../transport/worker.py) URL normalization, DNS, address conversion, redirect tracking, sockets, and TLS. Host routing can still direct an allowed IP to an internal service. Restrict outbound connections separately. This prototype alone cannot prevent all server-side request forgery (SSRF). See the [OWASP SSRF Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html).

## Address ranges

This prototype uses a fixed, conservative list. It does not automatically track the IANA special-purpose registries for [IPv4](https://www.iana.org/assignments/iana-ipv4-special-registry/iana-ipv4-special-registry.xhtml) and [IPv6](https://www.iana.org/assignments/iana-ipv6-special-registry/iana-ipv6-special-registry.xhtml).

IPv4 excludes the following ranges.

```text
0.0.0.0/8       10.0.0.0/8       100.64.0.0/10    127.0.0.0/8
168.63.129.16/32 169.254.0.0/16   172.16.0.0/12    192.0.0.0/24
192.0.2.0/24    192.31.196.0/24  192.52.193.0/24  192.88.99.0/24
192.168.0.0/16  192.175.48.0/24  198.18.0.0/15    198.51.100.0/24
203.0.113.0/24  224.0.0.0/4      240.0.0.0/4
```

IPv6 accepts only `2000::/3` and excludes `2001::/23`, `2001:db8::/32`, `2002::/16`, `2620:4f::/32`, and `3fff::/20`. All current IPv6 rules examine at most the first 32 bits. Longer prefixes would require changes to the wire format, types, and specification.

## Standalone checks

Run `./build.sh` from the repository root. These offline examples print `allow` for 8.8.8.8 and `deny` for 127.0.0.1 without making network requests.

```sh
echo '2 443 0 0 4 134744072' | bazel-bin/gate/certus_policy
echo '2 443 0 0 4 2130706433' | bazel-bin/gate/certus_policy
```

Supply decimal fields in the form `scheme port secure hops [family word]...`. Encode HTTP as 1 and HTTPS as 2. The `secure` flag is 0 or 1. For family 4, pass the full IPv4 address. For family 6, pass the high 32 bits of the IPv6 address. Convert network-order bytes to an unsigned integer in both cases. The worker requires exit code 0 and stdout of exactly `allow\n`.

[Offline tests](../tests/test_transport.py) independently check interval endpoints and adjacent addresses using Python CIDR calculations. [Mutation tests](../tests/mutations.py) alter the downgrade check, redirect limit, IPv4 loopback rule, IPv6 lower bound, and array predicate. The verifier must reject each build.
