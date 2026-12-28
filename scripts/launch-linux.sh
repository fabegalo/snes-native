#!/bin/bash
# Qt needs system X11 libraries before the first window can open.
set -eu
root=$(cd -- "$(dirname -- "$0")" && pwd -P)
unset PYTHONHOME PYTHONPATH
export PYTHONDONTWRITEBYTECODE=1
export PATH="$root/tools/python/bin:$root/tools/cmake/bin:$root/tools:$PATH"
need_compiler=false
need_xcb=false
if ! command -v clang++ >/dev/null || ! command -v clang >/dev/null ||
   ! clang++ -std=c++20 -fsyntax-only -x c++ - <<<'#include <vector>' >/dev/null 2>&1; then
  need_compiler=true
fi
if [[ ${QT_QPA_PLATFORM:-xcb} != offscreen ]] &&
   LD_LIBRARY_PATH="$root/lib:${LD_LIBRARY_PATH:-}" /usr/bin/ldd "$root/plugins/platforms/libqxcb.so" | grep -q 'not found'; then
  need_xcb=true
fi
if $need_compiler || $need_xcb; then
  if [[ -x /usr/bin/apt-get ]]; then
    install=(/usr/bin/apt-get install --no-remove --no-install-recommends -y)
    if $need_compiler; then install+=(clang g++); fi
    if $need_xcb; then
      install+=(libgl1 libegl1 libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-randr0
                libxcb-shape0 libxcb-sync1 libxcb-xfixes0 libxcb-xkb1 libxkbcommon-x11-0 libx11-xcb1)
    fi
  elif [[ -x /usr/bin/dnf ]]; then
    install=(/usr/bin/dnf install -y)
    if $need_compiler; then install+=(clang gcc-c++); fi
    if $need_xcb; then install+=(libglvnd-glx libglvnd-egl xcb-util-cursor xcb-util-wm xcb-util-keysyms libxkbcommon-x11 libX11-xcb); fi
  elif [[ -x /usr/bin/pacman ]]; then
    install=(/usr/bin/pacman -S --needed --noconfirm)
    if $need_compiler; then install+=(clang gcc); fi
    if $need_xcb; then install+=(libglvnd xcb-util-cursor xcb-util-wm xcb-util-keysyms libxkbcommon-x11 libx11); fi
  else
    echo "Automatic setup requires APT, DNF or pacman." >&2
    exit 1
  fi
  prompt="Install missing C++ or X11 components for snes-native? (${install[*]})"
  if [[ -x /usr/bin/zenity ]]; then
    /usr/bin/zenity --question --title=snes-native --text="$prompt" || exit 1
  elif [[ -x /usr/bin/kdialog ]]; then
    /usr/bin/kdialog --yesno "$prompt" || exit 1
  elif [[ -t 0 ]]; then
    read -r -p "$prompt [y/N] " answer
    [[ $answer == [yY] ]] || exit 1
  elif [[ ! -x /usr/bin/pkexec ]]; then
    echo "An interactive authorization agent is required." >&2
    exit 1
  fi
  if [[ -x /usr/bin/pkexec ]]; then
    /usr/bin/pkexec "${install[@]}"
  elif [[ -t 0 && -x /usr/bin/sudo ]]; then
    /usr/bin/sudo "${install[@]}"
  else
    echo "An interactive authorization agent is required." >&2
    exit 1
  fi
fi
exec "$root/snes-native-ui" "$@"
