"""Provision model weights that are too large to keep in git: python -m app.cv.fetch_models

Downloads each model once from its pinned source and verifies its SHA-256; an existing file with the
right hash is left alone. The application never downloads models by itself at runtime: if a model is
missing, the features that need it report a clear "not installed" error.
"""

import hashlib
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

MODELS_DIR = Path(__file__).parent / "models"


@dataclass(frozen=True)
class ModelFile:
    name: str
    url: str
    sha256: str
    license: str


SFACE = ModelFile(
    name="face_recognition_sface_2021dec.onnx",
    # OpenCV model zoo (Git LFS media URL), pinned file; Apache-2.0 (see models/LICENSE-SFace).
    url="https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
    sha256="0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    license="Apache-2.0",
)

DOWNLOADED_MODELS = (SFACE,)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_installed(model: ModelFile) -> bool:
    path = MODELS_DIR / model.name
    return path.is_file() and sha256_of(path) == model.sha256


def fetch(model: ModelFile) -> str:
    target = MODELS_DIR / model.name
    if is_installed(model):
        return f"{model.name}: already present (sha256 verified)"
    partial = target.with_suffix(".part")
    with urllib.request.urlopen(model.url, timeout=120) as response, partial.open("wb") as out:  # noqa: S310 - fixed https URL
        while chunk := response.read(1024 * 1024):
            out.write(chunk)
    actual = sha256_of(partial)
    if actual != model.sha256:
        partial.unlink()
        raise RuntimeError(f"{model.name}: checksum mismatch (got {actual}); file discarded")
    partial.replace(target)
    return f"{model.name}: downloaded and verified ({model.license})"


def main() -> int:
    for model in DOWNLOADED_MODELS:
        try:
            print(fetch(model))
        except (OSError, RuntimeError) as exc:
            print(f"{model.name}: FAILED - {exc}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
