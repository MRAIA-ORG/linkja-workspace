# Hash file format v2 specification

This document defines the bytes of hash file format v2, and the SQL and run config that go with it. [ADR 0002](adr/0002-hash-file-v2-format.md) records why. Format v1 stays byte-identical ([ADR 0001](adr/0001-keep-hash-file-v1-byte-identical.md)). Terms follow [GLOSSARY.md](../GLOSSARY.md). "Must" marks a rule that a writer or a reader has to keep.

## 1. Conventions

- All multi-byte integers are big-endian. `int32` is 4 bytes. `int64` and `uint64` are 8 bytes.
- `uint32_be(n)` and `uint64_be(n)` are the big-endian bytes of `n`.
- All header and envelope text is UTF-8 (`StandardCharsets.UTF_8`).
- Every string has an `int32` length prefix that holds its UTF-8 byte count.
- The default character set of the computer and Java character counts never change an offset or a byte.
- `\n` is the byte `0x0A`. `\x00` is the byte `0x00`. `||` joins byte strings.
- A reader must throw `LinkjaException` when a file breaks a rule in this document.

## 2. File layout

```text
header          HEADER_BYTES
envelope        ENVELOPE_BYTES (582 bytes)
row record 1    64 * num_hash_columns + 16 bytes
...
row record N    N = num_hash_rows
footer record   24 bytes
end of file
```

## 3. Header (`HEADER_BYTES`)

| Order | Field | Type and size | Rules and bounds |
|---:|---|---|---|
| 1 | `HEADER_START` | 30 bytes ASCII | Exact bytes `"-----BEGIN LINKJA HEADER-----\n"` |
| 2 | `format_version` | `int32` + `\n` (5 bytes) | Exact value `2`, then `0x0A` |
| 3 | `site_id` | `int32` length + bytes | `1 <= length <= 1024`. See the forbidden characters below |
| 4 | `project_id` | `int32` length + bytes | `1 <= length <= 1024`. See the forbidden characters below |
| 5 | `rule_set_version` | `int32` length + bytes | `1 <= length <= 64`. Semantic version of the hash rule set |
| 6 | `tool_version` | `int32` length + bytes | `1 <= length <= 64`. Hashing tool version, e.g. `linkja-hashing/2.0.0` |
| 7 | `settings_digest` | 32 raw bytes | See section 8 |
| 8 | `num_hash_columns` | `int32` | `1 <= num_hash_columns <= 256` |
| 9 | `rule_names[0..k-1]` | `k` times: `int32` length + bytes | `k = num_hash_columns`. See the name rules below |
| 10 | `num_hash_rows` | `int64` + `\n` (9 bytes) | `0 <= num_hash_rows <= 4294967295` (`2^32 - 1`) |
| 11 | `session_key_size` | `int32` | Exact value `32` |
| 12 | `crypto_signature_size` | `int32` | `1 <= size <= 214`, the RSA-2048 OAEP plaintext limit |
| 13 | `aead_base_nonce` | 12 raw bytes | Fresh random 96-bit value from `generateIV(12)` |
| 14 | `crypto_delim` | 1 byte | `0x0A` |
| 15 | `HEADER_END` | 28 bytes ASCII | Exact bytes `"-----END LINKJA HEADER-----\n"` |

Forbidden characters in `site_id` and `project_id`: comma, vertical bar `|`, double quote, `\r`, `\n` and `\x00`.

