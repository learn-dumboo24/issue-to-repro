# Reproducing issues the triager did not call a bug

Idea: when the triager labels an issue `question` or `needs_info` but the issue shows a code block
or a traceback, let the reproducer try anyway, since such issues are sometimes real bugs.

Measured on every such issue in the Python final run and JavaScript run 10 (6 of 156 issues):
attrs#835, attrs#1136, attrs#1479, click#2745, luxon#649, jotai#2477. The reproducer was told the
triager's label and asked to write a test only if the example contradicts the project's docs,
tests, types or an earlier release.

| Issue | Outcome | Why |
|---|---|---|
| attrs#835 | gave up | converters on assignment are opt-in for `attr.s`, as documented |
| attrs#1136 | gave up | the deprecation warning is pinned by the project's own test |
| attrs#1479 | gave up | `alias=None` in `field_transformer` is documented and deliberate |
| click#2745 | gave up | a string default for nargs=2 is rejected on purpose, pinned by tests |
| luxon#649 | gave up | escaping a quote with `''` was a new feature, not documented behaviour |
| jotai#2477 | gave up | the issue has no example; its code block was the issue template's |

None of the six was a bug at the time: the maintainers' changes added behaviour or changed a
documented default. The triager's label was right each time, so the idea adds a reproducer call
per borderline issue for no gain. It is not shipped.
