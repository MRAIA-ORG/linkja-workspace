# Add hash file format v2 as a format that each site turns on

linkja gets a second hash file format, v2. Format v1 stays the default, and it stays byte-identical ([ADR 0001](0001-keep-hash-file-v1-byte-identical.md)). The exact bytes, SQL, run config and test vectors are in the [format v2 specification](../hash-file-v2-spec.md).

## Why v1 is not enough

- Each row of a v1 hash file has exactly 11 hash values. New hash rules need a row whose length the header gives.
- Nothing in a v1 file shows that a byte changed after the site wrote it (#163).
- Two positions can get the same mask (#21).
- The header stores character counts where it needs byte counts (ADR 0001, #259).
- The header does not say which hash rule set made the hash values (#154).

## Decision

### A site turns v2 on

A site gets v2 only when it sets `output.format=v2` in the run config, or passes `--outputFormat v2`. The default is v1. A site that changes nothing sends the same bytes as before.

### The aggregator stores hash values by hash rule name

The header names each hash rule. linkja-matching stores each v2 hash value in the SQLite table `V2PatientHashes`, as a row of patient, hash rule name and value. The v2 path does not find a hash value by its position. A new hash rule needs no new table column.

### The header records the hash rule set

A v2 header carries `rule_set_version`, `tool_version` and `settings_digest`. One matching run takes only v2 files that agree on the rule-set version, the settings digest and the library signature (#154).

### Rows and header are authenticated

Each row and the finished header are protected with AES-256-GCM, under a key derived from the session key. A final footer record protects the row count. A reader publishes no row until every check passes (#163).

### The mask separates row and slot

v2 adds new functions to linkja-crypto: `hash_supplemental_data_v2`, `createSecureHashV2` and `revertSecureHashV2`. They write the length of each input before the input. So each pair of row number and slot number has its own mask input. The v1 functions do not change.

### Text lengths are byte counts

All v2 header text is UTF-8. Each length prefix is the UTF-8 byte count. The character set of the computer never changes the bytes (#259, ADR 0001).

## Compatibility with format v1

- A site that sends v1 stays valid. No site must run hashing again.
- linkja-matching reads `format_version` in the header and picks the v1 or the v2 reader.
- The v1 header reader in linkja-core rejects a format version other than 1. An aggregator on that reader cannot read a v2 file by mistake.
- This record does not let v1 and v2 files join in one matching run. ADR 0003 decides that.
- `docs/roadmap.md` releases v2 only after step 5 (site keys, #92). So no site holds a v2 file without site keys.

## Impact of the v1 mask fault (#21)

The v1 mask is SHA-256 of the session key, the row number and the slot number, joined with no separator. In a file with 11 or more rows, row 1 slot 11 and row 11 slot 1 get the same mask. More pairs follow in longer files: row `r` slot 11 and row `10r + 1` slot 1, e.g. row 2 slot 11 and row 21 slot 1.

A pair leaks when row `r` has a value in slot 11, which needs an SSN. A reader of the hash file without the session key can XOR the two stored values. The masks cancel, and the reader learns the XOR of two values that carry the library secret. The XOR alone does not give either value or a patient detail.

## Consequences

- linkja-crypto, linkja-core, linkja-hashing and linkja-matching each need a change. Each repository ships its own pull request.
- Row encryption also hides which slots are empty from a reader without the session key.
- The v2 checks find a change to a file. They do not prove which site made it. A person with the aggregator public key can make a new file that passes them.
- linkja keeps two writers and two readers for as long as sites send v1.
- The code changes must keep the v1 bytes the same. ADR 0001 requires a test that proves it (#14).

## Considered options

- v2 on by default before #92: every site gets the checks at once. Sites would then hold v2 files without site keys, which the roadmap rules out.
- Fixed SQLite columns for v2, as `hash1` to `hash10` today: less new code. Each new hash rule would need a new column and new match code, which blocks #90 and #91.
- A checksum in a side file only: finds damage in transfer and keeps one format. A person who changes the hash file can write a new checksum, and the side file can be lost.
- Only a separator in the mask input: a smaller change. It is safe only while the separator never occurs in an input. A length prefix needs no such rule.

## Site keys take ADR 0003

The site-key record for #92, with the way v1 sites and v2 sites work together, takes number 0003. `docs/roadmap.md` and #92 still call it ADR 0002. The roadmap changes after #139 merges.