The header is at most 65536 bytes in total. A reader must reject a length above its bound before it reserves memory for the field (#259).

### Rows and slots

Each row has one slot per hash rule. `rule_names` is indexed from 0, and slot numbers start at 1. So `rule_names[i]` names slot `i + 1`.

- `rule_names[0]` must be `PIDHASH`. It is slot 1.
- Each name has 1 to 128 bytes and matches `^[A-Za-z][A-Za-z0-9_.-]{0,127}$`.
- Names must be unique without regard to letter case.

### Position of the row count

A writer puts `0` in `num_hash_rows` when it opens the file. It writes the final count at `numHashRowsPosition` when it closes the file.

```text
numHashRowsPosition =
  30 + 4 + 1
  + (4 + byte_len(site_id))
  + (4 + byte_len(project_id))
  + (4 + byte_len(rule_set_version))
  + (4 + byte_len(tool_version))
  + 32
  + 4
  + sum_{i=0..k-1}(4 + byte_len(rule_names[i]))
```

Every term is a byte count.

## 4. Envelope (`ENVELOPE_BYTES`, 582 bytes)

| Order | Field | Type and size | Rules |
|---:|---|---|---|
| 1 | `ENVELOPE_START` | 32 bytes ASCII | Exact bytes `"-----BEGIN LINKJA ENVELOPE-----\n"` |
| 2 | `enc_session_key` | `int32` (`256`) + 256 bytes | RSA-2048 OAEP ciphertext of the 32-byte random `session_key` |
| 3 | `enc_crypto_sig` | `int32` (`256`) + 256 bytes | RSA-2048 OAEP ciphertext of `UTF8(crypto_signature)` |
| 4 | `ENVELOPE_END` | 30 bytes ASCII | Exact bytes `"-----END LINKJA ENVELOPE-----\n"` |

The RSA key is the aggregator key. `crypto_signature` is the library signature. After decryption, the session key must have `session_key_size` bytes. The library signature must have `crypto_signature_size` bytes.

## 5. Keys and nonces

The session key is 32 random bytes, new for each file. Derive two 32-byte keys from it:

```text
mask_key = SHA-256("linkja-v2-mask-key\x00" || session_key)
aead_key = SHA-256("linkja-v2-aead-key\x00" || session_key)
```

Each AES-256-GCM record has an index `idx` (`uint64`). Index `0` is the footer record. Indexes `1..num_hash_rows` are the row records. The 12-byte nonce of record `idx` is:

```text
nonce[0..3]  = aead_base_nonce[0..3]
nonce[4..11] = aead_base_nonce[4..11] XOR uint64_be(idx)
```

Each index is used once per file, so no two AES-256-GCM calls under one `aead_key` share a nonce.

## 6. Mask v2 (#21)

linkja-crypto adds `hash_supplemental_data_v2`, `createSecureHashV2` and `revertSecureHashV2`. The v1 functions `hash_supplemental_data`, `createSecureHash` and `revertSecureHash` must not change, so v1 files stay readable.

```text
supplemental_v2 = SHA-256(
  "linkja-mask-v2\x00"
  || uint32_be(len(mask_key)) || mask_key
  || uint32_be(len(row_id_ascii)) || row_id_ascii
  || uint32_be(len(slot_id_ascii)) || slot_id_ascii
)
```

- `row_id_ascii` is the row number in decimal, from `"1"`.
- `slot_id_ascii` is the slot number in decimal, from `"1"` to `num_hash_columns`.

`createSecureHashV2` returns `SHA-256(LINKJA_SECRET || UTF8(plain_value)) XOR supplemental_v2` as 64 uppercase ASCII hex characters. `LINKJA_SECRET` is the library secret. `revertSecureHashV2` applies the same XOR to remove the mask. The length prefixes give each pair of row number and slot number its own input. So row 1 slot 11 and row 11 slot 1 get different masks.

## 7. Row records and footer (#163)

Both digests cover the whole header and the whole envelope:

```text
header_zero_digest  = SHA-256(HEADER_BYTES_WITH_ZERO_ROWS  || ENVELOPE_BYTES)
header_final_digest = SHA-256(HEADER_BYTES_WITH_FINAL_ROWS || ENVELOPE_BYTES)
```

`HEADER_BYTES_WITH_ZERO_ROWS` is the header with `0` in `num_hash_rows`.

### Row records

For each row `r = 1 .. num_hash_rows`:

1. Assemble `row_plaintext` of exactly `64 * num_hash_columns` bytes, slot 1 first.
2. Put in each slot with a value the 64 uppercase ASCII hex bytes from `createSecureHashV2`.
3. Put in each empty slot 64 bytes of `0x00`. Slot 1 (`PIDHASH`) must not be empty.
4. Set `row_aad = header_zero_digest || 0x01 || uint64_be(r)` (41 bytes).
5. Encrypt with AES-256-GCM, `aead_key`, `nonce(r)` and `row_aad`.
6. Write `row_ciphertext` (`64 * num_hash_columns` bytes), then `row_tag` (16 bytes).

### Footer record

Write the footer after the last row, also when `num_hash_rows` is `0`. Then write the final count at `numHashRowsPosition`.

1. Set `footer_plaintext = uint64_be(num_hash_rows)` (8 bytes).
2. Set `footer_aad = header_final_digest || 0x02 || uint64_be(0)` (41 bytes).
3. Encrypt with AES-256-GCM, `aead_key`, `nonce(0)` and `footer_aad`.
4. Write `footer_ciphertext` (8 bytes), then `footer_tag` (16 bytes).

Each AES-256-GCM call has at least 8 bytes of plaintext and 41 bytes of additional data. `aes_gcm_encrypt` and `aes_gcm_decrypt` in linkja-crypto require both to be non-empty.

### Reader checks

A reader must do all of these:

1. Check each header and envelope rule in sections 3 and 4.
2. Verify every row tag, and check that each slot has one of the two forms above.
3. Verify the footer tag, and check that `footer_plaintext == num_hash_rows`.
4. Check that the file ends right after the footer, with no more bytes.
5. Commit or publish rows only after checks 1 to 4 pass.

A 1-bit change to the header, the envelope, a row record or the footer makes the read fail with `LinkjaException`. The reader then publishes no row of that file.

These checks do not show who made a file. Anyone with the aggregator public key can make a new one.

## 8. Rule-set version and settings digest (#154)

`settings_digest` is SHA-256 over a UTF-8 manifest. The manifest has these parts, in this order:

```text
run_normalization=<true|false>\n
rule_set_version=<rule_set_version>\n
rules=<rule_names joined with "," in slot order>\n
file=<path>:<byte_len>\n<raw file bytes>\n
```

`run_normalization` is the value of `runNormalizationStep` in linkja-hashing. The last line repeats for each active hash rule file and list file, sorted by normalized path:

- `configuration/field-ids.csv`
- `configuration/generic-names.csv`
- `configuration/prefixes.txt`
- `configuration/suffixes.txt`
- each list file that step 3 (#90) adds

In one linkja-matching run, all v2 files must have the same `rule_set_version`, `settings_digest` and library signature. If one differs, linkja-matching must stop before matching and write no output. The error message groups the file names that disagree. It must not print a library signature.

## 9. SQLite schema (linkja-matching)

linkja-matching stores v2 files in these tables. It does not use `hashNIdx` positions on the v2 path.

```sql
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS V2RunMetadata (
  project_id TEXT PRIMARY KEY,
  rule_set_version TEXT NOT NULL,
  settings_digest_hex TEXT NOT NULL CHECK (length(settings_digest_hex) = 64),
  crypto_signature_sha256 TEXT NOT NULL CHECK (length(crypto_signature_sha256) = 64)
);

CREATE TABLE IF NOT EXISTS V2Patients (
  patient_id INTEGER PRIMARY KEY AUTOINCREMENT,
  global_id INTEGER NOT NULL DEFAULT 0,
  site_id TEXT NOT NULL,
  project_id TEXT NOT NULL,
  pidhash TEXT NOT NULL CHECK (length(pidhash) = 64),
  rule_set_version TEXT NOT NULL,
  included INTEGER NOT NULL DEFAULT 1 CHECK (included IN (0, 1))
);

CREATE TABLE IF NOT EXISTS V2PatientHashes (
  patient_id INTEGER NOT NULL,
  rule_name TEXT NOT NULL,
  hash_value TEXT NOT NULL CHECK (length(hash_value) = 64),
  PRIMARY KEY (patient_id, rule_name),
  FOREIGN KEY (patient_id) REFERENCES V2Patients(patient_id) ON DELETE CASCADE
) WITHOUT ROWID;

CREATE INDEX IF NOT EXISTS idx_v2_patients_pid
  ON V2Patients (pidhash, site_id, project_id, patient_id);

CREATE INDEX IF NOT EXISTS idx_v2_hashes_rule_value
  ON V2PatientHashes (rule_name, hash_value, patient_id);

CREATE INDEX IF NOT EXISTS idx_v2_hashes_value_rule
  ON V2PatientHashes (hash_value, rule_name, patient_id);

CREATE VIEW IF NOT EXISTS v2_report1 AS
  SELECT site_id AS siteId, project_id AS projectId, pidhash, global_id AS globalId
  FROM V2Patients
  WHERE included = 1;
```

- `PIDHASH` is stored in `V2Patients.pidhash` and never in `V2PatientHashes`.
- An empty slot has no row in `V2PatientHashes`.
- `PRAGMA foreign_keys` applies to one connection, so each connection must run it.
- The two `idx_v2_hashes_*` indexes serve joins on one hash rule and joins across two hash rules. v1 match rules 4 to 7, 9 and 10 compare across two. The indexes also serve majority counts (#91).

linkja-matching sets `included` as follows. The first item keeps the v1 behavior of `InputFileLoader.java`.

- When the header has `fnamelnamedob` and `lnamefnamedob`, and a row has both empty, `included = 0`.
- Otherwise `included = 1` when the row has at least one hash value other than `PIDHASH`.
- Otherwise `included = 0`.

## 10. Run config and command line (linkja-hashing)

- Run config key: `output.format`, added to `RUN_CONFIG_KEYS` in `Runner.java`.
- Command-line flag: `--outputFormat <v1|v2>`. It wins over `output.format` in the `--config` file.
- Values: `v1` and `v2`. Spaces around the value and letter case do not count. The stored form is lowercase.
- Default when missing or blank: `v1`. v2 stays off by default until #92 is done.
- Any other value: linkja-hashing must stop before it creates any file, and exit with code 1. It prints one `ERROR - ` line that names `output.format`, `v1` and `v2`.
- The hash file name stays `hashes_<siteId>_<projectId>_<timestamp>.enc` for both formats. linkja-matching picks the reader from `format_version` in the header.

## 11. Decrypted CSV export (linkja-matching)

With `--decrypt`, line 1 of the CSV file for a v2 hash file is `siteid,projectid,pidhash`, then each rule name except `PIDHASH`, in header order. The v2 load step finds each column by its rule name, never by a fixed position.

## 12. Test vectors

All inputs are invented.

### Keys

```text
session_key = 000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f
mask_key    = b14aa546726063b6ff4e155e653faa59ab10554e4dcff9f171b4d296fa7b80b8
aead_key    = 25db4ee95f2e85db792c465aeefad985f3efabe2ed2aae73d4423b7605d0284e
```

### Mask separation

The v1 mask input is `session_key || row_id || slot_id`. The v2 values use the `mask_key` above.

```text
v1 (row "1", slot "11") = 518113f21f352c62978337e9c6ed3cd536997fe5e6fba110c6e82810ba295085
v1 (row "11", slot "1") = 518113f21f352c62978337e9c6ed3cd536997fe5e6fba110c6e82810ba295085
v2 (row "1", slot "11") = d900f6d9a2853c0be5bbe57eef99b63fe8cc1c05385538219b9d05657bc3ef67
v2 (row "11", slot "1") = ee23908324b6fcda7691804303e64ca88492b2cc91858cc5c6dbf7dfc23b3baa
```

### Nonces

```text
aead_base_nonce  = a0a1a2a3a4a5a6a7a8a9aaab
nonce(0), footer = a0a1a2a3a4a5a6a7a8a9aaab
nonce(1), row 1  = a0a1a2a3a4a5a6a7a8a9aaaa
nonce(2), row 2  = a0a1a2a3a4a5a6a7a8a9aaa9
```

### Header offset with non-ASCII text (ADR 0001, #259)

| Field | Value | UTF-8 bytes |
|---|---|---:|
| `site_id` | `Hôpital-01` (10 characters) | 11 |
| `project_id` | `Proj-α` (6 characters) | 7 |
| `rule_set_version` | `2.0.0` | 5 |
| `tool_version` | `linkja-hashing/2.0.0` | 20 |
| `rule_names` | `PIDHASH`, `fnamelnamedob`, `fname_zip5` | 7, 13, 10 |

`numHashRowsPosition` is `172`.

## 13. Work by repository

Each repository ships in its own pull request. Issue #89 stays open until these pull requests meet its code acceptance boxes.

| Repository | Work | Waits for |
|---|---|---|
| linkja-crypto | The three v2 functions in section 6. Raise the library version | None |
| linkja-core | v2 header, envelope, row and footer code. Add the v2 calls and AES-256-GCM decryption to `Crypto`. Raise `linkja.crypto.version` | linkja-crypto, #14 |
| linkja-hashing | `output.format`, `rule_set_version`, `tool_version` and `settings_digest`. Write v2 through linkja-core | linkja-core, #15 |
| linkja-matching | Reader choice, run checks, SQLite tables and CSV export | linkja-core, #16 |

## 14. Not defined here

- How the header values of sections 8 and 9 reach the load step. The CSV file of section 11 does not carry them. The linkja-matching pull request must define it.
- A matching run that has both v1 and v2 files, and site keys. ADR 0003 defines them (#92).
- New patient details and hash rules (#90), the majority match rule (#91), and output for a recipient (#93).
