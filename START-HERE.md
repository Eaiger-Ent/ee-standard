# Start here

**You need a Mac with a container runtime: Apple `container` or Docker.** § A
says which is for whom. By the end your repository will refuse commits
carrying secrets, install its dependencies frozen and get upgrade proposals for
them, run lint, types and tests at every locus that declares them, and have a
default branch whose protection is verified against what GitHub actually
enforces — with one command that tells you which of those hold.

**Two of those need a paid GitHub plan if your repository is private.** Check
before you start rather than at step 3 — § D is one command and it decides
what you can reach.

Most of this you do alone. Two steps wait on somebody else, and § What you are
about to do says which, so you can raise them today and carry on.

## Or be asked instead of reading

**One file, no credentials, nothing installed first.** This repository is
public, so the clone is anonymous — you need only `git` and `curl`:

```bash
mkdir -p ~/.cache/ee-standard
curl -fsSL https://raw.githubusercontent.com/Eaiger-Ent/ee-standard/main/adopt.sh -o ~/.cache/ee-standard/adopt.sh
bash ~/.cache/ee-standard/adopt.sh
```

**`adopt.sh` lives outside your repository, never in it.** It is a fetcher, not
part of your project: it clones the newest release into the same cache
directory and runs the route from there, reading whichever repository you are
standing in. Fetched into the repository instead, it shows up as an untracked
file for as long as you work there — an adopter met exactly that. If an earlier
copy of these instructions put one in your repository, `rm adopt.sh`; never
commit it.

That checks § B's tools, asks where you keep projects and what to call this one,
reads whether it already exists locally and on GitHub, and does the one thing
that follows — creating, cloning or publishing, private by default. It offers
§ C2's project skeleton, runs § D, and then **stops at § E**, because the tokens
are made in a browser by you. Come back to it and it checks what the Keychain
holds and tells you where you are. If the GitHub PAT is not there, it prints
§ E's fields and permissions from this document, gives the command that stores
the token under this project's name, and offers to store one you paste.

```bash
bash ~/.cache/ee-standard/adopt.sh status
```

That one only reads, and answers "what still needs doing" at any point.

**It creates nothing without asking, and this document remains the reference.**
Every check it fails names the section here that explains it, because the
scripts detect and this document instructs —
[ADR 0049](docs/adr/0049-the-adoption-route-is-executable.md). If you would
rather read straight through, ignore all of it and start at § Before you start.

## How this works

`controls.yaml` — the **register** — holds fifteen entries. Each names a
property, like *a commit containing a secret cannot reach the remote*. Everything
that enforces it is generated from that entry rather than written beside it: the
CI workflow, the pre-commit hook, the editor setting, the devcontainer, the
branch ruleset. One definition, many derived artefacts, nothing to drift.

Each entry declares its **loci** — where it runs: editor, pre-commit, pre-push,
CI, and the platform itself. A control declaring three must be wired at all
three, with the same pinned tool version at each.

Deploying a gate is a Claude skill's job. **Enforcing is not.** What runs when
you commit is a pinned binary reading a pinned config; there is no model in CI.

A merge is blocked only when three things line up: the control is blocking, a CI
job runs it and can fail, and the platform enforces that job as a required check.
The third is the one that silently goes missing, so the checker reads it through
the GitHub API rather than trusting a file.

Fuller explanation: [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md).

## Before you start

Five things, **in this order** — each is needed by the one after it, and the
lettering is to keep them apart from steps 1 to 6, which come later.

| | |
| --- | --- |
| **A** | What this assumes about your machine |
| **B** | Install the tools |
| **C** | Get a repository and stand in it — everything after this happens inside it |
| **D** | Find out what your repository can support |
| **E** | Get the credentials |

**Read these five in order the first time.** After § 1 has installed the
plugin there is a script that reads your machine and tells you which of them
still need doing — § Knowing where you are, once you have something to run it
with. It is for the second sitting and the third, not this one.

### A — What this assumes

macOS, with one container engine running. Both are first class: either will
do, and the route asks which to use when it finds both
([ADR 0066](docs/adr/0066-apple-container-is-a-first-class-engine.md)):

| Runtime | For | Running when |
| --- | --- | --- |
| Apple `container`, at the version `docs/06-devcontainer-setup.md` § 1 names | An Apple silicon Mac on macOS 26 or later, working in a terminal and `claude`. The default when both answer | `container system status` succeeds |
| Docker Desktop | An Intel Mac, an older macOS, or VS Code's **Reopen in Container**, which needs Docker | `docker info` succeeds |

Apple `container` needs no Docker. It runs the same devcontainer through a
launcher that the template ships, `.devcontainer/bin/container-session.mjs`.
The launcher refuses, by name, any `devcontainer.json` setting it cannot
reproduce, so a repository it refuses stays on Docker.
[`docs/06-devcontainer-setup.md`](docs/06-devcontainer-setup.md) § 1 has its
commands and its limits.

The container's secrets are fetched from the macOS
Keychain by a script that runs *before* the container exists, so on Linux or
Windows that script is what you adapt first —
[`docs/08-adopting.md`](docs/08-adopting.md) § 2.0 states the contract a
replacement owes.

### B — Install these tools

Install every row marked **Both**, then the rows for the runtime you chose in
§ A. Nothing marked for the other runtime is needed: Apple `container` needs no
Docker and no global `devcontainer` CLI, and Docker needs no Apple `container`.

| Tool | Needed for | Install | You have it when |
| --- | --- | --- | --- |
| Homebrew | Both | <https://brew.sh> | `brew --version` |
| uv | Both | `brew install uv` | `uv --version` |
| Claude Code | Both | <https://docs.claude.com/en/docs/claude-code/setup> | `claude --version` |
| node and npm | Both | `brew install node` | `npm --version` |
| GitHub CLI | Both | `brew install gh`, then `gh auth login` — **choose HTTPS** | `gh auth status` |
| Apple `container` | Apple `container` | Apple's signed installer from <https://github.com/apple/container/releases>, then `container system start` | `container system status` succeeds |
| The pinned `devcontainer` CLI | Apple `container` | `npm ci --prefix .devcontainer --no-audit --no-fund` in your repository, once it has the template's `.devcontainer/` (§ 4). The launcher offers to run it when it is missing | `.devcontainer/node_modules/.bin/devcontainer --version` prints the version `.devcontainer/package.json` pins |
| Docker Desktop | Docker | <https://www.docker.com/products/docker-desktop/> | `docker info` succeeds |
| The global `devcontainer` CLI | Docker | `npm i -g @devcontainers/cli` | `devcontainer --version` |
| VS Code | Docker, and only for **Reopen in Container** | `brew install --cask visual-studio-code` | `code --version` |

On Docker, give Docker Desktop 8 GB of memory (Settings → Resources → Memory).
Apple `container` has no VM to size: each container gets what its
`devcontainer.json` `runArgs` ask for, which in the template is 4 CPUs and 4 GB.

**`gh auth login` asks which protocol you prefer, and the answer here is
HTTPS.** It is not a preference — it decides what `gh repo create` and
`gh repo clone` write as your `origin` in § C. Choose SSH and you get
`git@github.com:…`, and **nothing inside the container can push to it**: the
container authenticates with the Keychain PAT over HTTPS and has no SSH key,
because the only thing that survives a rebuild is `/home/vscode/.claude`.
Already chosen SSH? `gh auth login` again and pick HTTPS, then fix the remote
you already have. The first line prints what you have — a `git@github.com:`
one is what the second replaces:

