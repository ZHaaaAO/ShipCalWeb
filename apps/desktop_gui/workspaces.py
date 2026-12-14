"""ShipCalcTools application workspace registry focusing on DNV and ABS rules."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional

@dataclass(frozen=True)
class WorkspaceSpec:
    key: str
    title: str
    menu_group: str
    module_path: Optional[str] = None
    class_name: Optional[str] = None
    existing_widget_attr: Optional[str] = None
    app_attr: Optional[str] = None
    placeholder_text: Optional[str] = None
    society: Optional[str] = None
    persistence_key: Optional[str] = None

@dataclass(frozen=True)
class MenuGroupSpec:
    label: str
    workspace_keys: tuple[str, ...]
    as_cascade: bool = True

class WorkspaceRegistry:
    def __init__(self):
        self._workspaces: dict[str, WorkspaceSpec] = {}
        self._menu_groups: list[MenuGroupSpec] = []

    def register(self, workspace: WorkspaceSpec) -> None:
        self._workspaces[workspace.key] = workspace

    def register_menu_group(self, group: MenuGroupSpec) -> None:
        self._menu_groups.append(group)

    def get(self, key: str) -> Optional[WorkspaceSpec]:
        return self._workspaces.get(key)

    def menu_groups(self) -> tuple[MenuGroupSpec, ...]:
        return tuple(self._menu_groups)

    def workspaces(self) -> tuple[WorkspaceSpec, ...]:
        return tuple(self._workspaces.values())

def create_default_workspace_registry() -> WorkspaceRegistry:
    registry = WorkspaceRegistry()
    registry.register(WorkspaceSpec(
        key="rules_dnv",
        title="DNV 船体结构计算",
        menu_group="规范体系",
        existing_widget_attr="main_container",
        society="DNV",
    ))
    registry.register(WorkspaceSpec(
        key="rules_abs",
        title="ABS 舱壁与板厚",
        menu_group="规范体系",
        module_path="apps.desktop_gui.views.abs.ui",
        class_name="BulkheadCalculatorFrame",
        app_attr="abs_bulkhead_ui",
        society="ABS",
        persistence_key="abs_bulkhead",
    ))
    registry.register_menu_group(MenuGroupSpec("规范体系", ("rules_dnv", "rules_abs"), as_cascade=False))
    return registry
