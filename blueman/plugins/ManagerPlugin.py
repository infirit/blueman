from typing import TYPE_CHECKING, Any

from blueman.plugins.BasePlugin import BasePlugin
from blueman.bluemantyping import ObjectPath

if TYPE_CHECKING:
    from blueman.main.Manager import Blueman


class ManagerPlugin(BasePlugin):
    def __init__(self, parent: "Blueman"):
        super().__init__()
        self.parent = parent

    def on_unload(self) -> None:
        pass

    def on_bluez_property_changed(self, object_path: ObjectPath, interface_name: str, key: str, value: Any) -> None:
        """Run when a property changes of bluez dbus object."""
        pass