```bash
git remote get-url origin
git remote set-url origin "https://github.com/<owner>/<repo>.git"
```

**uv on the Mac is for § C2 and nothing else** — `uv init` and `uv add`
create the project skeleton, and that has to exist before the container is
built. Every *verification* runs inside the container, on the uv version step
4 pins from the register; a host uv is not that one and is never what a gate
reports on.

**And a repository to work on**, on GitHub and cloned locally. This standard
makes an existing repository conformant; it does not create one. § Where to run
these has the check and the one-liner if you are starting from nothing.

**Is it a Python project?** The checker installs as a Python dependency, and the
register declares the spelling for that ecosystem and no other. In a Python
repository you get the gates *and* `register-check`, which is what verifies them.
In any other, the gates deploy and enforce but the command that audits them
cannot be installed
([ADR 0032](docs/adr/0032-the-checker-is-installed-from-a-tagged-ref.md) records
this as known and unsolved). Worth knowing now rather than at the last step.

### C — Get a repository, and stand in it

Everything from § 1 onward writes files into whatever directory you are in, so
this comes before all of it. **The one exception is step 1**, which installs a
plugin into `~/.claude/` and touches no project — you can run that from
anywhere.

**Start by finding out what you already have.** These print `yes` or `no` and
change nothing:

```bash
git rev-parse --show-toplevel >/dev/null 2>&1 && echo "git repository: yes" || echo "git repository: no"
git remote get-url origin 2>/dev/null || echo "origin remote: no"
gh repo view "$(basename "$PWD")" --json nameWithOwner -q .nameWithOwner 2>/dev/null \
  || echo "on GitHub under this name: no"
```

Then take the one row that matches. **Do not run a block that does not match
you** — `git init` in an existing repository prints a confusing warning and
silently ignores `-b main`, and `gh repo create` fails outright if the name is
taken.

| What you have | What to do |
| --- | --- |
| All three `yes` | **Nothing.** You are ready — go to § D |
| A repository, no `origin` | Publish it: the second block below |
| Nothing at all | The first block below |
| Somebody else made it | Clone it: the third block below |

**Starting from nothing.** Run this from where you keep projects — `~/git`, or
wherever that is — **not from inside another repository**. The first line stops
you if you are, and `my-new-project` is yours to name — it becomes the
repository's name. This leaves you with an empty repository, which is a
repository but not yet a project: **§ C2 is what step 5 needs on top of it.**

```bash
if git rev-parse --show-toplevel >/dev/null 2>&1; then
  echo "STOP: already inside a repository — cd out first"
else
  mkdir -p my-new-project && cd my-new-project \
    && git init -b main \
    && git commit -q --allow-empty -m "Initial commit" \
    && gh repo create "$(basename "$PWD")" --private --source=. --remote=origin --push
fi
```

**`--private` or `--public` is the one choice here that changes what you can
reach.** On GitHub Free, a private repository has no rulesets and no push
protection, so CI-001 and SEC-001's server-side block cannot hold (§ D). A public
repository has both. Change `--private` to `--public` here, or in the block
below, if the repository is going to be public — and decide before step 3,
because the rulesets step is where it shows.

**A repository already, but nothing on GitHub:**

```bash
gh repo create "$(basename "$PWD")" --private --source=. --remote=origin --push
```

**It is already on GitHub — clone it, do not recreate it.** This covers both
"somebody else made it" and "I made it on an earlier attempt", and they are the
same situation. Replace the angle-bracketed parts with your own:

```bash
gh repo clone <owner>/<repo>
cd <repo>
```

**If `gh repo create` says `Name already exists on this account`**, that is the
row above: the repository is on GitHub already. **Clone it.** Do not attach a new
empty local repository to it — if the remote has any commits you do not have,
the push is rejected with *"Updates were rejected because the remote contains
work that you do not have locally"*, and you are further from working than when
you started.

To find what is already there:

```bash
gh repo list --limit 100 | grep "$(basename "$PWD")"
```

**Done when** both of these print something — the repository root, and the
GitHub repository these controls will protect. If the path differs from where
you are, `cd` to it:

```bash
git rev-parse --show-toplevel
git remote get-url origin
```

`fatal: not a git repository` means you are in an ordinary folder and none of the
blocks above has been run yet. Nothing below works until this does: § 2 commits a
file, § 3 asks GitHub about *this* repository, and the secrets and
branch-protection controls read what git tracks and what GitHub enforces.

### C2 — What has to be in the repository already

**This standard cannot be adopted by an empty repository.** It gates a project,
and three of its controls need one to exist before they have anything to say.
Follow § C's *starting from nothing* branch and stop there and step 5 fails —
not with a diagnosis you can act on quickly, but by writing nothing at all.

| What is needed | Which step needs it | What happens without it |
| --- | --- | --- |
| A project manifest and lockfile | Step 5 — `/register-install` pins the checker *as a dependency* | It stops, having written nothing: no manifest means no `add_dev_dependency` command and no lockfile to record the pin in. An unrecorded pin is not one |
| At least one passing test | TST-001, at every locus | `pytest` exits `5` on a suite that collects nothing, and a runner that collects nothing is not a passing one. Your first `git push` is refused |
| A tracked `.python-version` | SUP-001 | The register declares the interpreter `source: toolchain`, and a toolchain-sourced tool whose file git does not track fails |

**Python is the only ecosystem the checker can install into today.** The register
declares a `git+` dependency spelling for `python` and for no other, so
`/register-install` stops rather than inventing one —
[ADR 0032](docs/adr/0032-the-checker-is-installed-from-a-tagged-ref.md) § The
non-Python adopter is not solved records that as known. The gates still deploy
and still enforce on any repository; what you do not get is the command that
verifies them.

**If you are starting from nothing**, this is the smallest project that satisfies
all three. Run it in your repository root before step 5:

```bash
uv init --name "$(basename "$PWD" | tr '_' '-')" --python 3.15
uv add --dev pytest
mkdir -p tests
printf 'def test_it_runs() -> None:\n    assert True\n' > tests/test_smoke.py
printf '__pycache__/\n.venv/\n' >> .gitignore
git add pyproject.toml uv.lock .python-version README.md .gitignore tests/
[ ! -d src ] || git add src/
```

**Everything `uv init` writes is yours, and all of it is staged.** Besides the
three files the table needs, it writes a `README.md` — and, on newer uv, a
`src/` package — which are your project's, so they go into your first commit
with the rest. Edit the README whenever you like; nothing here reads it.
Inside an existing git repository `uv init` writes no `.gitignore`, so the
`printf` adds one: without it the first test run leaves `tests/__pycache__/`
untracked, and a dependency install leaves `.venv/`. **The block stages and does
not commit** — step 5's gates are what that first commit should pass through.

**`--python 3.15` is not optional, and `uv init` will not choose it for you.**
It writes both files that matter — `.python-version`, which *selects* the
interpreter every locus runs on, and `requires-python`, which *constrains*
resolution. Leave it out and uv picks whatever it finds: an adopter got 3.13,
and `uv add --dev register-check` then refused, because the checker requires
3.14 and a floor of `>=3.13` is resolved from its lowest version. The error
names the version it wanted, so if this number is ever stale, the message that
stops you is also the correction.

The `-> None` is not decoration. TYP-001 runs mypy in strict mode, which fails an
unannotated function, and an adopter met exactly that on the first test they
wrote.

**If you already have a project**, you need none of this — check what you have
against the table above and move on.

### D — What your repository can support

Whether your repository is private, and on which plan, decides this. Run it
before anything else. It decides whether two of the fifteen
controls are reachable at all, and finding that out at step 3 wastes the four
steps before it.

