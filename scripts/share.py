"""Export only the reviewed project paths. Keep local and academic files private."""
from datetime import datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
FOLDER = "Transition-Network-Analysis"


def package():
    files = (ROOT / "scripts/share-files.txt").read_text(encoding="utf-8").splitlines()
    paths = []
    for name in files:
        path = ROOT / name
        if not path.is_file() or path.resolve() != path or not path.resolve().is_relative_to(ROOT):
            raise ValueError(f"Missing or redirected project file: {name}")
        paths.append(path)
    output = ROOT / "exports"
    output.mkdir(exist_ok=True)
    target = output / f"TNA-Demo-{datetime.now():%Y%m%d-%H%M%S-%f}.zip"
    with ZipFile(target, "x", ZIP_DEFLATED) as archive:
        for path in paths:
            archive.write(path, FOLDER + "/" + path.relative_to(ROOT).as_posix())
    print("Review before sharing:", target)


if __name__ == "__main__":
    package()
