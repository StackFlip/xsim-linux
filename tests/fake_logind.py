"""Owned stand-in for the logind operations the power bridge uses, on a private bus.

Serves org.freedesktop.login1.Manager.Inhibit, Properties.Get for
InhibitDelayMaxUSec and PreparingForSleep, and emits PrepareForSleep when a
line "sleep" or "wake" arrives on stdin ("quit" ends it). Each inhibitor is the
write end of a pipe; when every copy of it is closed, the read end hangs up and
the fake reports the release. Reports go to stdout as one JSON object per line.
"""
import json
import os
import sys

import dbus
import dbus.mainloop.glib
import dbus.service
from gi.repository import GLib

MANAGER = 'org.freedesktop.login1.Manager'


def emit(**fields):
    print(json.dumps(fields), flush=True)


class Manager(dbus.service.Object):
    def __init__(self, bus):
        super().__init__(bus, '/org/freedesktop/login1')
        self.inhibitors = 0

    @dbus.service.method(MANAGER, in_signature='ssss', out_signature='h')
    def Inhibit(self, what, who, why, mode):
        self.inhibitors += 1
        number = self.inhibitors
        read_end, write_end = os.pipe()

        def released(fd, condition):
            emit(event='released', id=number)
            os.close(fd)
            return False

        GLib.unix_fd_add_full(GLib.PRIORITY_DEFAULT, read_end, GLib.IOCondition.HUP, released)
        emit(event='inhibit', id=number, what=str(what), who=str(who), why=str(why), mode=str(mode))
        descriptor = dbus.types.UnixFd(write_end)
        os.close(write_end)
        return descriptor

    @dbus.service.method('org.freedesktop.DBus.Properties', in_signature='ss', out_signature='v')
    def Get(self, interface, name):
        if interface == MANAGER and name == 'InhibitDelayMaxUSec':
            return dbus.UInt64(5000000)
        if interface == MANAGER and name == 'PreparingForSleep':
            return dbus.Boolean(False)
        raise dbus.exceptions.DBusException('no property ' + name, name='org.freedesktop.DBus.Error.UnknownProperty')

    @dbus.service.signal(MANAGER, signature='b')
    def PrepareForSleep(self, start):
        pass


def main():
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus = dbus.bus.BusConnection(os.environ['XSIM_TEST_BUS'])
    name = dbus.service.BusName('org.freedesktop.login1', bus)
    manager = Manager(bus)
    loop = GLib.MainLoop()

    def command(source, condition):
        line = sys.stdin.readline().strip()
        if line in ('sleep', 'wake'):
            manager.PrepareForSleep(line == 'sleep')
            emit(event='signal', start=line == 'sleep')
            return True
        loop.quit()
        return False

    GLib.io_add_watch(sys.stdin, GLib.IO_IN | GLib.IO_HUP, command)
    emit(event='ready', unique_name=str(bus.get_unique_name()), owner=str(name.get_name()))
    loop.run()


if __name__ == '__main__':
    main()
