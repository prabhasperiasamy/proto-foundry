"""A stand-in for `playwright test <specs>` in the gate suite tests (T076).

It prints the specs it was given and exits with the number in `browser-exit.txt` in the current
folder, or 0 when there is no such file.
"""
import sys
from pathlib import Path

print("browser specs run:", " ".join(sys.argv[1:]))
exit_file = Path("browser-exit.txt")
sys.exit(int(exit_file.read_text()) if exit_file.exists() else 0)
