import logging
from collections.abc import Callable

from gi.repository import GObject, Gio, GLib

from blueman.bluez.Adapter import Adapter
from blueman.bluez.Device import Device
from blueman.bluez.errors import DBusNoSuchAdapterError
from blueman.gobject import SingletonGObjectMeta
from blueman.bluemantyping import GSignals, BtAddress, ObjectPath


class Manager(GObject.GObject, metaclass=SingletonGObjectMeta):
    __gsignals__: GSignals = {
        'adapter-added': (GObject.SignalFlags.NO_HOOKS, None, (str,)),
        'adapter-removed': (GObject.SignalFlags.NO_HOOKS, None, (str,)),
        'device-created': (GObject.SignalFlags.NO_HOOKS, None, (str,)),
        'device-removed': (GObject.SignalFlags.NO_HOOKS, None, (str,)),
        'battery-created': (GObject.SignalFlags.NO_HOOKS, None, (str,)),
        'battery-removed': (GObject.SignalFlags.NO_HOOKS, None, (str,)),
        'property-changed': (GObject.SignalFlags.NO_HOOKS, None, (str, str, str, object)),
    }

    connect_signal = GObject.GObject.connect
    disconnect_signal = GObject.GObject.disconnect

    __bus_name = 'org.bluez'

    def __init__(self) -> None:
        super().__init__()
        self._property_signal_handles: dict[tuple[str, str], int] = {}
        self._object_manager = Gio.DBusObjectManagerClient.new_for_bus_sync(
            Gio.BusType.SYSTEM, Gio.DBusObjectManagerClientFlags.DO_NOT_AUTO_START,
            self.__bus_name, '/', None, None, None)

        for dbus_object in self._object_manager.get_objects():
            self._attach_object(dbus_object)

        self._object_manager.connect("object-added", self._on_object_added)
        self._object_manager.connect("object-removed", self._on_object_removed)
        self._object_manager.connect("interface-added", self._on_interface_added)
        self._object_manager.connect("interface-removed", self._on_interface_removed)

    def _on_object_added(self, _object_manager: Gio.DBusObjectManager, dbus_object: Gio.DBusObject) -> None:
        device_proxy = dbus_object.get_interface('org.bluez.Device1')
        adapter_proxy = dbus_object.get_interface('org.bluez.Adapter1')
        battery_proxy = dbus_object.get_interface('org.bluez.Battery1')

        if adapter_proxy:
            assert isinstance(adapter_proxy, Gio.DBusProxy)
            object_path = adapter_proxy.get_object_path()
            logging.debug(f"Adapter1: {object_path}")
            self.emit('adapter-added', object_path)
        if device_proxy:
            assert isinstance(device_proxy, Gio.DBusProxy)
            object_path = device_proxy.get_object_path()
            logging.debug(f"Device1: {object_path}")
            self.emit('device-created', object_path)
        if battery_proxy:
            assert isinstance(device_proxy, Gio.DBusProxy)
            object_path = device_proxy.get_object_path()
            logging.debug(f"Battery1: {object_path}")
            self.emit('battery-created', object_path)

        self._attach_object(dbus_object)

    def _on_object_removed(self, _object_manager: Gio.DBusObjectManager, dbus_object: Gio.DBusObject) -> None:
        device_proxy = dbus_object.get_interface('org.bluez.Device1')
        adapter_proxy = dbus_object.get_interface('org.bluez.Adapter1')

        if adapter_proxy:
            assert isinstance(adapter_proxy, Gio.DBusProxy)
            object_path = adapter_proxy.get_object_path()
            logging.debug(object_path)
            self.emit('adapter-removed', object_path)
        if device_proxy:
            assert isinstance(device_proxy, Gio.DBusProxy)
            object_path = device_proxy.get_object_path()
            logging.debug(object_path)
            self.emit('device-removed', object_path)

        self._detach_object(dbus_object)

    def _on_interface_added(self, _object_manager: Gio.DBusObjectManager, dbus_object: Gio.DBusObject,
                            dbus_interface: Gio.DBusInterface) -> None:
        object_path = dbus_object.get_object_path()
        battery = dbus_object.get_interface("org.bluez.Battery1")
        if battery is not None:
            logging.debug(f"Battery1 added to {object_path}")
            self.emit('battery-created', object_path)

        if isinstance(dbus_object, Gio.DBusObjectProxy):
            self._attach_interface(dbus_object, dbus_interface)

    def _on_interface_removed(self, _object_manager: Gio.DBusObjectManager, dbus_object: Gio.DBusObject,
                              _dbus_interface: Gio.DBusInterface) -> None:
        object_path = dbus_object.get_object_path()
        battery = dbus_object.get_interface("org.bluez.Battery1")
        if battery is not None:
            logging.debug(f"Battery1 removed from {object_path}")
            self.emit('battery-removed', object_path)

    def _attach_object(self, dbus_object: Gio.DBusObject) -> None:
        if not isinstance(dbus_object, Gio.DBusObjectProxy):
            return
        for iface in dbus_object.get_interfaces():
            assert isinstance(iface, Gio.DBusProxy)
            interface_name = iface.get_interface_name()
            if interface_name in ("org.freedesktop.DBus.Properties", "org.freedesktop.DBus.Introspectable"):
                continue

            self._attach_interface(dbus_object, iface)

    def _attach_interface(self, _object_proxy: Gio.DBusObjectProxy, iface: Gio.DBusInterface) -> None:
        if not isinstance(iface, Gio.DBusProxy):
            return

        interface_name = iface.get_interface_name()
        object_path = iface.get_object_path()
        if (object_path, interface_name) in self._property_signal_handles:
            return

        sig_id = iface.connect("g-properties-changed", self._on_properties_changed)
        logging.debug(f"Attaching {interface_name} for {object_path}")
        self._property_signal_handles[(object_path, interface_name)] = sig_id

    def _detach_object(self, dbus_object: Gio.DBusObject) -> None:
        if not isinstance(dbus_object, Gio.DBusObjectProxy):
            return

        for iface in dbus_object.get_interfaces():
            assert isinstance(iface, Gio.DBusProxy)
            if iface.get_interface_name() in ("org.freedesktop.DBus.Properties", "org.freedesktop.DBus.Introspectable"):
                return
            self._detach_interface(dbus_object, iface)

    def _detach_interface(self, _object_proxy: Gio.DBusObjectProxy, iface: Gio.DBusInterface) -> None:
        if not isinstance(iface, Gio.DBusProxy):
            return
        interface_name = iface.get_interface_name()
        object_path = iface.get_object_path()
        logging.debug(f"Detaching {interface_name} for {object_path}")
        # the Gio.DBusProxy is the same object we connected to
        sig_id = self._property_signal_handles.pop((object_path, interface_name))
        iface.disconnect(sig_id)

    def _on_properties_changed(self, iface: Gio.DBusProxy, changed: GLib.Variant, invalidated: list[str]) -> None:
        changed_properties = changed.unpack()
        interface_name = iface.get_interface_name()
        object_path = iface.get_object_path()

        for key in list(changed_properties) + invalidated:
            logging.debug(f"{interface_name} | {key} | {changed_properties.get(key, None)}")
            self.emit("property-changed", object_path, interface_name, key, changed_properties.get(key, None))

    def get_adapters(self) -> list[Adapter]:
        paths = self.get_adapter_paths()
        return [Adapter(obj_path=path) for path in paths]

    def find_adapter(self, adapter_name: str | None) -> ObjectPath | None:
        '''Returns the requested adapter or the first available if name is None'''
        adapter_paths = self.get_adapter_paths()
        if not adapter_paths:
            return None

        if adapter_name is None:
            return adapter_paths[0]

        for path in adapter_paths:
            if path.endswith(adapter_name):
                return path
        return None

    def get_adapter_paths(self) -> list[ObjectPath]:
        paths: list[ObjectPath] = []
        for obj_proxy in self._object_manager.get_objects():
            proxy = obj_proxy.get_interface('org.bluez.Adapter1')
            if proxy:
                assert isinstance(proxy, Gio.DBusProxy)
                paths.append(ObjectPath(proxy.get_object_path()))
        return paths

    def get_adapter(self, pattern: str | None = None) -> Adapter:
        adapters = self.get_adapters()
        if pattern is None:
            if len(adapters):
                return adapters[0]
            else:
                raise DBusNoSuchAdapterError("No adapter(s) found")
        else:
            for adapter in adapters:
                path = adapter.get_object_path()
                if path.endswith(pattern) or adapter['Address'] == pattern:
                    return adapter
            raise DBusNoSuchAdapterError(f"No adapters found with pattern: {pattern}")

    def get_devices(self, adapter_path: ObjectPath = ObjectPath("/")) -> list[Device]:
        paths: list[ObjectPath] = []
        for obj_proxy in self._object_manager.get_objects():
            proxy = obj_proxy.get_interface('org.bluez.Device1')

            if proxy:
                assert isinstance(proxy, Gio.DBusProxy)
                object_path = ObjectPath(proxy.get_object_path())
                if object_path.startswith(adapter_path):
                    paths.append(object_path)

        return [Device(obj_path=path) for path in paths]

    def populate_devices(self, adapter_path: ObjectPath = ObjectPath("/")) -> None:
        for obj_proxy in self._object_manager.get_objects():
            # We handle adapters differently so skip them.
            if obj_proxy.get_interface("org.bluez.Adapter1") is not None:
                continue
            object_path = obj_proxy.get_object_path()
            if object_path.startswith(adapter_path):
                self._on_object_added(self._object_manager, obj_proxy)

    def find_device(self, address: BtAddress, adapter_path: ObjectPath = ObjectPath("/")) -> Device | None:
        for device in self.get_devices(adapter_path):
            if device['Address'] == address:
                return device
        return None

    def destroy(self) -> None:
        if self._object_manager:
            del self._object_manager

    @classmethod
    def watch_name_owner(
        cls,
        appeared_handler: Callable[[Gio.DBusConnection, str, str], None],
        vanished_handler: Callable[[Gio.DBusConnection, str], None],
    ) -> None:
        Gio.bus_watch_name(Gio.BusType.SYSTEM, cls.__bus_name, Gio.BusNameWatcherFlags.AUTO_START,
                           appeared_handler, vanished_handler)
