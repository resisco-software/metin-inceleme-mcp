"""Assemble the runtime weights and the independently measured release evidence."""

import argparse
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, value, indent=None):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=indent,
                               separators=None if indent else (",", ":")) + "\n", encoding="utf-8")
    temp.replace(path)


def main(fit, weights_path, evidence_path):
    languages, evidence = {}, {}
    for lang in ("tr", "en"):
        audit = read(fit / f"{lang}-evaluation.json")
        validation, test = audit["validation"]["all"], audit["test"]["all"]
        controls = [r["candidate"] for name, r in audit["test"].items()
                    if name in ("dergipark_pre2021", "long_vub_plos") and r["candidate"]["human"]["n"] >= 15]
        improved = all(r["candidate"]["balanced_accuracy"] > r["previous"]["balanced_accuracy"]
                       for r in (validation, test))
        if improved and controls and all(c["fpr"] <= .10 for c in controls):
            languages[lang] = read(fit / f"{lang}-weights.json")
        evidence[lang] = {**audit, "selected_version": 3 if lang in languages else {"tr": 2, "en": 1}[lang]}
    save(weights_path, {"version": 3, "languages": languages})
    save(evidence_path, {"languages": evidence, "stress": read(fit / "stress.json")}, indent=2)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fit", type=Path, required=True)
    cli.add_argument("--weights", type=Path, required=True)
    cli.add_argument("--evaluation", type=Path, required=True)
    args = cli.parse_args()
    main(args.fit, args.weights, args.evaluation)