**Paste `{owner}` and `{repo}` literally.** They are `gh`'s own placeholders,
and it fills them in from the git remote in the directory you are standing in.
The two bracket styles in this document mean opposite things: `<owner>/<repo>`
in angle brackets is yours to replace, `{owner}/{repo}` in braces is `gh`'s to
resolve. To see what it resolved, run
`gh repo view --json nameWithOwner --jq .nameWithOwner`. Only `gh` does this —
`curl` treats braces as URL globbing and would request the word `owner`.

```bash
gh api "repos/{owner}/{repo}" --jq .visibility
gh api "repos/{owner}/{repo}/rulesets" >/dev/null && echo "rulesets: available" \
  || echo "rulesets: NOT available on this repository's plan"
```

**Public repository:** everything below applies. Skip to the credentials.

**Private, rulesets available** (GitHub Team or Enterprise): everything below
applies too.

**Private, rulesets not available:** you can still adopt this, and **thirteen of
the fifteen controls will hold** — the secret scanner at every local locus,
frozen lockfile installs, SHA-pinned actions, published-digest checks, lint,
types, tests, the pinned devcontainer, dependency proposals. Two cannot, and
you should know exactly which and what they cost before you begin:
§ If your plan has no rulesets, at the end.

### E — Get these credentials

| Name it | What it is | Where it goes | Needed for |
| --- | --- | --- | --- |
| — | Claude Code OAuth token | Keychain, `CLAUDE_OAUTH_TOKEN` | The container will not start without it |
| **`<repo>-keychain`** | A GitHub PAT — **§ Creating the GitHub token, immediately below, makes it** | Keychain, `GITHUB_TOKEN` | `gh` and every gate that talks to GitHub |
| **`<repo>-actions`** | A second GitHub PAT | A GitHub **environment** secret, not the Keychain | CI's own checks — **§ The CI token, below** |

**Both GitHub tokens are specified below, in the order you make them.**
§ Creating the GitHub token is the one you need now; § The CI token is the one
for a later sitting. Each gives the fields, the exact permissions and where the
result goes, so neither needs you to leave this document.

**Name them, and name them after where they live.** GitHub's token list shows
the name, the expiry and the last use and nothing else, so in ninety days when
both are expiring the name is the only thing telling you which one you can
revoke without breaking CI. `<repo>` is your repository — `my-app-keychain`,
`my-app-actions`. The Claude token has no name field; it is a Keychain entry
rather than a PAT.

**The two GitHub tokens are not interchangeable**, and the difference is where
each one lives. The Keychain one is used by you *and by the gates*, from inside
the container. The CI one is handed to GitHub Actions and never leaves the
platform — so it is not a Keychain entry, and `fetch-secrets.sh` neither looks
for it nor wants it.

**You only need the first one today.** Make it, finish the adoption, and come
back for the second when CI asks for it.

#### Creating the GitHub token

Go to <https://github.com/settings/personal-access-tokens> → **Generate new
token**. Choose **fine-grained**, not classic: a classic token in CI is a
verified violation, SEC-003 fails on a header only classic tokens return, and
there is no reason to keep two habits.

| Field | Value |
| --- | --- |
| Token name | `<repo>-keychain` — this is the one that goes in your Keychain |
| Resource owner | The account or organisation that owns the repository |
| Repository access | **Only select repositories** → the one you are adopting |
| Expiration | 90 days or less. You will be asked to rotate it; that is the point |

Under **Repository permissions**, set these. The first four are needed to
finish the adoption; the rest are what you need to work in the repository
afterwards, and it is easier to set them now than to come back.

| Permission | Level | What it lets you do |
| --- | --- | --- |
| Actions | Read-only | See whether CI passed — `gh run list`, `gh run view` |
| Administration | Read and write | Create the branch ruleset, and read whether push protection is on |
| Contents | Read and write | Commit and push |
| Dependabot alerts | Read-only | See what the dependency bot found |
| Issues | Read and write | Open and close issues, including the ones the scheduled sweep raises |
| Metadata | Read-only | Required on every token; you cannot turn it off |
| Pull requests | Read and write | Open and merge pull requests. **After adoption you cannot push to the default branch**, so this is how you change anything |
| Secrets | Read and write | Set the CI token later, without leaving the terminal |
| Workflows | Read and write | Push changes to `.github/workflows/` |

Leave everything else at **No access**.

**Store it in the Keychain**, which is the only place it lives — nothing commits
it and nothing else reads it:

```bash
security add-generic-password -a "$USER" -s "GITHUB_TOKEN" -w "<paste the token>"
```

**Scoped to this project** instead of every project on the machine. Run this
from your repository root — the name is derived rather than typed, using the
same transformation `fetch-secrets.sh` uses to look it up, so the two cannot
disagree:

```bash
prefix=$(basename "$PWD" | tr '[:lower:]-' '[:upper:]_')
echo "storing as ${prefix}_GITHUB_TOKEN"
security add-generic-password -a "$USER" -s "${prefix}_GITHUB_TOKEN" -w "<paste the token>"
```

A checkout in `my-app` becomes `MY_APP_GITHUB_TOKEN`, and the prefixed name is
checked **before** the plain one — so a project-scoped token wins wherever both
exist.

**How it reaches the container.** You never export it and never put it in a
file yourself. `.devcontainer/fetch-secrets.sh` runs **on the host** before the
container exists, reads the Keychain, and writes `.devcontainer/.env` and
`.env.docker`; `devcontainer.json` passes the second in with `--env-file`.
Inside, `$GITHUB_TOKEN` is set and `gh` uses it with no configuration of its own.
Both files are gitignored, and SEC-001 reads those two lines.

**Check it before you rely on it:**

```bash
prefix=$(basename "$PWD" | tr '[:lower:]-' '[:upper:]_')
token=$(security find-generic-password -a "$USER" -s "${prefix}_GITHUB_TOKEN" -w 2>/dev/null \
     || security find-generic-password -a "$USER" -s "GITHUB_TOKEN" -w)
GH_TOKEN="$token" gh api "repos/{owner}/{repo}" --jq .full_name
```

That tries the project-scoped name first and falls back to the shared one, which
is exactly what happens inside the container.

**If it prints `gh: Not Found (HTTP 404)`**, the token authenticated and the
answer was *no*. GitHub returns 404 rather than 403 for a repository a token
cannot see, so a permissions problem and a missing repository read identically
here. These four lines tell them apart:

```bash
git remote -v
printf '%s\n' "${token:0:11}"
GH_TOKEN="$token" gh api user --jq .login
gh api "repos/{owner}/{repo}" --jq .full_name
```

| Line | What it tells you |
| --- | --- |
| `git remote -v` | The slug `{owner}/{repo}` resolves to. A remote pointing somewhere you never created is the whole answer |
| `${token:0:11}` | `github_pat_` is fine-grained and correct; `ghp_` is classic, and SEC-003 fails a classic token in CI |
| `gh api user` | Whether the token authenticates at all, and as whom. A 401 here means it is revoked or expired, not misscoped |
| The last line | The same call using `gh`'s own login rather than the Keychain token. **If this works and the block above did not, the repository is fine and the token is the problem** |

Then reopen the token at
<https://github.com/settings/personal-access-tokens>. Two settings 404 a token
that looks correct in every other way: **Resource owner** must be the account or
organisation that owns the repository, and **Repository access** must list this
repository by name. If the owner is an organisation, fine-grained tokens also
need that organisation to have approved them — until an owner approves, every
request answers 404.

