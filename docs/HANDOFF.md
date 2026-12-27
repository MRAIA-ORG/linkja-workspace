# Handoff

## Start here

You are a fresh session. This file and the open `lane` issues are your
whole briefing. Nobody writes you a separate prompt. Do these in order.

1. Load skills `ship-loop`, `git-lanes` and `fresh-eye` before touching
   anything. Read the repo `CLAUDE.md`.
2. Check that the repo has the label. This prints `lane` if it does:
   `gh label list --search lane --json name --jq '.[] | select(.name == "lane") | .name'`
   It prints nothing: this repo has no lane label yet. Read the LAST
   section of this file for the tasks, and go to step 6.
3. List the open lanes. Free lanes come first, lowest issue number
   first. Held lanes follow, oldest time first:

   gh issue list --label lane --state open --limit 100 --json number,title,body --jq '(now | strftime("%Y-%m-%dT%H:%MZ")) as $now | map(((.body // "") | split("\n") | first // "" | rtrimstr("\r")) as $h | {n: .number, t: .title, h: $h, s: (($h | capture("^Held by: (?<name>.+), since (?<time>[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}Z)$") | select(.name != "nobody" and .time <= $now) | .time) // null)}) | sort_by(if .s then [1, .s, .n] else [0, .n] end) | .[] | "#\(.n) \(.t) | \(if .s or .h == "Held by: nobody" then .h else "Held by: (malformed)" end)"'

   No lines: no lane is open. Read the LAST section of this file for the
   tasks, and go to step 6. 100 lines: raise `--limit`, list again.
4. Pick a lane. A lane is free when its `Held by:` line says nobody or
   is malformed, or its time is over 24 hours old and ListAgents does
   not show that session live. Else it is held. The owner named a lane:
   take it, and if it is held, tell the owner and stop. Else, one free
   lane: take it. More than one: ask the owner with one AskUserQuestion,
   one option per free lane in list order, the first recommended. No
   owner present (a cloud routine, a headless run): take the first free
   lane. No free lane: tell the owner, and stop.
5. Claim it, after any answer from the owner:
   `python3 scripts/lane_claim.py claim <N> "<name>"`. Add
   `--holder-not-live` only when step 4 found the lane free by its
   24-hour rule. Exit 0: you hold the lane. Exit 1: it says why. Change
   nothing. The owner named this lane: tell the owner and stop. Else go
   back to step 4. Any other exit, e.g. no `scripts/lane_claim.py` or a
   failed `gh`: change nothing, stop, and tell the owner. <name> is your
   session name as ListAgents prints it. With no ListAgents, use your
   harness and worktree, e.g. `laptop:04-handoff-lanes`. A cloud routine
   adds its run start, e.g. `cloud routine nightly 2026-11-10T06:17Z`.
6. Read the lane issue's `## Next`, or with no lane the LAST section.
   Read the recent sections of this file for traps. Run the recount
   commands before trusting any number. A task with no mark is `parallel`
   unless it names another task it waits for. Start every `parallel`
   task it names in the same turn, each in its own worktree (`git-lanes`), two
   to four at once. Start any more as earlier tasks merge or stop. Start an
   `after` task when its dependency merges. If you stop before that,
   leave it in `## Next` with its `after` mark for the next session. Ask
   the owner nothing it already answers.

Write a lane body only with `scripts/lane_claim.py write` or `release`,
and if it refuses, change nothing, stop, and tell the owner. Update
`## Next` with `python3 scripts/lane_claim.py write <N> "<name>" <file>`,
and free the lane with `python3 scripts/lane_claim.py release <N> "<name>"`
when you stop. Leave this block alone.

Judgment and reasoning only. No counts, no SHAs, no issue tallies: those rot
within hours. Derive them with `gh issue list` and the scripts in the repo.

Give each new ticket that is not `P3` one `slice:` label from `.github/tracker-layers.yml`. Tracker `#129` tracks those tickets. A `P3` ticket stays out of `#129`.

## Traps that cost time

**Build and test**
- Every Maven command needs Java 25. Maven uses the newest JDK that it finds. Set `JAVA_HOME` first (`CONTRIBUTING.md`, "Tools"). On macOS, `cmake` for linkja-crypto needs `JAVA_HOME` too, and `-DOPENSSL_ROOT_DIR` set to the OpenSSL 3 folder.
- In linkja-core, `mvn -o` can fail to find the linkja-crypto jar, although the jar is in the local Maven repository. Run `mvn -B install -DskipTests` in a clone of linkja-crypto first.
- Many linkja-hashing tests need the native library. Give its folder with `-Dnative.lib.dir`. In zsh, write Maven flags on the command line. An unquoted variable with two flags is not split.
- After a mutation run on Java, run `mvn clean`. A restored file with an old time stamp keeps the changed class in `target/`.
- Test logs can hold a NUL character. Then `grep` prints no lines. Use `grep -a`.
- The golden tests use the committed `HEAD` of each sibling clone. They do not test an edit that is not committed.
- In linkja-matching, each match rule compares a row only with the row before it in its index order. Test data for a rule must keep the pair adjacent in that order.

