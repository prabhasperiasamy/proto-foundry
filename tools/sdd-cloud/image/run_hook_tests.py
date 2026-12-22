#!/usr/bin/env python3
"""Run the SDD package's guardrail hook tests for the image's self-test (spec FR-05; tasks T004).

    python3 run_hook_tests.py <package folder> <allowed test>

Every test in `governance/scripts/test_hooks.py` must pass, except the one allowed test, named
as `Class.method`. That test may fail with a warning. The owner allowed it on 8 Dec 2026 because
DLG-001 relaxes `.claude/hooks/guard_bash.py` while the human-owned test still expects the strict
rule (implementation-notes.md, T004). When the allowed test passes again, the runner says the
allowance can be removed. Standard library only: it runs with the image's system Python.
"""
import os
import sys
import unittest


def all_tests(suite):
    """Yield every test case in a suite, however deeply it is nested."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from all_tests(item)
        else:
            yield item


def short_name(test):
    """`Class.method`, without the module name, as the allowance names it."""
    return test.id().split(".", 1)[1]


def run(tests):
    """Run tests and return whether every one passed."""
    return unittest.TextTestRunner(stream=sys.stdout, verbosity=1).run(unittest.TestSuite(tests)).wasSuccessful()


def main(package, allowed):
    # test_hooks.py finds the hooks by paths relative to the package root.
    os.chdir(package)
    sys.path.insert(0, os.path.join(package, "governance", "scripts"))
    import test_hooks

    tests = list(all_tests(unittest.defaultTestLoader.loadTestsFromModule(test_hooks)))
    allowed_tests = [test for test in tests if short_name(test) == allowed]
    if not allowed_tests:
        print(f"the allowed hook test {allowed} is not in test_hooks.py")
        return 1

    print("hook tests   every test except the allowed one")
    if not run([test for test in tests if short_name(test) != allowed]):
        return 1

    print(f"hook tests   the allowed test {allowed}")
    if run(allowed_tests):
        print(f"note         {allowed} passes again: remove the allowance from self-test.sh")
    else:
        print(f"WARNING      {allowed} fails. Allowed by the owner's decision of 8 Dec 2026 while "
              "DLG-001 relaxes guard_bash.py; remove the allowance when the hook rule is restored.")
    return 0


if __name__ == "__main__":
    sys.exit(main(os.path.abspath(sys.argv[1]), sys.argv[2]))