#### The CI token — for a later sitting

**Not now.** Nothing before § 6 needs it, and the adoption finishes without it.
It is here so that both tokens are specified in one place; come back when the
conformance job tells you it could not verify something.

Same page, same **fine-grained** choice, and one permission:

| Field | Value |
| --- | --- |
| Token name | `<repo>-actions` — the one CI holds |
| Resource owner | The account or organisation that owns the repository |
| Repository access | **Only select repositories** → this one |
| Expiration | 90 days or less |

| Permission | Level | Why this one |
| --- | --- | --- |
| Administration | **Read-only** | The only permission it needs. It is what the Actions `GITHUB_TOKEN` does not carry, and what SEC-001's remote block reads — without it GitHub omits `security_and_analysis` entirely and the block reports `UNCLASSIFIED` over a repository where push protection is on |

Everything else at **No access**. It reads one field; it writes nothing.

**Where it goes is the part that matters, and it is not the Keychain.** Put it
in a **deployment environment** secret with a branch policy limited to your
default branch — not a plain repository secret. A repository secret is readable
by any workflow run that reaches it, including one a pull request added a
trigger for; an environment's branch policy lives in repository settings rather
than in the workflow file, so it is a guard a pull request cannot edit
([ADR 0022](docs/adr/0022-a-platform-token-ci-carries.md)).

**The wiring is a separate job from the token**, and the order matters — the
credential first, then `--require-complete`, or every run fails on a control
that holds. [`docs/08-adopting.md`](docs/08-adopting.md) § 4.3 is that step.

## What you are about to do

| # | Step | Rights needed |
| --- | --- | --- |
| 1 | Install the plugin | Yours |
| 2 | Get the register | Yours |
| 3 | The platform steps | **Admin on the repository** |
| 4 | The container | Yours |
| 5 | Run the adoption | Yours |
| 6 | Turn the bots on | **Owner on the organisation**, to install Renovate |

**You can stop after any of them.** Each step leaves the repository in a working
state, so a first sitting that ends at step 4 has cost nothing — pick it up
later from where you stopped.

## 1 — Install the plugin

Everything below arrives in it, including the devcontainer you copy at step 4.

```bash
claude plugin marketplace add Eaiger-Ent/ee-standard
claude plugin install control-register@ee-standard
claude plugin marketplace update ee-standard
claude plugin update control-register@ee-standard
```

**The last two lines are not optional, even on a first install.** On a machine
that has installed the plugin before, the first two find the existing copy and
leave it as it was, however old — and nothing later says so. One adopter's
cache still held the first release, whose template has no Apple `container`
launcher; § 4 copied it without complaint and § 5 failed with
`Cannot find module`. On a fresh
install the update finds nothing newer and changes nothing. If it prints
*Restart to apply changes*, restart any Claude Code session that is open.

**Done when:** `claude plugin list | grep control-register` prints a row, and
the newest version in the cache is the one `main` publishes:

```bash
ls ~/.claude/plugins/cache/ee-standard/control-register/
curl -fsSL https://raw.githubusercontent.com/Eaiger-Ent/ee-standard/main/plugins/control-register/.claude-plugin/plugin.json | grep '"version"'
```

An older version left alongside it is harmless; § 4 takes the newest.

**If it fails:** `claude: command not found` means Claude Code is not installed —
see the table above.

**`Permission denied (publickey)` means a git rewrite, not a missing
credential.** Claude Code clones a marketplace itself, over
`https://github.com/…`, without going through `gh` — and this repository is
public, so that clone needs no credentials at all. An SSH error can only mean
something turned the URL into an SSH one before git dialled. Find it:

```bash
git config --global --get-regexp 'url\..*\.insteadof'
```

A line like `url.git@github.com:.insteadof https://github.com/` is the cause:
it rewrites **every** GitHub HTTPS URL on the machine, including this one, and
the SSH key it then wants is not there. Remove it — using the name that
command printed, which may not be the one below — and retry:

```bash
git config --global --unset-all url."git@github.com:".insteadOf
git ls-remote https://github.com/Eaiger-Ent/ee-standard.git >/dev/null && echo reachable
rm -rf ~/.claude/plugins/marketplaces/ee-standard
```

The third line clears a half-written cache from the failed attempt, which
otherwise makes the retry look like it succeeded. **A rewrite is not the same
setting as `gh`'s protocol** — that one is § B's, it cannot break this step,
and both are worth putting right.

**Why this exists:** [`docs/08-adopting.md`](docs/08-adopting.md) § 0.0

## Knowing where you are

**You will not do this in one sitting, and the document cannot tell where you
stopped.** The plugin you just installed ships a set of scripts that can: they
read your machine and name the one stage still to look at.

**If you took the guided route above, `bash ~/.cache/ee-standard/adopt.sh status` is the same
thing** and needs no plugin. What follows is the same scripts reached through
the plugin you have just installed.

**Resolve the version rather than globbing it.** More than one version can be
cached at a time, and `*` then expands to all of them — which is a broken path,
not the newest one. This picks the highest and stops if there is none:

```bash
plugin=~/.claude/plugins/cache/ee-standard/control-register
version=$(ls "$plugin" | sort -V | tail -1)
echo "${version:?no control-register in the cache — § 1 has not run}"
"$plugin/$version/templates/adopt/status.sh"
```

It prints one line per stage and the first that is not satisfied:

```text
  n/a here  00-tools.sh      your Mac has the tools, and git is not rewriting URLs
  blocked   10-repo.sh       a repository, a remote, a project in it, and the register
  ...
Run this for the detail:
  ./10-repo.sh
```

Run that stage for the reasons. Each check that fails prints the section **of
this document** that explains the fix, because the scripts detect and this
document instructs —
[ADR 0049](docs/adr/0049-the-adoption-route-is-executable.md) records why it is
kept that way round, and a test fails a reference to a section that does not
exist.

`n/a here` is not a gap. Some stages are answerable only on the Mac and some
only inside the container, and one that cannot answer says so rather than
guessing — the same split § 5 is about.

**They change nothing**, on your machine, in your repository or on GitHub. Every
act they cannot perform — a token, a browser setting, installing Renovate — is
printed as an outstanding item and detected once you have done it.

## 2 — Get the register

The plugin ships no register. The register is what you adopt, and it becomes
yours the moment you edit it.

```bash
repo=https://github.com/Eaiger-Ent/ee-standard
tag=$(git ls-remote --tags --refs "$repo" | awk -F/ '{print $NF}' | sort -V | tail -1)
echo "${tag:?}"
curl -fsSL -o controls.yaml "https://raw.githubusercontent.com/Eaiger-Ent/ee-standard/${tag}/controls.published.yaml"
git add controls.yaml
```

**Done when:** `grep -A2 '^    install:' controls.yaml` shows a `ref:` naming the
tag you just fetched. The register a tag ships names that same tag.

**If it fails:** an empty `$tag` means the tag list did not resolve — the `echo`
above stops you before `curl` builds a URL with a hole in it. The fuller schema
check needs the checker, which does not exist until step 5.

**Why this exists:** [`docs/08-adopting.md`](docs/08-adopting.md) § 0.1

## 3 — The platform steps

**Private repository without rulesets? This step is one command, and then you go
to step 4.** § D — What your repository can support is where you found that out. Run this
to record what your plan gives you, and skip the rest of this step:

```bash
gh api "repos/{owner}/{repo}/rulesets" 2>&1 | tail -2
```

