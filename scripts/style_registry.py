"""Central Style Registry API for AI Antigravity Video Skill.

Provides schema validation, format/channel compatibility queries, and active style resolution.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
REGISTRY_PATH = ROOT_DIR / "styles" / "registry.json"


class StyleRegistry:
    def __init__(self, registry_file: Optional[Path] = None):
        self.file_path = registry_file or REGISTRY_PATH
        self._data: Dict[str, Any] = self._load()

    def _load(self) -> Dict[str, Any]:
        if not self.file_path.exists():
            raise FileNotFoundError(f"Style registry not found at {self.file_path}")
        with open(self.file_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def reload(self) -> None:
        self._data = self._load()

    def get_all_styles(self) -> List[Dict[str, Any]]:
        return list(self._data.get("styles", []))

    def _normalize_cid(self, channel_id: Optional[str]) -> Optional[str]:
        if not channel_id:
            return None
        c = channel_id.lower().strip()
        if "backpage" in c:
            return "backpage"
        if "promptlogic" in c:
            return "promptlogic"
        return c

    def get_active_styles(
        self,
        format_type: Optional[str] = None,
        channel_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Filter active styles by format ('short'/'long') and channel ('backpage'/'promptlogic')."""
        results = []
        fmt = format_type.lower() if format_type else None
        cid = self._normalize_cid(channel_id)

        for style in self._data.get("styles", []):
            if not style.get("active", True):
                continue
            if fmt and fmt not in [f.lower() for f in style.get("supported_formats", [])]:
                continue
            if cid and cid not in [c.lower() for c in style.get("channel_compatibility", [])]:
                continue
            results.append(style)
        return results

    def get_style(self, style_id: str) -> Optional[Dict[str, Any]]:
        for style in self._data.get("styles", []):
            if style.get("style_id") == style_id:
                return style
        return None

    def get_style_ids(
        self,
        format_type: Optional[str] = None,
        channel_id: Optional[str] = None
    ) -> List[str]:
        return [s["style_id"] for s in self.get_active_styles(format_type, channel_id)]

    def is_valid_style(
        self,
        style_id: str,
        format_type: Optional[str] = None,
        channel_id: Optional[str] = None
    ) -> bool:
        style = self.get_style(style_id)
        if not style or not style.get("active", True):
            return False
        if format_type and format_type.lower() not in [f.lower() for f in style.get("supported_formats", [])]:
            return False
        cid = self._normalize_cid(channel_id)
        if cid and cid not in [c.lower() for c in style.get("channel_compatibility", [])]:
            return False
        return True


# Global singleton instance
registry = StyleRegistry()


def get_active_style_ids(format_type: Optional[str] = None, channel_id: Optional[str] = None) -> List[str]:
    return registry.get_style_ids(format_type, channel_id)


def get_style_def(style_id: str) -> Optional[Dict[str, Any]]:
    return registry.get_style(style_id)
