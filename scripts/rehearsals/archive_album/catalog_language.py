"""Replay four published French inscriptions locally with the curator's pinned model."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import curator_reading as reading

MANIFEST_SHA = "9cfe0539bc00ea84c7f529b77dd458271d81ecb0bb44e270c11e273c9aca8dd3"
CASES = {
    "mounted-verso-rank": "Louis Barnet Capitaine en retraite",
    "recto-sitter": "Portrait / Alexandre Dumas / fils",
    "recto-left": ("Louis Barnet / Capitaine en retraite / à Neuilly. S. Seine / Chevalier à la legion / "
                   "d'honneur membre de / la societe des artistes / français / 1888"),
    "verso-uncertain": "Leon [?]anviller (?)",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--task", choices=("translation", "questions"), required=True)
    parser.add_argument("--case", choices=CASES)
    parser.add_argument("--execute", action="store_true", help="Run on this Mac with the already installed model")
    args = parser.parse_args()
    raw = args.manifest.read_bytes()
    if hashlib.sha256(raw).hexdigest() != MANIFEST_SHA:
        parser.error("Supply the pinned public PH4998 museum manifest.")
    inscriptions = next(field["value"] for field in json.loads(raw)["metadata"] if field["label"] == "Inscriptions")
    for key, source in CASES.items():
        if args.case and key != args.case:
            continue
        if not any(source in entry for entry in inscriptions):
            parser.error("The catalog does not contain the declared source wording.")
        result = {"case": key, "source": source, "task": args.task, "model_sha256": reading.MODEL_SHA}
        if args.execute:
            with TemporaryDirectory() as work:
                if args.task == "questions":
                    result["raw"] = reading.run_text_model(source, Path(work), reading.PROMPT, reading.CLUE_SCHEMA)
                    result["questions"], result["omitted"] = reading.quoted_clues(source, result["raw"])
                else:
                    result["raw"] = reading.run_text_model(source, Path(work), reading._TRANSLATE_PROMPT,
                                                           reading._TRANSLATE_SCHEMA)
                    try:
                        wording = reading.translated_wording(source, result["raw"])
                        result["draft"] = wording if wording.casefold() != source.casefold() else ""
                    except ValueError as exc:
                        result["declined"] = str(exc)
        print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