Expect a `403` saying *"Upgrade to GitHub Pro or make this repository public"*.
Secret scanning is a paid feature on private repositories too, so Settings →
Code security will not offer push protection either — **there is no setting to
find, and nothing here you have failed to do.** Read § If your plan has no
rulesets for what that costs and how to record it, then **go to step 4**.

Everyone else, continue.

---

None of this is code and none of it is visible to a `git clone`. It needs the
admin token.

```bash
default=$(gh api "repos/{owner}/{repo}" --jq .default_branch)
gh api "repos/{owner}/{repo}/rulesets" --jq '.[].name'
gh api "repos/{owner}/{repo}/branches/$default" --jq .protected
gh api "repos/{owner}/{repo}/rules/branches/$default" --jq '[.[].type] | unique'
gh api "repos/{owner}/{repo}" --jq '.security_and_analysis.secret_scanning_push_protection.status'
```

`{owner}` and `{repo}` are **not placeholders to fill in** — `gh` replaces them
from the repository you are standing in, so this block runs as written.

**The default branch is looked up rather than assumed, and that matters.** `gh`
also accepts `{branch}`, but it resolves to the branch you are *on* — so running
these from a feature branch reports an unprotected branch and an empty rule
list, which looks like a real answer and is not.

That block only *reads*. One thing here you must do by hand, because no gate
does it: **enable secret-scanning push protection**, in the repository's
Settings → Code security. It is the only stop that is not on a contributor's
machine.

**You do not create the ruleset here.** Step 5 does, through `gate-repo`. The
adoption plan shows the exact call before anything runs, and your answer to the
plan is the confirmation — the ruleset is in force for everyone the moment it
returns, so it is not something to do twice or by accident.

**Done when:** the last command prints `enabled`. The rest are a baseline to
compare against after step 5 — expect the ruleset list to be empty and
`.protected` to be `false` now, and both to change then.

**If it fails:** a `403` on write with a `200` on read is a token scope problem,
not a syntax one. A `403` on the *listing* means you should have taken the
branch at the top of this step.

**Why this exists:** [`docs/08-adopting.md`](docs/08-adopting.md) § 1

## 4 — The container

Copy the template, delete its README **first**, then substitute.

Copy it, and delete its README before anything else — it explains the
placeholders, so while it is there the "any placeholders left?" check can never
come back clean:

```bash
plugin=~/.claude/plugins/cache/ee-standard/control-register
version=$(ls "$plugin" | sort -V | tail -1)
echo "${version:?no control-register in the cache — § 1 has not run}"
cp -R "$plugin/$version/templates/devcontainer" .devcontainer
rm .devcontainer/README.md
test -f .devcontainer/bin/container-session.mjs \
  || echo "STOP: template $version predates the launcher — § 1's update has not run"
```

**The version is resolved, not globbed.** With two versions cached, `*` expands
to both and `cp -R` copies two directories into one — a `.devcontainer` that
looks copied and has the template nested inside it.

**If it printed `STOP`**, the newest plugin in the cache is older than the
register needs, on either runtime: contract 39 requires the launcher's files in
every repository. Delete the copy with `rm -rf .devcontainer`, run § 1's two
update lines, and copy again.

Read the version and the x86_64 digest out of the register, and fetch the
aarch64 one from the release. **Check all three are non-empty** — an extraction
that quietly yields nothing is worse than one that errors:

```bash
uv_block() { sed -n '/^  uv:/,/^  [a-z-]*:$/p' controls.yaml; }
uv_version=$(uv_block | sed -n 's/^ *version: *"\{0,1\}\([0-9][^"]*\)"\{0,1\} *$/\1/p')
uv_sha_x86=$(uv_block | sed -n 's/^ *sha256: *//p')
uv_sha_arm=$(curl -fsSL "https://github.com/astral-sh/uv/releases/download/${uv_version}/uv-aarch64-unknown-linux-gnu.tar.gz.sha256" | cut -d' ' -f1)
echo "${uv_version:?} ${uv_sha_x86:?} ${uv_sha_arm:?}"
```

Substitute them exactly as they are — do not unquote them and do not change the
case. Then put the Claude Code token in the Keychain, because the container will
not start without it:

```bash
sed -i.bak -e "s/{{PROJECT_NAME}}/$(basename "$PWD")/g" .devcontainer/devcontainer.json
sed -i.bak -e "s/{{UV_VERSION}}/${uv_version:?}/g" -e "s/{{UV_SHA256_X86_64}}/${uv_sha_x86:?}/g" -e "s/{{UV_SHA256_AARCH64}}/${uv_sha_arm:?}/g" .devcontainer/setup.sh
rm .devcontainer/*.bak
grep -rl --exclude-dir=node_modules '{{' .devcontainer
```

**That `grep` must print nothing.** A surviving placeholder is what fails the
build later, at `sha256sum -c`, with no clue why.

**Run both blocks in the same terminal.** The second reads the three values the
first set, and a new tab or window has none of them. The `:?` makes the second
`sed` stop with a *parameter not set* error rather than write empty values — an
adopter's did exactly that, the `grep` above came back clean because nothing
was left to find, and the container then failed fetching uv with a `404`. If you
see that message, run the extraction block again first.

**Check before you write.** The Keychain service names carry no project prefix
by design — one credential serves every ee project on the machine — so if you
have set one up before, the entry is already there and you need do nothing:

```bash
security find-generic-password -a "$USER" -s "CLAUDE_OAUTH_TOKEN" -w >/dev/null \
  && echo "already set — nothing to do" \
  || echo "not set — add it below"
```

`add-generic-password` **will not overwrite**: on an existing entry it fails with
*"The specified item already exists in the keychain."* To replace one, delete it
first.

**Three commands, run one at a time — do not paste them as a block.** The first
is interactive and the third needs what it printed, so a block would run the
third before you had anything to put in it.

**First, get the token.** This opens a browser, waits for you to authorise, and
then prints the token. Copy what it prints:

```bash
claude setup-token
```

**Then clear any existing entry.** Harmless if there is none — that is what the
redirect is for:

```bash
security delete-generic-password -a "$USER" -s "CLAUDE_OAUTH_TOKEN" 2>/dev/null
```

**Last, store it**, replacing the placeholder — angle brackets and all — with
what the first command printed:

```bash
security add-generic-password -a "$USER" -s "CLAUDE_OAUTH_TOKEN" -w "<paste it here>"
```

Then build, with the runtime you chose in § A. On Docker:

```bash
devcontainer up --workspace-folder . --remove-existing-container
```

On Apple `container`, install the CLI that `.devcontainer/package.json` pins,
then start the container with the launcher. Start the services first if
`container system status` fails:

```bash
container system start
npm ci --prefix .devcontainer --no-audit --no-fund
node .devcontainer/bin/container-session.mjs up
```

A `.devcontainer` copied before the template carried the launcher has no
`bin/container-session.mjs`, `package.json` or `package-lock.json`. Copy those
three from the template, or build on Docker.

**Done when:** the `grep` prints nothing, the build ends with
`"outcome":"success"` on Docker or the `check-auth.sh` table on Apple
`container`, and the environment report at the end shows `uv` at the
version you substituted, built for your architecture.

**One `✗` is expected here** if you have not stored § E's GitHub token yet:

```text
✗ GitHub CLI — not authenticated.
```

That report never blocks the build, and the container is fine. It matters at
step 5 — `gate-repo` and the remote checks talk to GitHub — so fix it on the
**host** rather than inside:

```bash
security add-generic-password -a "$USER" -s "GITHUB_TOKEN" -w "<a token>"
devcontainer up --workspace-folder . --remove-existing-container
```

