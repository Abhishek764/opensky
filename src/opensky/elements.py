"""The controls on screen, read through Windows UI Automation.

The model gets a numbered list of the foreground window's buttons, fields, links
and the like next to each screenshot (`#4 button "Send" @812,640`), and can act
on a control by its number instead of guessing pixels. One cross-process call
(ElementFromHandleBuildCache with a subtree cache request) brings back the whole
tree with every property needed, so reading even a large app costs about 0.1 s.

Privacy: only the foreground window's own process is read, nothing of a password
field or anything inside one, and only controls the screenshot shows.
"""

from __future__ import annotations

import logging
import os
import sys
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger("opensky.elements")

MAX_ELEMENTS = 150  # what one prompt carries
MAX_NODES = 3000  # what one read walks
MAX_DEPTH = 40
MAX_TEXT = 60

# UIA_*ControlTypeId -> the role the model reads.
ROLES = {
    50000: "button", 50031: "button", 50004: "field", 50030: "document", 50005: "link", 50019: "tab",
    50011: "menuitem", 50029: "cell", 50007: "row", 50024: "row", 50002: "checkbox", 50013: "radio",
    50003: "combobox", 50015: "slider", 50016: "slider",
}
FIELDS = {"field", "combobox", "document"}

# UIA_*PropertyId values the one cache request holds.
BOUNDING_RECTANGLE, PROCESS_ID, CONTROL_TYPE, NAME, IS_ENABLED, AUTOMATION_ID, IS_PASSWORD = (
    30001, 30002, 30003, 30005, 30010, 30011, 30019)
CACHED = (BOUNDING_RECTANGLE, PROCESS_ID, CONTROL_TYPE, NAME, IS_ENABLED, AUTOMATION_ID, IS_PASSWORD)


@dataclass
class Node:
    """One UI Automation element as read, before any filtering."""

    control_type: int
    name: str
    automation_id: str
    enabled: bool
    password: bool
    pid: int
    rect: tuple[int, int, int, int]  # left, top, right, bottom in screen pixels
    children: list["Node"] = field(default_factory=list)
    live: Any = None  # the IUIAutomationElement, to act on


@dataclass
class Element:
    role: str
    name: str
    enabled: bool
    rect: tuple[int, int, int, int]
    live: Any = field(default=None, compare=False, repr=False)

    @property
    def center(self) -> tuple[int, int]:
        left, top, right, bottom = self.rect
        return (left + right) // 2, (top + bottom) // 2


def _text(value: str) -> str:
    return " ".join(str(value or "").split())[:MAX_TEXT]


def flatten(root: Node, pid: int, screen: tuple[int, int, int, int]) -> list[Element]:
    """The controls worth listing, in reading order: in `pid`, on `screen`, with a size, never a password field
    or anything inside one."""
    out: list[Element] = []
    stack = [root]
    while stack and len(out) < MAX_ELEMENTS:
        node = stack.pop()
        if node.password or node.pid != pid:
            continue
        stack.extend(reversed(node.children))
        role = ROLES.get(node.control_type)
        left, top, right, bottom = node.rect
        cx, cy = (left + right) // 2, (top + bottom) // 2
        visible = right > left and bottom > top and screen[0] <= cx < screen[2] and screen[1] <= cy < screen[3]
        name = _text(node.name) or _text(node.automation_id)
        if role and visible and (name or role in FIELDS):
            out.append(Element(role, name, node.enabled, node.rect, node.live))
    return out


def lines(elements: list[Element], shot) -> str:
    """The list as the model reads it, with each control's centre in screenshot pixels."""
    rows = []
    for n, el in enumerate(elements, 1):
        x, y = el.center
        sx, sy = round((x - shot.left) / shot.scale), round((y - shot.top) / shot.scale)
        name = f' "{el.name}"' if el.name else ""
        rows.append(f"#{n} {el.role}{name} @{sx},{sy}" + ("" if el.enabled else " (disabled)"))
    return "\n".join(rows)


def describe(el: Element) -> str:
    return f'{el.role} "{el.name}"' if el.name else el.role


class Reader:
    """Reads the foreground window's controls, and acts on them, through UI Automation (Windows only)."""

    def __init__(self) -> None:
        from comtypes.client import CreateObject, GetModule

        self.uia_mod = GetModule("UIAutomationCore.dll")
        self.uia = CreateObject(self.uia_mod.CUIAutomation, interface=self.uia_mod.IUIAutomation)
        self.cache = self.uia.CreateCacheRequest()
        for prop in CACHED:
            self.cache.AddProperty(prop)
        self.cache.TreeScope = self.uia_mod.TreeScope_Subtree
        self.cache.TreeFilter = self.uia.ControlViewCondition

    def read(self, screen: tuple[int, int, int, int]) -> list[Element]:
        import ctypes

        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if not hwnd:
            return []
        pid = ctypes.c_ulong()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in (os.getpid(), os.getppid()):  # OpenSky's own window
            return []
        root = self.uia.ElementFromHandleBuildCache(hwnd, self.cache)
        budget = [MAX_NODES]
        return flatten(self._node(root, 0, budget), pid.value, screen)

    def _node(self, e, depth: int, budget: list[int]) -> Node:
        budget[0] -= 1
        r = e.CachedBoundingRectangle
        node = Node(e.CachedControlType, e.CachedName or "", e.CachedAutomationId or "", bool(e.CachedIsEnabled),
                    bool(e.CachedIsPassword), e.CachedProcessId, (r.left, r.top, r.right, r.bottom), live=e)
        if node.password or depth >= MAX_DEPTH:
            return node
        kids = e.GetCachedChildren()
        for i in range(kids.Length if kids else 0):
            if budget[0] <= 0:
                break
            node.children.append(self._node(kids.GetElement(i), depth + 1, budget))
        return node


def make_reader() -> Reader | None:
    """A reader on Windows with comtypes installed; None elsewhere, and the model works from pixels alone."""
    if sys.platform != "win32":
        return None
    try:
        return Reader()
    except Exception:
        log.warning("UI Automation is not available; the model works from the screenshot alone", exc_info=True)
        return None
