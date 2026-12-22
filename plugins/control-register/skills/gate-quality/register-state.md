# gate-quality — per-stack state

Read by `gate-quality` Step 0, once for **each stack whose predicate the repository
satisfies**. Every value comes from that stack's entry in the register's `stacks:`, or
from the `ecosystems:` entry it names. `…` abbreviates `stacks.<STACK>`.

| State var | From |
| --- | --- |
| `STACK` | the stack's key |
| `SOURCE_PATTERN` | `stacks.<STACK>.source_globs`, as one anchored regex |
| `LINT_TOOL` | `stacks.<STACK>.gates.lint.tool` |
| `LINT_INVOCATION` | `…gates.lint.invocation` |
| `LINT_HOOK_ID` | `…gates.lint.pre_commit` |
| `EDITOR_EXTENSION` | `…gates.lint.editor_extension` |
| `EDITOR_LANGUAGE` | `…gates.lint.editor_binding.language` — absent means this gate binds no file type |
| `EDITOR_BINDING_SETTING` | `…gates.lint.editor_binding.setting` |
| `LINT_CONFIG` | `…gates.lint.config` — the ordered list of places it may live |
| `TYPECHECK_TOOL` | `…gates.typecheck.tool` |
| `TYPECHECK_INVOCATION` | `…gates.typecheck.invocation` |
| `TYPECHECK_HOOK_ID` | `…gates.typecheck.pre_commit` |
| `STRICT_KEY` | `…gates.typecheck.strict_key` |
| `COVERAGE_KEY` | `…gates.typecheck.coverage_key` |
| `TYPECHECK_CONFIG` | `…gates.typecheck.config` |
| `LINT_PACKAGE` | `…gates.lint.package`, falling back to `…gates.lint.tool` |
| `TYPECHECK_PACKAGE` | `…gates.typecheck.package`, falling back to `…gates.typecheck.tool` |
| `STACK_ECOSYSTEM` | `stacks.<STACK>.ecosystem` — whose lockfile pins those two |
| `ADD_DEPENDENCY` | `ecosystems.<STACK_ECOSYSTEM>.add_dev_dependency` — command per lockfile |