On Apple `container`, the second line is
`node .devcontainer/bin/container-session.mjs up --rebuild`.

`gh auth login` inside the container works too and does not survive a rebuild:
the only persistent volume is `/home/vscode/.claude`, and `gh` keeps its
credentials in `~/.config/gh`.

**If it fails:** an empty value from the extraction is caught by the `echo` — do
not skip it. A container that starts with no uv in it means the substitution
silently did nothing. `initializeCommand` exiting `1` means the Keychain has no
Claude Code token yet.

**Why this exists:** [`docs/08-adopting.md`](docs/08-adopting.md) § 2.0

## 5 — Run the adoption

**This is where you move into the container.** Steps 1 to 4 all ran on your Mac —
the last of them built the container but left you outside it. Everything from
here runs **inside**: the gates verify themselves with `uv run register-check`,
and on your Mac that resolves to whatever uv your Mac happens to have. Phase 4
ran an adoption on the host and every gate reported green about a uv version it
was not using.

Get a shell inside it, from your repository root. On Docker:

```bash
devcontainer exec --workspace-folder . bash
```

Or open the folder in VS Code and choose **Reopen in Container** — then use its
built-in terminal, which is already inside.

On Apple `container`:

```bash
node .devcontainer/bin/container-session.mjs shell
```

For a `claude` session rather than a shell, the template ships
`.devcontainer/bin/devcon-start`. It starts the `container` services if they are
down, offers to install the pinned CLI if it is missing, names the session after
your checkout, and opens `claude` inside. `--rebuild` rebuilds first; anything
else goes to `claude`. To type it as `devcon-start` from any repository root,
add this line to `~/.zshrc`:

```bash
alias devcon-start='.devcontainer/bin/devcon-start'
```

**Either shell is fine.** `bash` is the container user's login shell and what the
command above gives you; VS Code's terminal opens `zsh`, which the template
configures. Both are installed, nothing here depends on which, and the scripts
declare `bash` in their own shebangs regardless of what you are typing in.

**You are in when this prints a path beginning `/workspaces/`:**

```bash
pwd && uv --version
```

`/Users/...` means you are still on your Mac. Go back and run one of the two
above.

---

**Install the plugin again, inside.** This is not a mistake in step 1 and not a
mistake here: the container's `~/.claude` is a **named volume**, not your Mac's
home directory, so the plugin you installed at step 1 is not in it. Step 1's
install is still needed — step 4 copied the devcontainer template out of it —
and this one is needed to run the skills.

```bash
claude plugin marketplace add Eaiger-Ent/ee-standard
claude plugin install control-register@ee-standard
claude plugin install lint-md@ee-standard
claude plugin install lint-yaml@ee-standard
claude plugin marketplace update ee-standard
claude plugin update control-register@ee-standard
claude plugin update lint-md@ee-standard
claude plugin update lint-yaml@ee-standard
```

The update lines are § 1's, for § 1's reason: the volume outlives a rebuild, so
a container you built for an earlier release still holds that release's plugin,
and `install` leaves it there.

The `lint-md` and `lint-yaml` installs deploy DOC-001 and YML-001, the two controls no gate in
`control-register` deploys. They are mirrors of the skills Equal Experts
publishes in its private `ee-skills` marketplace, served from this one so you
can install them
([ADR 0060](docs/adr/0060-this-marketplace-mirrors-the-lint-skills.md)). You run
them inside the adoption session, just before the adoption itself.

**Done when** `claude plugin list | grep -E 'control-register|lint-(md|yaml)'`
prints three rows. The volume survives rebuilds, so this is once per project
rather than once per container.

Then, in that same container shell, keep Claude Code's per-user settings out of
your commits — § What a Claude Code session adds to your repository says why — and
start a session:

```bash
grep -qx '.claude/settings.local.json' .gitignore 2>/dev/null || echo '.claude/settings.local.json' >> .gitignore
claude --permission-mode acceptEdits
```

**The first run asks you to choose a login method, and that is not a failure.**
The Keychain token you set at § 4 is real and it works — `claude -p "say ok"`
answers without a prompt, on the same container, using it. What the interactive
CLI wants in addition is an account record, and a fresh config directory has
none. Choose **Claude account with subscription** and sign in.

