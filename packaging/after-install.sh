#!/bin/sh
# Key presses work at once, without logging out. In a container or image build there is nothing to do.
if [ -d /run/systemd/system ]; then
  modprobe uinput 2>/dev/null || true
  udevadm control --reload 2>/dev/null || true
  udevadm trigger --subsystem-match=misc --sysname-match=uinput 2>/dev/null || true
fi
exit 0