**GitHub and hooks**
- The commit safety hook can read the branch of the shell folder and not the branch of the target folder. Commit from inside the worktree.
- GitHub starts no CI on a PR with a merge conflict. Check `gh pr view <N> --json mergeable` before you wait for CI.
- `Closes MRAIA-ORG/linkja-workspace#N` in a code repo PR closes the ticket when that PR merges. If the ticket needs more than one PR, use that line only in the last one.
- The `master` branches of the code repos get their CI file with the first release PR. Until then, a hotfix branch from `master` cannot get the required `linux` check.
- The merge guard needs a review verdict on the PR before `gh pr merge`. Post the verdict in its own command.

## Now

**State of the code**
- The fixes in the code repos are on `develop`. No site has them until a release. List the releases of a repo: `gh release list -R MRAIA-ORG/<repo>`.
- The three programs use the released linkja-core 1.1.0. A fix in linkja-core reaches no program before linkja-core 2.0.0 is released (#37) and each program `pom.xml` names it. Check: `grep -A1 'linkja-core</artifactId>' pom.xml` in each program.
- linkja-crypto `develop` still has the version number of its last release, but its code is different. Set a new version before a deploy. `mvn deploy` overwrites a released version and gives no warning.
- linkja-core `master` has commits that `develop` does not have. Read both before the first release PR.
- Hash file format v1 stays byte-identical (`docs/adr/0001-keep-hash-file-v1-byte-identical.md`). Format v2 is specified (`docs/adr/0002-hash-file-v2-format.md`, `docs/hash-file-v2-spec.md`). It is not built.

**Rules that steer current work**
- Do not change the hashing or crypto algorithm, the normalized output or the match rules unless the owner agrees first. Changes to input checks are permitted.
- Do not edit a file in `.github/workflows/` before the owner approves it.
- All repos are public. Do not write the name of a partner, site or vendor, a price, an exact threshold or a planned hash rule in a commit, issue or PR.
- Work from clones of the MRAIA-ORG repos, not from forks. Leave a PR from an outside fork to the owner.
- Admins can bypass branch protection. The owner keeps this until all maintainers use PRs.
- The default birth date pattern in linkja-hashing stays as it is (owner). Without one of its parts, some rows that hash today are refused.
- linkja-matching has one jar for each platform. Only `--gui` needs the jar of its own platform.
- The two salt-like strings in SQL-hashing and the test secrets in linkja-test-data stay. Do not raise them again.

**Contracts between the repos**
- `HashFileSidecar.java` in linkja-hashing writes the `.meta` file. `HashFileSidecarVerifier.java` in linkja-matching reads it. If you change the keys or formats in one, check the other. The golden hashing test covers only a good file.
- Different settings or reference lists in the `.meta` files stop the decrypt run. A different program version gives only a warning, because old and new versions must be able to join one project.
- The `.meta` check finds damage. It does not stop a person who changes both files on purpose. Format v2 (#89) covers that.
- In linkja-core, put each new header check for `write` in `HashFileHeaderCheck`. When v2 adds a version to the header, change the version check there and in `read` together.
- The private date error in linkja-hashing has no cause on purpose, because the cause shows the date. Messages about a refused ID do not show the value, because a damaged salt file can put a salt there. Keep both.

**Known limits with no ticket**

Each one needs a decision before a change. Open a ticket first.
- linkja-hashing reads the private date `02/31/2018` as `2018-02-28`. A repair can change hash values.
- linkja-hashing hashes a name that has one letter after normalization, e.g. `Mr. J.`, and generic names, e.g. `BABY BOY`.
- linkja-salt-engine accepts a site ID or site name that is only a no-break space.
- `generateIV` in linkja-crypto can make an IV of more than 128 bytes. OpenSSL does not accept that length for GCM.

**History**

`docs/adr/` holds the decisions. The `## Handoff notes` of each merged PR give the reasons: `gh pr list -R MRAIA-ORG/<repo> --state merged`. Earlier versions of this file: `git log -p -- docs/HANDOFF.md`.

## Next

A lane body can be older than the tickets. Before you start a step from a lane, check that its ticket or PR is still open. Find what blocks a ticket: `gh api repos/MRAIA-ORG/linkja-workspace/issues/<N>/dependencies/blocked_by --jq '.[] | select(.state=="open") | .number'`.

**Tasks**
1. #37 (release linkja-core 2.0.0), parallel. The owner approves the first deploy to linkja-mvn-repo. This release also completes #12.
2. #14 (hash file module), after #37. The rest of its work is the change of the two callers, in #15 and #16. GitHub shows both as blocked by #14. So after the release, check that nothing else is open in #14, and close it.
3. #15 (linkja-hashing writes through the module), after #14. Calculate the `.meta` checksum after the row count is written to the header. Decide there if `FileOutputSink` must be split.
4. #16 (linkja-matching reads through the module), after #14. Keep the `.meta` check before the first read of the hash file. The module also refuses an empty PIDHASH and a very large header length. The reader in use now does not.
5. #18 (match rules as data), after #16.
6. #89 (hash file format v2), after #15 and #16. It includes #21, so do not start #21 alone. Then the roadmap order in `docs/roadmap.md`: #90, #91, #92, #93, #94.
7. #43 (replace the x86_64-only C library in `lib/` of two programs), parallel.
8. #107 (security defaults for new repos), parallel.
9. #110 (release jobs for linkja-matching and linkja-salt-engine), after #271. Copy the job only when its actions and its linkja-crypto checkout are pinned. The linkja-matching jar name now has the platform in it, so change the file name pattern of the job.
10. #8 (Docker images), after #37 and a linkja-crypto release. The Dockerfiles still clone the old organization with no fixed version, and use Java 11 images. The matching image uses Alpine, where the JavaFX and C libraries may not load. The committed `test-data/liblinkjacrypto.so` is x86-64, so use `--platform linux/amd64` on an Apple Silicon Mac.

**Before the next release: tell the sites**

Only a site can check its own files. Put each notice below in the release notes. Start with the "Text for the sites" part of the PR, where it has one.

linkja-hashing:
- **Salt length (#283, MRAIA-ORG/linkja-hashing#36).** The private salt and the project salt must each have 32 or more characters. A shorter salt stops the run.
  - Before the release, ask each site to check the two lengths and to send back only the two numbers. No list of these lengths exists.
  - A short project salt needs new salt files for all sites of that project at the same time. These sites must then hash their data again.
  - The notice has only an `awk` command. Add a PowerShell command for Windows sites.
  - Name this change in the tag message, because it is a security change.
- **Byte order mark (#289, MRAIA-ORG/linkja-hashing#40).** If a patient CSV file started with this mark and its first column was the SSN, the earlier hash files have no SSN hashes. The site must check the file and hash it again.
- **Empty name (#292, MRAIA-ORG/linkja-hashing#41).** A row whose first or last name has no letter after normalization, e.g. `MR. 12345`, now goes to the invalid data file. Earlier hash values of such rows can match other patients. A site with such rows must hash the file again. The number of hashed rows can be smaller. A site on an older version still hashes these rows.

linkja-matching:
- **Load again (#291, MRAIA-ORG/linkja-matching#64).** Rows in an existing database do not change. After the update, load the file of each site again. Then run the match step and make the reports again.
- **Command line (#293, MRAIA-ORG/linkja-matching#65).** An unknown or incomplete argument, or two steps in one command, now stops the program with an error. A load with a seed below the seed file stops too. Before, some of these commands continued with exit status 0. Users must check their scripts before the update.

All three programs:
- **Unsafe IDs (#267).** Each program refuses a site ID with a path separator or a `..` segment. linkja-hashing and linkja-salt-engine refuse such a project ID or project name too. `--addSites` in linkja-salt-engine refuses an existing salt file with such a project name. That project needs `--generateProject` for all its sites, with a new name.

**Waits on the owner**

List the marked tickets: `gh issue list -R MRAIA-ORG/linkja-workspace --label needs-owner --state open`. These wait too:
- #271: approve the workflow edits that pin each action and the release checkout to a fixed commit. #241 needs the same approval for its CI step.
- #37: approve the first deploy to linkja-mvn-repo.
- The first release tag of each program. The owner decided that the first linkja-hashing tag comes after #14 to #17.
- #243: do excluded rows with one PIDHASH share a Global ID?
- #90 and #91: the hash rule list, what a bad value in a new field does to its row, the counted rules and the default thresholds. #94: the contact for the privacy review.
- May a code repo PR close a lane? Today only a PR in this repo can.
