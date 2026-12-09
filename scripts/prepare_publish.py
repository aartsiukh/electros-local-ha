"""Set real repository metadata locally. Never creates a repository or pushes."""
import argparse
import json
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("repository", help="GitHub owner/repository, e.g. yourname/electros-local-ha")
args = parser.parse_args()
if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+", args.repository):
    parser.error("Expected a valid owner/repository")
root = Path(__file__).resolve().parents[1]
path = root/"custom_components/electros_local_monitor/manifest.json"
manifest = json.loads(path.read_text())
manifest.update(documentation=f"https://github.com/{args.repository}",
                issue_tracker=f"https://github.com/{args.repository}/issues",
                codeowners=["@"+args.repository.split("/")[0]])
path.write_text(json.dumps(manifest, indent=2)+"\n")
print("Updated manifest locally. Review the diff and HACS requirements before publishing.")
