from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

Mode = Literal["pageless", "paged", "both"]
Theme = Literal["light", "dark"]
DiagramMode = Literal["auto", "capture", "off"]
WideBlockMode = Literal["scale", "landscape"]


@dataclass(frozen=True)
class Provider:
    key: str
    name: str
    color: str
    hosts: tuple[str, ...] = ()
    extractor_js: str | None = None
    tui_chip: bool = True


@dataclass(frozen=True)
class Asset:
    mime: str
    data: bytes
    alt: str = ""


@dataclass
class Message:
    role: str
    html: str
    plain: bool = False
    assets: tuple[Asset, ...] = ()
    notes: tuple[str, ...] = ()


@dataclass
class Conversation:
    title: str
    provider: str
    url: str
    messages: list[Message] = field(default_factory=list)


@dataclass(frozen=True)
class Output:
    mode: str
    path: Path
    pages: int
    size: int


@dataclass
class Result:
    title: str
    provider: str
    messages: int
    method: str
    outputs: list[Output] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class RenderOptions:
    modes: tuple[str, ...] = ("pageless", "paged")
    out_dir: Path = Path(".")
    theme: Theme = "light"
    style: Literal["compact", "report"] = "compact"
    cover: bool = False
    toc: bool = False
    diagrams: DiagramMode = "auto"
    wide_blocks: WideBlockMode = "scale"
    headed: bool = False
    raw: bool = False
    provider: str | None = None
    debug_html: bool = False

    @classmethod
    def for_mode(cls, mode: str, **kwargs) -> RenderOptions:
        modes = ("pageless", "paged") if mode == "both" else (mode,)
        return cls(modes=modes, **kwargs)


Progress = Callable[[int, str], None]
