from gettext import gettext as _
import logging
from blueman.bluemantyping import ObjectPath
from typing import Any

from gi.repository import GLib

from blueman.bluez.Manager import Manager
from blueman.bluez.Network import Network
from blueman.gui.Notification import Notification
from blueman.plugins.AppletPlugin import AppletPlugin
from blueman.main.DBusProxies import Mechanism


class DhcpClient(AppletPlugin):
    __description__ = _("Provides a basic dhcp client for Bluetooth PAN connections.")
    __icon__ = "network-workgroup-symbolic"
    __author__ = "Walmis"
    __dbus_iface_name__ = "org.blueman.Applet.DhcpClient"

    _manager: Manager | None = None

    def on_load(self) -> None:
        self._manager = Manager()
        self._manager.connect_signal("property-changed", self._on_property_changed)

        self.querying: list[str] = []

        self._add_dbus_method("DhcpClient", ("o",), "", self.dhcp_acquire)

    def on_unload(self) -> None:
        del self._manager

    def _on_property_changed(
            self,
            _manager: Manager,
            object_path: ObjectPath,
            interface_name: str,
            key: str,
            value: Any
    ) -> None:
        if not interface_name == "org.bluez.Network1":
            return

        if key == "Interface":
            if value != "":
                self.dhcp_acquire(object_path)

    def dhcp_acquire(self, object_path: ObjectPath) -> None:
        device = Network(obj_path=object_path)["Interface"]

        if device not in self.querying:
            self.querying.append(device)
        else:
            return

        if device != "":
            def reply(_obj: Mechanism, result: str, _user_data: None) -> None:
                logging.info(result)
                Notification(_("Bluetooth Network"),
                             _("Interface %(0)s bound to IP address %(1)s") % {"0": device, "1": result},
                             icon_name="network-workgroup").show()

                self.querying.remove(device)

            def err(_obj: Mechanism, result: GLib.Error, _user_data: None) -> None:
                logging.warning(result)
                Notification(_("Bluetooth Network"), _("Failed to obtain an IP address on %s") % device,
                             icon_name="network-workgroup").show()

                self.querying.remove(device)

            Notification(_("Bluetooth Network"), _("Trying to obtain an IP address on %s\nPlease wait…" % device),
                         icon_name="network-workgroup").show()

            m = Mechanism()
            m.DhcpClient('(s)', object_path, result_handler=reply, error_handler=err, timeout=120 * 1000)
