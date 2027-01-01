# Home Assistant blueprints: how to work here

Blueprints of one household, written for it and its maintainer.

## Always

- **This repository is public.** No real entity IDs, names, addresses,
  positions, readings or secrets. Not in code, tests, commits or pull
  requests either.
- Changes come as a pull request, the maintainer merges. It only takes effect
  after the blueprint is imported again, and then in every automation that
  uses it.
- Every change raises the version in the name of the blueprint: `v1.0.1` for a
  fix or a new order of the inputs, `v1.1.0` for a new feature or input,
  `v2.0.0` if automations have to be adapted.
- A fixed bug gets a test that fails without the fix. Run
  `python -m pytest` before you push (`pip install -r tests/requirements.txt`).

## Usually

- **Never guess a missing reading.** `float(0)` turns a dead sensor into a
  cold room. Say what happens without the value, and choose the safe side.
- **Think of what goes wrong:** a restart of Home Assistant, an entity that is
  unavailable, an action that fails, the automation turned off for a while, a
  trigger that fires twice. `continue_on_error` does not catch everything, for
  example not an action that does not exist.
- **Notifications:** one per event. Nothing if only an attribute changed or
  Home Assistant restarted. Remove them when they are settled.
- **Few inputs, and each one does something.** Remove an input without effect,
  keep one that works even if nobody uses it right now. Name every input that
  was removed or renamed in the pull request.
- **Group the inputs** if there are more than a handful: what the automation
  needs or nearly everyone sets comes first and open, the rest after that with
  `collapsed: true`. Texts are always a collapsed group `texts` at the end.
  Home Assistant keeps a group open if one input in it has no default, so do
  not mix needed and optional ones more than necessary.
- An input with an empty default needs a template where it is used as an
  action, otherwise the whole automation is invalid.
- Inputs, descriptions and comments are in English. Texts that people get are
  inputs with a German default. Details for debugging may be fixed.
- Order: `blueprint`, `mode`, `variables`, `triggers`, `conditions`,
  `actions`. Current syntax (`trigger:`, `action:`), with `source_url` and
  `min_version`.
- Comments say why, or warn of a trap. They do not repeat the code or tell its
  history.
- Blueprints that work in the same room are tested together
  (`tests/test_together.py`).
- When you rewrite something, run the old and the new version against the same
  values and explain every difference.
- Report a finding as problem, context and options with a recommendation. The
  maintainer decides.

## These rules can change

If a rule does not fit, do not follow it blindly and do not ignore it quietly.
Name the exception in the pull request. If it does not fit twice, propose a
new wording with the reason and ask. Question all of them at every full review
of the repository.
