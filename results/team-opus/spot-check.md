# Spot check: 20 confirmed tests, reviewed as a maintainer would

Twenty tests were drawn at random from the 70 that the maintainers' fix confirms (current rules).
Each was reviewed by a separate agent with a fresh context, which saw the issue, the test, the
maintainers' fix and the maintainers' own test, and answered one question: could this be committed
as the regression test as written? This is a stand-in for the human review that bar 1 asks for,
not a replacement.

**16 of 20 are correct as written, 4 need a small edit, none is wrong. All 20 test the reported
bug.** With 20 tests, 16 of 20 has a 95% interval of about 58% to 92%, so bar 1's "95% correct
as written" is not shown yet; "tests the right bug" holds for all 20.

The four edits are of two kinds:

- **Clutter copied from the issue** (click#3059, click#3298, attrs#816): the test keeps parts of
  the reporter's example the bug does not need, because the reproducer is told to keep the
  reporter's code as written. A maintainer would trim it.
- **Names and scope** (marshmallow#1721, attrs#816): a helper class named `TestSchema`, which
  pytest tries to collect, and a test that checks the class-level hook rather than the behaviour
  the issue reports.

The next change to the reproducer's rules follows from this: keep the reporter's definitions where
they put them (module level stays module level), but leave out the parts the bug does not need,
and never name a helper class `Test...`. It should be measured on issues these 20 did not come from.

Each verdict, with the reason and the edit a maintainer would make, is in [`spot-check/`](spot-check).

| Case | Verdict | Edit a maintainer would make |
|---|---|---|
| marshmallow-code/marshmallow#1721 | minor edit | Rename TestSchema to something like MySchema, define it inside the test, and keep only MySchema(unknown="1234") inside... |
| pallets/click#3059 | minor edit | Replace the callback body with `pass` (or add @click.pass_context and a ctx parameter). Optionally add a subcommand and compare the... |
| pallets/click#3298 | minor edit | Shrink the stand-in to a minimal class whose __eq__ raises on str and has a __str__, drop SemverType and the module-level command, and... |
| python-attrs/attrs#816 | minor edit | Drop SlottedFrozen, OldSlottedFrozen and the OldSlottedUnfrozen baseline assertion; add an assertion on... |
| marshmallow-code/marshmallow#1506 | correct | – |
| pallets/click#1125 | correct | – |
| pallets/click#1925 | correct | – |
| pallets/click#2865 | correct | – |
| pallets/click#2877 | correct | – |
| pallets/click#3071 | correct | – |
| pallets/click#3084 | correct | – |
| pallets/click#3362 | correct | – |
| pallets/jinja#1448 | correct | – |
| python-attrs/attrs#1271 | correct | – |
| python-attrs/attrs#1427 | correct | – |
| python-poetry/tomlkit#106 | correct | – |
| python-poetry/tomlkit#343 | correct | – |
| python-poetry/tomlkit#411 | correct | – |
| python-poetry/tomlkit#512 | correct | – |
| python-poetry/tomlkit#523 | correct | – |
