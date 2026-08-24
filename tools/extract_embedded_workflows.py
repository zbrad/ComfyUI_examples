"""Pull the ComfyUI "workflow" graph embedded in each example PNG/WebP.

Every image in this repo that was produced by ComfyUI's own Save Image node
carries the full node graph as embedded metadata (a PNG text chunk named
``workflow``, or an EXIF field prefixed ``workflow:`` for WebP). Dragging the
image onto the ComfyUI canvas already loads that graph — this script instead
writes it out as a standalone ``.json`` file next to a mirrored copy of the
repo layout, under ``_extracted_workflows/``, so every example (not just the
handful that already ship a raw ``.json``) can be mounted into ComfyUI's
Workflows sidebar. See ``tools/mount_into_comfyui.py`` for that second step.

Requires Pillow (already a ComfyUI dependency; run with ComfyUI's venv).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Optional

from PIL import Image

logger = logging.getLogger(__name__)

IMAGE_SUFFIXES = (".png", ".webp", ".jpg", ".jpeg")
OUTPUT_DIR_NAME = "_extracted_workflows"


@dataclass
class ExtractionSummary:
    """Counts produced by one `EmbeddedWorkflowExtractor.run()` call."""

    extracted: int = 0
    skipped_raw_json_exists: int = 0
    skipped_no_embedded_workflow: int = 0
    skipped_already_extracted: int = 0
    errors: int = 0


class EmbeddedWorkflowExtractor:
    """Extract embedded ComfyUI workflow graphs from example images.

    Walks `repo_root`, and for every PNG/WebP/JPEG that carries an embedded
    ``workflow`` graph and has no sibling raw ``.json`` of the same name,
    writes the graph to `repo_root`/`output_dir_name`/<same relative path
    with a .json suffix>.
    """

    def __init__(self, repo_root: Path, output_dir_name: str = OUTPUT_DIR_NAME) -> None:
        self._repo_root = repo_root
        self._output_dir = repo_root / output_dir_name

    def run(self) -> ExtractionSummary:
        """Extract embedded workflows for the whole repo.

        Returns:
            Counts of what happened to each candidate image.
        """
        summary = ExtractionSummary()
        for image_path in self._iter_source_images():
            target = self._target_path(image_path)
            if self._raw_json_sibling_exists(image_path):
                summary.skipped_raw_json_exists += 1
                continue
            if target.exists():
                summary.skipped_already_extracted += 1
                continue

            workflow = self._extract_workflow(image_path)
            if workflow is None:
                summary.skipped_no_embedded_workflow += 1
                continue

            try:
                self._write_workflow_json(target, workflow)
                summary.extracted += 1
            except OSError as exc:
                logger.error("Failed writing %s: %s", target, exc)
                summary.errors += 1

        return summary

    def _iter_source_images(self) -> Iterator[Path]:
        for path in sorted(self._repo_root.rglob("*")):
            if self._output_dir in path.parents:
                continue
            if ".git" in path.parts:
                continue
            if path.suffix.lower() in IMAGE_SUFFIXES and path.is_file():
                yield path

    def _raw_json_sibling_exists(self, image_path: Path) -> bool:
        return image_path.with_suffix(".json").exists()

    def _target_path(self, image_path: Path) -> Path:
        relative = image_path.relative_to(self._repo_root).with_suffix(".json")
        return self._output_dir / relative

    def _extract_workflow(self, image_path: Path) -> Optional[dict]:
        try:
            image = Image.open(image_path)
        except OSError as exc:
            logger.warning("Could not open %s: %s", image_path, exc)
            return None

        if image.format == "PNG":
            return self._extract_from_png(image)
        if image.format in ("WEBP", "JPEG"):
            return self._extract_from_exif(image)
        return None

    @staticmethod
    def _extract_from_png(image: Image.Image) -> Optional[dict]:
        raw = image.info.get("workflow")
        if not raw:
            return None
        return EmbeddedWorkflowExtractor._parse_json(raw)

    @staticmethod
    def _extract_from_exif(image: Image.Image) -> Optional[dict]:
        exif = image.getexif()
        for value in exif.values():
            text = value.decode("utf-8", "ignore") if isinstance(value, bytes) else value
            if isinstance(text, str) and text.startswith("workflow:"):
                return EmbeddedWorkflowExtractor._parse_json(text[len("workflow:") :])
        return None

    @staticmethod
    def _parse_json(raw: str) -> Optional[dict]:
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            logger.warning("Embedded workflow was not valid JSON: %s", exc)
            return None

    def _write_workflow_json(self, target: Path, workflow: dict) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(workflow, indent=2) + "\n", encoding="utf-8")

    @classmethod
    def main(cls) -> int:
        """CLI entry point: extract every embedded workflow under this repo."""
        logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
        repo_root = Path(__file__).resolve().parent.parent
        extractor = cls(repo_root)
        summary = extractor.run()
        print(
            f"extracted={summary.extracted} "
            f"skipped_raw_json_exists={summary.skipped_raw_json_exists} "
            f"skipped_already_extracted={summary.skipped_already_extracted} "
            f"skipped_no_embedded_workflow={summary.skipped_no_embedded_workflow} "
            f"errors={summary.errors}"
        )
        return 0 if summary.errors == 0 else 1


if __name__ == "__main__":
    raise SystemExit(EmbeddedWorkflowExtractor.main())
