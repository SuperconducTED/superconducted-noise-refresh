r"""Save an IBM Quantum API key under a name, from the clipboard, without showing it.

python scripts/save_account.py --name noise-refresh

Copy the key first, or when the script asks. It reads the clipboard, checks that what it found
looks like a key, saves it with the client's own save_account under --name, and clears the
clipboard. It prints the length of what it read and nothing else about it. The key is never an
argument, so it does not enter the shell's history, and it is never typed, because pasting into
a hidden prompt does not work in the Windows console.

The client keeps saved accounts in a file in the user's home folder, in plain text
(~/.qiskit/qiskit-ibm.json). The account is saved under its name only, not as the default, so
that nothing uses it without naming it: scripts/hardware_collect.py --account noise-refresh.

Two things that look like a key and are not: the key's identifier, which starts with "ApiKey-",
and the instance's name. The script refuses the first.
"""

import argparse
import subprocess
import sys

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--name", default="noise-refresh", help="the name the account is saved under")
parser.add_argument("--overwrite", action="store_true", help="replace an account already saved under --name")
args = parser.parse_args()


def clipboard() -> str:
    """The clipboard's text. Windows only: the collection runs from a Windows desktop."""
    found = subprocess.run(
        ["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
        capture_output=True,
        text=True,
        check=True,
    )
    return found.stdout.strip()


def empty_clipboard() -> None:
    subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value ' '"], check=False)


if sys.platform != "win32":
    sys.exit("this helper reads the Windows clipboard; on another system use the client's save_account")
input("Copy the API key (the key itself, not its identifier), then press Enter here: ")
key = clipboard()
print(f"read {len(key)} characters from the clipboard")
if not key:
    sys.exit("the clipboard holds no text; nothing is saved")
if key.startswith("ApiKey-"):
    sys.exit("that is the key's identifier, not the key; the key is shown once, when it is created")
if any(character.isspace() for character in key) or len(key) < 30:
    sys.exit("that does not look like a key (it is short or contains spaces); nothing is saved")

from qiskit_ibm_runtime import QiskitRuntimeService  # noqa: E402

try:
    QiskitRuntimeService.save_account(
        channel="ibm_quantum_platform", token=key, name=args.name, overwrite=args.overwrite
    )
except Exception as error:
    # The client's message may name the file but never the key; only its kind is shown.
    sys.exit(
        f"the account was not saved ({type(error).__name__}). If '{args.name}' is already saved, "
        "give --overwrite."
    )
finally:
    key = ""
    empty_clipboard()
print(f"saved as '{args.name}', and the clipboard was cleared")
print(
    "next: python scripts/hardware_collect.py --out <a folder outside the repository> "
    f"--account {args.name} --check"
)
