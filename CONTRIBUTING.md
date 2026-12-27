# Contributing to MRAIA linkja

These rules hold for every repo in the MRAIA linkja suite. Each code repo links here.
Words follow [GLOSSARY.md](GLOSSARY.md): say "salt", "hash value" and "hash file". Never say "token" in new text.

Every command below was run on macOS with Homebrew, unless it is marked **release time, not run here**.

## The repos

| Kind | Repos | Branches |
|---|---|---|
| Code | linkja-core, linkja-crypto, linkja-hashing, linkja-matching, linkja-salt-engine | `develop` and `master` |
| Support | linkja-mvn-repo, linkja-docker, linkja-test-data, SQL-hashing (legacy) | `master` |
| Workspace | linkja-workspace (this repo) | `master` |

linkja-core and linkja-crypto are libraries. linkja-hashing, linkja-matching and linkja-salt-engine are programs that use them.

## Setup

### Tools

You need Java 25, Maven, CMake, OpenSSL 3 and cmocka (the C unit test library).

Install them with Homebrew (**not run here**: the tools were already installed on the test machine):

```sh
brew install openjdk@25 maven cmake openssl@3 cmocka
```

Check what you have:

```sh
brew list --versions openjdk@25 maven cmake openssl@3 cmocka
```

Every Maven command needs Java 25. Maven uses the newest JDK it finds, and on a Mac with a newer Homebrew `openjdk`, that is not Java 25.
Set `JAVA_HOME` to your Java 25 install in every shell where you build. With Homebrew:

```sh
export JAVA_HOME="$(brew --prefix openjdk@25)"
mvn -v
```

`mvn -v` must show `Java version: 25`.

### Get all the repos

Make one parent folder. Clone this repo into it, then run the clone script:

```sh
mkdir linkja && cd linkja
git clone https://github.com/MRAIA-ORG/linkja-workspace.git
linkja-workspace/scripts/clone-all.sh
```

The script puts all 10 repos side by side in the parent folder. It checks out `develop` in each repo that has one.
You can give another parent folder as the first argument.

Run the same script again at any time to update. For each repo it:

- fetches, then fast-forwards the current branch to its upstream,
- skips the repo and says so if it has local changes (staged, unstaged or untracked files),
- fetches only, and says so, if the branch has local commits or no upstream.

The repo list is in `scripts/repos.txt`. To check the script itself, run the command below. It makes local mirrors of the GitHub repos in a new temp folder and clones from them. It deletes the folder when it stops. Give a new, empty folder as the argument to keep it.

```sh
linkja-workspace/scripts/test-clone-all.sh
```

`scripts/test-clone-all-reject-old-org.sh` runs `test-clone-all.sh` offline with the old `linkja` organization as default and local stand-in repos. It passes only when `test-clone-all.sh` stops with `cannot mirror linkja-workspace`.

The `linux` job in `.github/workflows/ci.yml` runs both clone tests on each push and pull request to `master`. To review a change to these scripts, read the result of that job.

A check that cannot fail is worth nothing. The mutation gate that proved this by script is retired, so round 1 of a review still asks, for each self-check, whether it can fail.

### Golden test of hashing

`scripts/test-golden-hashing.sh` hashes the linkja-test-data patients with the sample salt file and the published test secret. It decrypts the hash file with linkja-matching. Then it compares the decrypted CSV, the plain header fields of the hash file, the crosswalk file and the rejected rows file with the files in `tests/golden-hashing/`. It assembles the committed `HEAD` of linkja-crypto, linkja-hashing and linkja-matching from the parent folder. The `golden-hashing` job in `.github/workflows/ci.yml` runs it on the `develop` branch of each program. To run it on macOS:

```sh
OPENSSL_ROOT_DIR="$(brew --prefix openssl@3)" linkja-workspace/scripts/test-golden-hashing.sh
```

`scripts/test-golden-hashing-guards.sh` runs negative and boundary cases for the `batchSize` check and for the three checks of the number of output files. It runs in the `golden-hashing` job before the golden test.

To change the hash values on purpose, run the same command with `GOLDEN_UPDATE=1` in front. The owner must agree to the change first.

### Golden test of matching

