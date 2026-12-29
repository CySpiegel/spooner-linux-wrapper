#!/bin/sh
[ -d /run/systemd/system ] && udevadm control --reload 2>/dev/null
exit 0
