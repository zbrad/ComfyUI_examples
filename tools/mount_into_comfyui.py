"""Symlink this repo's example workflows into a ComfyUI checkout's sidebar.

ComfyUI's "Workflows" panel lists whatever `.json` files live under
`<comfyui>/user/<user>/workflows/` (walked with `os.walk`, symlinks to
directories are *not* followed — only symlinks to individual files work).
This script creates one real mirror directory per example category and
symlinks each workflow `.json` into it — both the repo's own raw `.json`
files and the ones produced by `extract_embedded_workflows.py` — so opening
ComfyUI shows every example, organized the same way the repo is.

Because these are symlinks, editing an example in ComfyUI and hitting Save
writes back into this checkout: commit that as a checkpoint, or `git diff`
to see what changed. Re-run this script any time (after `git pull`, or after
re-running the extractor) to add new files and prune ones that were removed
upstream; it never touches a target path that isn't a symlink it manages.
"""

from __future__ import annotations

import argparse
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

logger = logging.getLogger(__name__)

EXTRACTED_DIR_NAME = "_extracted_workflows"
DEFAULT_SUBFOLDER_NAME = "examples"
DEFAULT_COMFYUI_USER = "default"


@dataclass
class MountSummary:
    """Counts produced by one `ComfyUIWorkflowMounter.run()` call."""

    linked: int = 0
    already_linked: int = 0
    pruned: int = 0
    skipped_foreign_path: int = 0


class ComfyUIWorkflowMounter:
    """Mirror this repo's example workflow JSON files into ComfyUI as symlinks.

    Reads from `examples_root` (a ComfyUI_examples checkout, including its
    `_extracted_workflows/` output) and writes symlinks under
    `comfyui_root`/user/`comfyui_user`/workflows/`subfolder_name`/.
    """

    def __init__(
        self,
        examples_root: Path,
        comfyui_root: Path,
        comfyui_user: str = DEFAULT_COMFYUI_USER,
        subfolder_name: str = DEFAULT_SUBFOLDER_NAME,
    ) -> None:
        self._examples_root = examples_root
        self._extracted_root = examples_root / EXTRACTED_DIR_NAME
        self._mount_root = (
            comfyui_root / "user" / comfyui_user / "workflows" / subfolder_name
        )

    def run(self) -> MountSummary:
        """Create/refresh symlinks, then prune ones whose source is gone.

        Returns:
            Counts of what happened to each managed symlink.
        """
        summary = MountSummary()
        self._mount_root.mkdir(parents=True, exist_ok=True)

        for source in self._iter_source_workflows():
            target = self._mount_root / source.relative_to(self._source_base(source))
            if self._link(source, target):
                summary.linked += 1
            else:
                summary.already_linked += 1

        summary.pruned = self._prune_stale_links()
        return summary

    def _iter_source_workflows(self) -> Iterator[Path]:
        for base in (self._examples_root, self._extracted_root):
            if not base.is_dir():
                continue
            for path in sorted(base.rglob("*.json")):
                if base is self._examples_root and self._extracted_root in path.parents:
                    continue
                yield path

    def _source_base(self, source: Path) -> Path:
        return (
            self._extracted_root
            if self._extracted_root in source.parents
            else self._examples_root
        )

    def _link(self, source: Path, target: Path) -> bool:
        """Ensure `target` is a symlink to `source`. Returns True if created."""
        if target.is_symlink() and target.resolve() == source.resolve():
            return False
        if target.exists() and not target.is_symlink():
            logger.warning("Leaving non-symlink file alone: %s", target)
            return False

        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_symlink():
            target.unlink()
        target.symlink_to(source)
        return True

    def _prune_stale_links(self) -> int:
        pruned = 0
        for path in sorted(self._mount_root.rglob("*")):
            if path.is_symlink() and not path.resolve().exists():
                logger.info("Pruning stale symlink: %s", path)
                path.unlink()
                pruned += 1
        self._prune_empty_dirs()
        return pruned

    def _prune_empty_dirs(self) -> None:
        for path in sorted(self._mount_root.rglob("*"), reverse=True):
            if path.is_dir() and not any(path.iterdir()):
                path.rmdir()

    @classmethod
    def main(cls) -> int:
        """CLI entry point. See module docstring for what this does."""
        logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument(
            "comfyui_root",
            type=Path,
            help="Path to the ComfyUI checkout to mount examples into.",
        )
        parser.add_argument(
            "--comfyui-user",
            default=DEFAULT_COMFYUI_USER,
            help=f"ComfyUI user profile folder name (default: {DEFAULT_COMFYUI_USER}).",
        )
        args = parser.parse_args()

        examples_root = Path(__file__).resolve().parent.parent
        mounter = cls(examples_root, args.comfyui_root.resolve(), args.comfyui_user)
        summary = mounter.run()
        print(
            f"linked={summary.linked} already_linked={summary.already_linked} "
            f"pruned={summary.pruned}"
        )
        return 0


if __name__ == "__main__":
    raise SystemExit(ComfyUIWorkflowMounter.main())