`scripts/test-golden-matching.sh` runs linkja-matching with all match rules on the fixed decrypted hash files of two sites in `tests/golden-matching/input/`. It builds only the committed `HEAD` of linkja-matching. The input came from the 1001 linkja-test-data patients. Site 001 has the first 600 patients and site 002 the last 600, so 199 patients are at both sites. Six rows of site 002 were edited, so that each of match rules 4, 5, 6, 7, 9 and 10 is the only link of one pair. Six more rows differ from their site 001 partner in some columns, so that a rule that reads the incorrect column changes its count. `tests/golden-matching/README.md` lists all of them. The script compares two files with the files in `tests/golden-matching/`:

- `report.txt`: the report of linkja-matching, i.e. the Global ID of each row.
- `rules.txt`: the match count of each match rule, from the console output of linkja-matching.

The report name holds the time of the run, so the script finds the report by the fixed start of its name. The script loads the two sites one after the other, so rows get their Global IDs in the same order on each file system. It takes the site ID from the file name, `hashes_<site ID>.csv`, and stops when a row has another ID in its `siteid` column. The `golden-matching` job in `.github/workflows/ci.yml` runs it on the `develop` branch of linkja-matching. To run it:

```sh
linkja-workspace/scripts/test-golden-matching.sh
```

`scripts/test-golden-matching-guards.sh` runs negative and good-input cases for the `siteid`, `GOLDEN_UPDATE` and report data-row checks in the `golden-matching` job before the golden test.

Both golden scripts use `scripts/golden-maven.sh` to retry Maven HTTP 503 download errors, and both guard suites test the retry cases.

To run it without some match rules, put the rules to keep in `GOLDEN_RULES`, e.g. `GOLDEN_RULES=0,1,2,3,5,6,7,8,9,10,11,12` to remove rule 4. Then `report.txt` must differ for rules 4, 5, 6, 7, 9 and 10. Rule 0 compares each hash column alone. So when one of rules 0, 1, 2, 3, 8, 11 and 12 is removed, the other rules still link the same pairs. For those seven rules, only `rules.txt` shows the missing rule.

To change the matching output on purpose, run the same command with `GOLDEN_UPDATE=1` in front. The owner must agree to the change first. The script stops when `GOLDEN_UPDATE=1` comes with `GOLDEN_RULES`, so the expected files always hold every rule.

### Merge order for a planned golden output change

The program PR fails while this repo holds the old expected files. The PR here fails while `develop` makes the old output. Merge in this order:

1. Get the owner's approval and an independent review of the program PR. Check that `linux` passes and each golden failure shows only the planned change.
2. An admin merges the program PR into `develop` with a bypass (**not run here**): `gh pr merge <number> --squash --admin`.
3. Immediately switch that program clone to `develop` and run `clone-all.sh`. Run each golden script that failed, with `GOLDEN_UPDATE=1`.
4. Open a PR here with the new expected files and get it reviewed. Merge it when both golden checks pass.

In a program repo, require golden checks on `develop` only. Never require them on `master`: the jobs skip there, and GitHub counts a skipped check as passed.

### Install the libraries

linkja-core needs the linkja-crypto jar in your local Maven repository (`~/.m2`). Install linkja-crypto first, then linkja-core:

```sh
cd linkja-crypto
mvn install
cd ../linkja-core
mvn install -DskipTests
```

Use `-DskipTests` in linkja-core, because its tests do not find the native linkja-crypto library by default (see Known gaps).

## Tickets

All tickets live in this repo. This includes tickets for code in the other repos.

Two issues are pinned:

