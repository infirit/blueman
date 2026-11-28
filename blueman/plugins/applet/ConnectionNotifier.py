import logging
from gettext import gettext as _
from typing import Any
from blueman.bluemantyping import ObjectPath

from blueman.bluez.Device import Device
from blueman.bluez.Manager import Manager
from blueman.gui.Notification import Notification, _NotificationBubble, _NotificationDialog
from blueman.plugins.AppletPlugin import AppletPlugin
from gi.repository import GLib


class ConnectionNotifier(AppletPlugin):
    __author__ = "cschramm"
    __icon__ = "bluetooth-symbolic"
    __description__ = _("Shows desktop notifications when devices get connected or disconnected.")

    _notifications: dict[ObjectPath, _NotificationBubble | _NotificationDialog] = {}
    _manager: Manager

    def on_load(self) -> None:
        self._manager = Manager()
        self._manager.connect_signal("property-changed", self._on_property_changed)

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
        if interface_name == "org.bluez.Device1":
            if key == "Connected":
                device = Device(obj_path=object_path)
                if value:
                    self._notifications[object_path] = notification = Notification(
                        device.display_name,
                        _('Connected'),
                        icon_name=device["Icon"],
                        transient=True,
                    )
                    notification.show()
                else:
                    Notification(
                        device.display_name,
                        _('Disconnected'),
                        icon_name=device["Icon"],
                        transient=True,
                    ).show()
        if interface_name == "org.bluez.Battery1":
            if object_path in self._notifications:
                notification = self._notifications.pop(object_path)
                try:
                    notification.set_message(f"{_('Connected')} {value}%")
                    notification.set_notification_icon("battery")
                except GLib.Error:
                    logging.error("Failed to update notification", exc_info=True)
