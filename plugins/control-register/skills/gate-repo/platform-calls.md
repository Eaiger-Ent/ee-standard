# gate-repo — the calls that change platform state

Read by `gate-repo` before Step 2. These are the only three calls the skill makes
that change anything. Each one asks for itself, every time, and an answer
to one is never an answer to another.

| Call | Step | What it changes | Asked as |
| --- | --- | --- | --- |
| `POST /repos/{owner}/{name}/rulesets` | 2 | Creates the ruleset. The default branch is protected the moment it returns | Step 2's **create** question |
| `PUT /repos/{owner}/{name}/rulesets/{id}` | 2 | Replaces an existing ruleset entire — including anything it carries that the record does not | Step 2's **update** question, which names what the call drops |
| `DELETE /repos/{owner}/{name}/branches/{branch}/protection` | 3 | Removes the classic branch-protection rule, reducing what protects the branch until the ruleset is confirmed active | Step 3's own question, asked after the ruleset is active and never in the same breath |

**No confirmation here is waivable by an earlier approval**, with one exception:
an adoption plan that listed **this exact call** (ADR 0062), on its own row with
its method, route, body digest and effect. It is matched as `${CLAUDE_PLUGIN_ROOT}/reference/pre-answered.md`
says: same method, same route, same body digest. Anything else, including a
`POST` that has become a `PUT`, is asked here. Never treat one of these questions
as redundant, never pass a flag that suppresses it, and never ask them as one
question with one answer.

**One `POST` is not in this table, because it changes nothing.** In the pre-flight
`scripts/read-platform.sh` sends `POST /repos/{owner}/{name}/rulesets` with **no
body**, to learn whether the token may write rulesets. GitHub has no read for that.
A ruleset cannot be created from no body, so GitHub refuses it either way: `422`
when the token is allowed, `403` or `404` when it is not. Never give that call a body.

Any other call that is not in this table is a call this skill does not make. If one
turns out to be needed, it needs its own row and its own confirmation before it
is made — adding it silently to a step is how a gate acquires an effect nobody
reviewed.