- The tracker, [linkja-workspace#129](https://github.com/MRAIA-ORG/linkja-workspace/issues/129), shows how far all the work is. Its sub-issues are layers, one per part of the goal, e.g. `Layer: Hash file module`. Each layer's sub-issues are its tickets. Each layer shows a progress bar, which GitHub counts from its closed tickets.
- The lane in progress. A `lane` issue tells a session what to do next. Its body links to the tracker.

A tracker never holds P3 work (owner rule, 2026-12-08). No P3 issue is a sub-issue of the tracker or of anything under it, at any depth, and none is a row in a tracker or layer body. A P3 issue stays open with its `P3` label.

Do not give a `lane` issue a `slice:` label. `.github/tracker-layers.yml` lists `lane` as exempt, so `scripts/tracker_sync.py` leaves it out of layer moves, counts, and layer state.

Give each new ticket that is not P3 and is not a `lane` issue exactly one `slice:` label, e.g. `gh issue create --label slice:hash-file --title "<title>" --body-file <file>`. `.github/tracker-layers.yml` maps each label to its layer. When an issue is opened, labeled, unlabeled, closed or reopened, `.github/workflows/tracker.yml` runs `scripts/tracker_sync.py --sync --apply`. It moves each ticket under the layer of its label. A ticket whose direct parent has label `P3` stays with that parent. When a parent cannot be read on HTTP 404 or 410, the ticket stays in place with a warning. The job closes a layer when all its tickets are closed. The layer reopens when work in it reopens. A layer with no ticket that is not P3 stays open, and a closed one with no such ticket reopens. The job also unlinks P3 issues. It cuts a body row only when the row is a one-line entry for P3 work: a P3 reference, with at most the issue title and a status word. Any other list item, table row, or line that starts with a reference and names a P3 issue is left for a hand edit, and the job fails until someone makes it. It does not otherwise write the tracker body (`body: none`). No job starts on a body edit or a hand-made sub-issue link. To run it by hand: `python3 scripts/tracker_sync.py --sync --dry-run`, then with `--apply` in place of `--dry-run`.

`scripts/tracker_sync.py` and `scripts/tracker_p3.py` come from the upstream `goal-tracker` skill (with local changes). `scripts/tracker_progress.py` matches the upstream `goal-tracker` skill. `scripts/tracker_config.py` and `scripts/tracker_plan.py` are local splits from `tracker_sync.py`, and `scripts/tracker_p3_md.py` is a local split from `tracker_p3.py`. `scripts/tracker_test_helpers.py` holds shared offline test helpers. `scripts/tracker_p3_row_cases.py` holds extra offline row test cases that `scripts/test_tracker_p3_rows.py` imports and runs. Four tracker test scripts run in the CI job `linux`: `scripts/test_tracker_p3.py`, `scripts/test_tracker_p3_rows.py`, `scripts/test_tracker_sync_flags.py`, and `scripts/test_tracker_p3_parent.py`. The upstream sync test stays in the skill.

## Branches

Code repos have two long-lived branches:

- `develop` gets all work, by PR.
- `master` gets only releases. A release merges `develop` into `master` and gets a tag `vX.Y.Z`.
- `develop` is the default branch. So a PR into `develop` that says `Closes MRAIA-ORG/linkja-workspace#N` closes that ticket when it merges.

Support repos and this workspace repo have `master` only. Work goes into `master` by PR.

Branch protection is on for `develop` and `master` in the five code repos ([linkja-workspace#9](https://github.com/MRAIA-ORG/linkja-workspace/issues/9)).
A change needs a PR, and the CI check `linux` must pass. No approval is required.
An admin can bypass both rules and push directly. Use a PR anyway.
Check the settings of one repo:

```sh
gh api repos/MRAIA-ORG/linkja-core/branches/develop/protection --jq '{checks: .required_status_checks.contexts, admins_enforced: .enforce_admins.enabled}'
```

## Make a change

1. Make a short-lived branch from `develop` (or from `master` in a support repo). Name it `type/short-description`:

   ```sh
   git fetch origin
   git switch --no-track -c fix/short-name origin/develop
   ```

2. Commit with Conventional Commits (see below). One logical change per commit.
3. Push and open a PR into `develop` (**not run here**, it makes a real PR):

   ```sh
   git push -u origin fix/short-name
   gh pr create --base develop
   ```

4. Fill in the PR template. It asks for the change and its reason, the issue, the commands you ran, and the review.
5. In the five code repos and this workspace repo, the CI check `linux` must pass. Support repos have no CI.
6. Get a review from someone who did not write the change. The person who merges checks that this happened.
   Branch protection requires CI and no approvals, so this rule stays with people.
   Fix what the review finds and get the fix reviewed too.
7. Squash-merge.

## Commit messages

Use [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/): `type(scope): description`.
Types: `feat`, `fix`, `chore`, `docs`, `refactor`, `test`, `perf`. The body says why.

```
fix(hashing): reject a salt file with a short project salt

The minimum salt length was checked for the private salt only.
```

## Code style

Write new code in the style of the code around it. Do not reformat old code, in a PR of its own or as part of another change.
`.editorconfig` in this repo holds the settings below. Copy it into each repo.

### Java

- New code indents with 2 spaces and no tabs. Some older files use 4 spaces or tabs. Keep the style of the file you edit.
- The opening brace goes at the end of the line, for classes, methods and blocks.
- Most code writes `} else {` and `} catch (...) {` on one line. Some older code puts `else` and `catch` on a new line. Match the file.
- Put a space after `if`, `for` and `while`.
- Constants are `UPPER_SNAKE_CASE`. Classes are `UpperCamelCase`. Methods and fields are `lowerCamelCase`.
- Keep lines to 120 characters.

Older files that indent another way:

- linkja-crypto: `Library.java`, `AesResult.java` and `RsaResult.java` use 4 spaces.
- linkja-hashing: `Engine.java`, `EngineTest.java` and `DataHeaderMapTest.java` have some lines with tabs.
- linkja-matching: `BinaryFileBuffer.java` uses 4 spaces. `ExternalSort.java`, `GlobalMatchSqlite.java` and `GlobalMatchTasks.java` use tabs.

In linkja-matching, `ExternalSort.java`, `GlobalMatchTasks.java`, `BinaryFileBuffer.java`, `StringSizeEstimator.java` and `src/main/resources/GlobalMatchDDL-v2.txt` have CRLF line ends. `GlobalMatchSqlite.java` has LF line ends.
`GlobalMatchTasks.java` has trailing spaces. Line 72 of `GlobalMatchDDL-v2.txt` ends in a space. `BinaryFileBuffer.java` and `StringSizeEstimator.java` have no newline at the end of the file.
Keep them as they are. When you copy `.editorconfig` into linkja-matching, add these sections at the end, so that an editor does not rewrite those files:

```ini
[src/main/java/org/linkja/matching/{ExternalSort,GlobalMatchTasks}.java]
indent_style = tab
end_of_line = crlf

[src/main/java/org/linkja/matching/GlobalMatchTasks.java]
trim_trailing_whitespace = false

[src/main/java/org/linkja/matching/GlobalMatchSqlite.java]
indent_style = tab

[src/main/java/org/linkja/matching/{BinaryFileBuffer,StringSizeEstimator}.java]
end_of_line = crlf
insert_final_newline = false

[src/main/resources/GlobalMatchDDL-v2.txt]
end_of_line = crlf
trim_trailing_whitespace = false
```

Three more repos have files with CRLF line ends. Keep them as they are. When you copy `.editorconfig` into one of these repos, add its section at the end.

linkja-hashing, for its example key and example hash file. This copy replaces the older `.editorconfig` in linkja-hashing:

```ini
[src/main/resources/example/{public-test.key,hashes_1_Linkja Project_20200531231422.csv}]
end_of_line = crlf
```

linkja-docker:

```ini
[test-data/public-agg.key]
end_of_line = crlf
```

linkja-test-data:

```ini
[hashing/public-agg.key]
end_of_line = crlf
```

SQL-hashing gets no copy of `.editorconfig`. The repo is legacy and gets no work beyond its README. All of its `.bat` and `.sql` files, `config.txt`, `DecryptSourceCodes/include/openssl/opensslconf.h`, and the sample files in `Log/` and `Output/` have CRLF line ends. The shared file would change them to LF.

### C (linkja-crypto)

- The opening brace of a function goes on its own line. The opening brace of an `if`, `for` or `while` block goes at the end of the line.
- Indent with 2 spaces in most of `linkja-crypto.c`. The OpenSSL wrapper functions at the top of the file use 4 spaces. Match the function you edit.
- The C tests mix tabs and spaces. Use spaces in new code.
- Put a space after `if`, `for` and `while`.
- Functions and variables are `snake_case`. Macros are `UPPER_SNAKE_CASE`.
- Many functions have a `/* name - what it does */` block comment above them. Comments inside functions use `//`.

### Shell

- Start with `set -eu` (or `set -e` as the older build scripts do).
- Indent with 2 spaces.
- Run `shellcheck` on the script before you open the PR. It must report nothing.

## Use a library build in a program (local linking)

During development, a program uses a `-SNAPSHOT` build of linkja-core or linkja-crypto from your local Maven repository (`~/.m2`).

1. Install linkja-crypto first (see Install the libraries). Then install linkja-core from `develop`. Its `develop` already carries the next version with `-SNAPSHOT`, so do not change it:

   ```sh
   cd linkja-core
   mvn install -DskipTests
   grep -m1 '<version>' pom.xml
   ```

2. In the program's `pom.xml`, set the `<version>` of the `linkja-core` dependency to the version that `grep` printed, e.g. `2.0.0-SNAPSHOT`. Do not commit that change until the version is released.
3. Build the program. Maven finds the library in `~/.m2`.

To build linkja-crypto's Java classes and install its jar the same way:

```sh
cd linkja-crypto
mvn install
```

## Release a code repo

### Version numbers

The code repos use SemVer (`MAJOR.MINOR.PATCH`). Pick the next number by the largest change since the last release:

- Major: a change to the public API, a change to the hash file format, or a higher minimum Java version. E.g. linkja-core 1.1.0 runs on Java 8, and the next release needs Java 25, so it is 2.0.0.
- Minor: a new function that keeps old code working.
- Patch: fixes only.

The owner decided this rule on 2026-11-15 ([linkja-workspace#37](https://github.com/MRAIA-ORG/linkja-workspace/issues/37)).

Between releases, `develop` carries the next version with `-SNAPSHOT`, e.g. `2.0.0-SNAPSHOT`. After a release, it gets the next patch version (step 6). When a PR brings a minor or major change into `develop`, that PR also raises the `-SNAPSHOT` version.

### Steps

Do these steps in this order. All of them are **release time, not run here**, except `mvn versions:set` and `mvn deploy`. Those two were run in a scratch clone, `mvn deploy` with `-DskipTests` (see Known gaps).

1. On a branch from `develop`, set the release version and merge it into `develop` by PR:

   ```sh
   mvn versions:set -DnewVersion=1.2.0 -DgenerateBackupPoms=false
   ```

2. Open a release PR from `develop` into `master`. Merge it with a merge commit. Do not squash a release PR.
   A squash gives `master` a commit that `develop` does not have. The next release then has conflicts.

   ```sh
   gh pr create --base master --head develop --title "chore(release): v1.2.0"
   gh pr checks develop --watch && gh pr merge develop --merge
   ```

   If `gh pr checks` prints `no checks reported`, CI has not started yet. Wait a minute and run the line again.

3. Tag the merge on `master` and push the tag:

   ```sh
   git fetch origin
   git tag -a v1.2.0 origin/master -m "v1.2.0"
   git push origin v1.2.0
   ```

4. Libraries only (linkja-core, linkja-crypto): deploy the jar into your clone of linkja-mvn-repo. The pom sends it to `../linkja-mvn-repo`, so the clone must sit beside the library, as the clone script puts it.

   ```sh
   git switch master && git pull --ff-only
   mvn deploy -DskipTests
   ```

   linkja-core needs `-DskipTests` here, unless you give its tests the native library (see Known gaps).

   `mvn deploy` overwrites a version that is already in linkja-mvn-repo and does not warn you. Check that the version is new before you run it.

5. Libraries only: commit the new files in linkja-mvn-repo and merge them into its `master` by PR:

   ```sh
   cd ../linkja-mvn-repo
   git switch -c release/linkja-core-v1.2.0
   git add org/linkja
   git commit -m "chore(release): linkja-core v1.2.0"
   git push -u origin release/linkja-core-v1.2.0
   gh pr create --base master
   ```

6. On a branch from `develop`, set the next `-SNAPSHOT` version and merge it into `develop` by PR:

   ```sh
   mvn versions:set -DnewVersion=1.2.1-SNAPSHOT -DgenerateBackupPoms=false
   ```

## Known gaps

These were true when this file was written. Each one is a separate piece of work.

- On `develop`, only linkja-core carries a `-SNAPSHOT` version. The other four code repos carry release versions (e.g. `1.0.1` in linkja-crypto).
  In each of those repos, the `-SNAPSHOT` flow above starts when a PR sets its first `-SNAPSHOT` version.
- By default, the linkja-core tests load the native linkja-crypto library from `linkja-core/lib`. That folder has no library in it.
  So `mvn install` in linkja-core fails. Use `mvn install -DskipTests`, or compile the library and give its folder to the tests:

  ```sh
  cd linkja-crypto
  cmake . -DINCLUDE_SECRETS=OFF -DCMAKE_BUILD_TYPE=Release
  make linkjacrypto
  cd ../linkja-core
  mvn install -Dnative.lib.dir="$PWD/../linkja-crypto/target"
  ```