**It is asked once, not once per build.** Claude Code keeps that record in
`~/.claude.json`, which is a *sibling* of `~/.claude` rather than a file inside
it — so a volume mounted at `~/.claude` does not carry it. The template sets
`CLAUDE_CONFIG_DIR` to the mount target, which puts it in the volume
([Anthropic's dev container guidance](https://code.claude.com/docs/en/devcontainer)
says to do exactly this). If you built your container before that shipped, one
rebuild makes the sign-in stick.

That opens a Claude Code session and gives you a `>` prompt. **Set the terminal
interface first**, or you will not be able to select and copy anything the
session prints — and this step prints commands and verdicts you will want:

```text
/tui default
```

**No test yet?** § C2's skeleton writes one. TST-001 needs a suite that collects
something, and TYP-001 runs mypy strict, so a test you write yourself needs its
`-> None`.

**First, the two controls `/register-adopt` cannot deploy.** DOC-001 and YML-001
belong to `lint-md` and `lint-yaml`, which start only when you type them — a
session cannot run them for you. `/register-adopt` stops while either fails,
because it pushes before it protects `main`, and the `pre-push` hook it has just
installed refuses that push until `lint-md`'s `package-lock.json` is committed.
At the same prompt, first commit what the earlier steps made, so the lint commit
below holds only lint. `.devcontainer/.gitignore` keeps your secrets file out:

```text
! git status --short
! git add -- .devcontainer
! git commit -m "chore(standard): add the register and the devcontainer"
```

If it says there is nothing to commit, you have done it already. Next, say which `markdownlint-cli2` every hook must run: the
one your `package-lock.json` pins. Without this file `lint-md` writes
`npx --no-install`, which can run another copy, and DOC-001 fails it:

```text
! test -e .claude/skill-config.yaml || { mkdir -p .claude && printf 'lint-md:\n  invocation: node_modules/.bin/markdownlint-cli2\n' > .claude/skill-config.yaml; }
```

If you already have that file, add the `lint-md:` key to it instead. Then:

1. `/lint-md` — deploys DOC-001.
2. `/lint-yaml` — deploys YML-001.
3. Two edits of your own: `node_modules/` in your root `.gitignore`, and
   DOC-001's editor extension in `.devcontainer/devcontainer.json`.
   [`docs/08-adopting.md`](docs/08-adopting.md) § 3, items 1 and 2, give both
   exactly. DOC-001 still fails without them.

Then commit them without leaving the session — `!` runs a shell command:

```text
! git status --short
! git add -- .claude/skill-config.yaml .claude/settings.json .claude/hooks/md-lint.py .claude/hooks/yaml-lint.py package.json package-lock.json .markdownlint.yaml .markdownlint-cli2.yaml .yamllint.yml .pre-commit-config.yaml .github/workflows .gitignore .devcontainer/devcontainer.json .devcontainer/setup.sh pyproject.toml uv.lock
! git commit -m "chore(standard): deploy DOC-001 and YML-001"
```

The `add` names what those steps write, and never everything you have. If it says
a path *did not match any files*, it staged nothing: take that path out and run it
again. Both commits stay local; `/register-adopt` pushes them with its own.

Then type this at the same prompt:

```text
/register-adopt --repo . --register ./controls.yaml
```

`acceptEdits` is worth the flag: a full adoption is a few dozen ordinary file
writes, and approving each one individually is how people stop reading the
prompts that matter.

**Re-running it? Add `--yes`.** An adoption is re-run — after a failure, after a
token arrives, after a control is added — and the plan confirmation and the
checker's install confirmation get the same answer every time. A question always
answered the same way is a keystroke rather than consent, and it teaches you to
press through the ones that matter:

```text
/register-adopt --repo . --register ./controls.yaml --yes
```

**What the plan asks you, and what `--yes` answers.** Before anything is
written, the plan lists every change in plain English, numbered: each file a
gate would take over, each tool it would remove, each choice such as the test
command, and each GitHub API call. One answer covers them all. `--yes` gives that
answer for you, **unless the plan lists a GitHub API call** — a change to what
your colleagues can push is always answered by you, once, with the call on
screen. Anything the plan did not list is still asked.

**What it does, in order.** It deploys the gates, commits what they wrote, and
pushes — `main` takes that commit while it can still take a push. Then
`gate-repo` protects `main`, the whole register is verified, and what is left —
`gate-repo`'s record of the ruleset — is committed and **not** pushed. It ends
with a numbered **Next** list, which is the rest of this step.

**Two workflows is the expected result.** `/lint-md` wrote
`.github/workflows/lint.yml`, and the gates leave it alone. They write their
steps into `.github/workflows/register-check.yml`, creating it, because its job
`register-check` is the check your register requires before a merge. Leave
both as they are.

### Then: land the last commit

**If `/register-adopt` applied the ruleset** — it does on a public repository, or
on a paid plan — `main` now takes changes only by pull request. Leave the session
(`/exit`) and run:

```bash
git switch -c adopt/finish
git push -u origin adopt/finish
gh pr create --fill
```

The branch carries the last commit. Merge the pull request once its
`register-check` job passes **and** that job's report reads CI-001 `PASS`. The job
is also green when CI-001 could not be read, so the colour alone is not enough. If no ruleset was applied, `git push` instead.

**Done when:** `uv run register-check` exits `3` with nothing failing — SEC-003
stays `UNCLASSIFIED` on your machine for good, and § Your first full report says
why — and the `register-check` job on `main` is green. On a private repository
without rulesets it exits `1` on CI-001 and SEC-001 instead, which § If your plan
has no rulesets explains.

**If it stops before planning** and names DOC-001 or YML-001, the commands above
it did not land: run whichever it names, commit, and run it again with `--yes`.

**If it fails:** it will still prompt for `.devcontainer/devcontainer.json` —
that is a sensitive file and no permission mode silences it. `gate-repo` asks its
own question before each platform change; that is the skill's, not the harness's,
and it is meant to be there.

**Why this exists:** [`docs/08-adopting.md`](docs/08-adopting.md) § 0

## 6 — Turn the bots on

**Not optional.** Step 4 put a version literal in a shell script, and no
Dependabot manager can see one — so without this, uv is pinned at whatever
version you adopted at, for ever, with the supply-chain controls green over it.

```bash
plugin=~/.claude/plugins/cache/ee-standard/control-register
version=$(ls "$plugin" | sort -V | tail -1)
echo "${version:?no control-register in the cache — § 1 has not run}"
cp "$plugin/$version/templates/renovate/renovate.json" .
git add renovate.json .github/dependabot.yml
```

Then install the Renovate app at <https://github.com/apps/renovate>, onto the
organisation or the single repository. Merge your config to the **default
branch** — Renovate reads its config from there and sees an unconfigured
repository until you do.

**Done when:** Renovate's Dependency Dashboard issue appears and lists the number
of matched sites you expect. Derive that number from your own pinned tools; the
dashboard is the only external evidence the annotations do anything.

**If it fails:** leave the "Configure Renovate" onboarding pull request alone —
it carries a default config that enables every manager, and closing it unmerged
tells Renovate to disable itself. It closes itself once your config lands.

**Why this exists:** [`docs/08-adopting.md`](docs/08-adopting.md) § 1.1

## What a Claude Code session adds to your repository

Running Claude Code here creates a little project state, and one file of it
should not be committed.

| File | What it is | Commit it? |
| --- | --- | --- |
| `.claude/settings.local.json` | **Your own** permission grants, model and output style — and the format allows an `env` block, so it is a plausible place for somebody to put a token | **No** — add it to `.gitignore` |
| `.claude/settings.json` | The project's shared settings: hooks, and anything the team agrees on | Yes |
| `CLAUDE.md` | Only created if you run `/init`. Guidance for future sessions | Yes, if you want one |

Step 5 adds the line before the first session starts. If you skipped it:

```bash
echo '.claude/settings.local.json' >> .gitignore
```

Neither file breaks the deployment — no control reads `.claude/` — but two
things are worth knowing:

**A committed `settings.local.json` puts one developer's preferences in
everybody's diff**, and if anyone ever adds an `env` block to it, a credential
goes with them. If you would rather the register enforced that rather than your
memory, add the path to `secret_files_are_gitignored`'s `paths:` in your own
`controls.yaml` — that block is a list of *your* files, and
[`docs/08-adopting.md`](docs/08-adopting.md) § 3.7 is where the register starts
recording them.

**A `CLAUDE.md` is linted.** DOC-001 covers every tracked Markdown file, so one
generated by `/init` is in scope like any other — expect to fix a few long lines
the first time the hook runs.

## You are done when

**When a new release comes out**, [`UPGRADING.md`](UPGRADING.md) is the route
from here. Re-running this file is not: it would replace a register you have
since made your own.

**Step 5 is what put the checker there.** `register-check` does not exist before
it: `/register-adopt` dispatches `/register-install`, which adds it to your
project as a dependency pinned to a tagged release. Two things follow, and both
have caught people out:

- **It is a command, not a slash command.** There is no `/register-check` in
  Claude Code. Run it in a terminal.
- **Run it inside the container.** Everything after step 4 goes inside. Get a
  shell with `node .devcontainer/bin/container-session.mjs shell` on Apple
  `container`, or `devcontainer exec --workspace-folder . bash` on Docker, and
  run it there.

```bash
uv run register-check
```

**If it says the command is not found**, one of three things is true, and they
are quick to tell apart:

The first line answers whether this is a Python project at all; the second
counts the dependency and its pin:

```bash
ls pyproject.toml
grep -c register-check pyproject.toml uv.lock
```

| What you see | What it means |
| --- | --- |
| No `pyproject.toml` | Your repository has no project in it — § C2, or the note below if it is not a Python one |
| It exists, no `register-check` in it | Step 5 did not get as far as installing the checker. Re-run `/register-adopt` |
| Both present, still not found | You are on the host rather than in the container |

**The checker is installed as a Python dependency, and today only a Python
project can hold one.** The register declares the `git+` spelling for `python`
and for no other ecosystem, so `/register-install` stops rather than inventing
one — [ADR 0032](docs/adr/0032-the-checker-is-installed-from-a-tagged-ref.md)
§ The non-Python adopter is not solved records that as known. The gates still
deploy and still enforce; what you do not get is the command that verifies them.
If your repository is not Python, say so when you raise this — you are the
adopter that ADR says reopens the question.

**Exit `3` is the expected first success, not a failure.** It means nothing was
found in violation but something could not be verified — some controls read
platform state and only answer inside a GitHub Actions job. Exit `1` is a real
violation.

**On a private repository without rulesets you will get `1`, and it is real.**
CI-001 and SEC-001's remote block fail rather than skip. See
§ If your plan has no rulesets, at the end.

## Your first full report, and what each failure means

**A correct adoption's first report is not green, and nothing has gone wrong.**
Every gate this standard deploys is a file you now have; the failures left are
*platform* state and one gate you have not deployed yet. They arrive in a
predictable set, and the order you clear them in matters.

| The report says | What it means | What clears it |
| --- | --- | --- |
| `DOC-001 FAIL` — *no tracked markdownlint configuration file* | One of the two controls no gate in `control-register` deploys. It is `lint-md`'s, as YML-001 is `lint-yaml`'s. **Tracked** is the operative word: a file git does not carry is not wired | `/lint-md`, before `/register-adopt` in step 5 |
| `YML-001 FAIL` — *no tracked yamllint configuration (.yamllint, .yamllint.yaml, .yamllint.yml)* | The other one, and it fails for the same reason | `/lint-yaml`, straight after `/lint-md` |
| `SUP-001 FAIL` — *markdownlint-cli2 is sourced from package-lock.json, which is not tracked* | **The same cause**, not a second one. The register pins that tool from a lockfile you do not have yet | Committing `package-lock.json` in the step above. Until then the `pre-push` hook refuses every push |
| `SEC-001 FAIL` — *push protection is 'disabled'* | The local blocks pass — the scanner runs at every locus. This is the server-side stop, and only GitHub can turn it on. Step 3 asked for it | Settings → Code security → enable push protection. Admin, and one click. On a private repository without a paid plan there is no such setting: § If your plan has no rulesets |
| `CI-001 FAIL` — *not protected as the register requires* | Note its file block **passed**: you have *recorded* the ruleset. Recording is intent; this block asks what GitHub enforces. `/register-adopt` applies it through `gate-repo` at step 5, so this means it could not: a private repository without rulesets, a token without `administration: write`, or a plan you declined | The first: § If your plan has no rulesets. Otherwise fix the token (§ E) and run `/gate-repo` |
| `GOV-001 FAIL` — *a merge waits for no check at all* | Not a separate problem. Every blocking control is credited to a CI job nothing requires, which is CI-001's failure seen from the other end | Clearing CI-001 clears this |
| `SEC-003 UNCLASSIFIED` | Permanent, and correct. Those blocks answer only inside a GitHub Actions job; your own token settles nothing about what CI carries | Nothing. This is why a local run cannot exit `0` |

**The first three rows are one job, and step 5 already gave it to you.**
`/register-adopt` plans DOC-001 and YML-001 as *dispatch elsewhere*: it names each
skill and does not run it, and it stops while either fails. Step 5 runs them
before it, and commits their output. If you will not
install a plugin, [`docs/08-adopting.md`](docs/08-adopting.md) § 3.A wires both
controls by hand, and `register-check` verifies what you write the same way.

**The rest are platform state.** Push protection is a setting (step 3), and the
ruleset was applied during step 5 if your plan allows it. Neither needs a commit.

**The CI job passes on exit `3`, deliberately.** The Conformance step
`/register-install` wrote fails on a violation and tolerates *could not verify*,
because without a CI credential some remote blocks cannot answer. Making it
strict — `register-check --require-complete`, so that `3` fails too — is a later
sitting: § The CI token above makes the credential, then
[`docs/08-adopting.md`](docs/08-adopting.md) § 4.2 and § 4.3 wire it up, in that
order. Do it only after you have watched the tolerant job pass, or the ruleset
waits on a job that cannot.

## When it goes wrong

| Symptom | Cause | Fix |
| --- | --- | --- |
| Container starts, `uv: command not found` | The uv placeholders substituted to nothing | Re-run step 4's extraction and check the `echo` is non-empty |
| Every gate says its pre-commit locus is wired, nothing runs on commit | A wired locus is not an installed hook | `ls -l .git/hooks/pre-commit`; `uv run pre-commit install` |
| A gate is green about a tool version you are not running | You ran it on the host, not in the container | Everything after step 4 goes inside |
| `sha256sum -c` fails during container create | A placeholder survived, or an architecture digest is wrong | `grep -rl --exclude-dir=node_modules '{{' .devcontainer` should print nothing |
| `refusing to allow a Personal Access Token to create or update workflow` | The token has no **Workflows** permission — it is separate from Contents | Add it, re-store the token, and rebuild |
| `git push` refused, and `pytest` said `no tests ran` (exit 5) | TST-001 requires a test suite to exist, and a runner that collects nothing exits non-zero | Write one test. An empty suite is not a passing one |
| SUP-001: *"markdownlint-cli2 is sourced from package-lock.json, which is not tracked"*, or `git push` refused by the `pre-push` hook with it | You have not deployed and committed DOC-001 yet — that tool is its, not a supply-chain fault | Step 5's *First, the two controls*: `/lint-md`, `/lint-yaml`, the two edits, commit. Never `--no-verify` |

## If your plan has no rulesets

Repository rulesets on a **private** repository are, in GitHub's words, *"for
customers on GitHub Team and GitHub Enterprise plans"*, and secret-scanning push
protection on a private repository likewise needs a paid tier. If you have
neither, two controls cannot hold and **the checker fails them rather than
skipping them** — `uv run register-check` exits `1`, and it is telling the truth.

**Adopt anyway.** Thirteen of fifteen controls hold, and they are not the
trivial ones. What you do not get is the *server-side boundary*, and it is worth
being exact about what that leaves open:

| Risk | What it means in practice |
| --- | --- |
| **Your default branch is advisory** | Anyone with write access can push straight to it. No review, no passing check. Every gate still runs; nothing makes a red one stop a merge |
| **History can be rewritten** | Force-push to the default branch is possible, which removes the audit trail everything else here relies on |
| **A secret that reaches a commit reaches the remote** | The scanner runs at pre-commit, pre-push and CI — but all three are on the contributor's side. `--no-verify` skips two, a fresh clone has neither until `pre-commit install` runs, and CI catches it *after* the push, by which point it is disclosed and must be rotated |
| **No alerts on what is already there** | A credential committed before you adopted is never flagged |

The first two are one thing said twice, and it is the one this standard exists
to prevent: a check that runs and blocks nothing is theme **T-3**.

**What to do about it, honestly:**

- **The cheapest fix is the plan.** Two of fifteen controls, and both are the
  boundary ones. If the repository holds anything you would mind being pushed to
  unreviewed, that is what you are buying.
- **Until then, install the hooks and mean it.** `uv run pre-commit install`
  after every clone, by every contributor. It is bypassable and per-machine —
  that is precisely why it is not a control — but it is what you have.
- **Keep the conformance workflow red-if-broken and read it.** It cannot block a
  merge, but it can tell you, and a report nobody reads is the failure after
  this one.

**You can record this rather than run permanently red**
([ADR 0047](docs/adr/0047-a-plan-limit-is-recorded-not-tolerated.md)). Add an
entry to `deployment-decisions.yaml` naming the control, the block, your plan and
what it lacks, with a review date:

```yaml
platform_limits:
  - control: CI-001
    assert: default_branch_ruleset_satisfies
    plan: github-free-private
    lacks: rulesets on a private repository are GitHub Team and Enterprise only
    review_by: 2026-11-30
```

The block then reports `UNAVAILABLE (plan)` instead of failing, and the run exits
`3` rather than `1`. **It is a record, not a pass** — the control does not hold,
the reason and the date print on every run, and an entry past its `review_by`
fails the build rather than going on covering. `--require-complete` still turns
it into a failure, so a repository in this state does not turn that flag on.

Only record a capability your plan genuinely does not offer. If GitHub offers it
by some route the checker fails to read, that is a defect to report rather than
something to waive.
