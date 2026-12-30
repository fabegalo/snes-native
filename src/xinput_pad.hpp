#pragma once
#include <windows.h>
#include <xinput.h>

namespace snn {
// An empty XInput slot is expensive to probe. Never cache pressed buttons:
// connected pads still follow every guest read, including reads within a frame.
class XInputPad {
  ULONGLONG retryAt = 0;

public:
  WORD buttons(ULONGLONG now, decltype(&XInputGetState) read = XInputGetState) {
    if (now < retryAt)
      return 0;
    XINPUT_STATE state{};
    const auto result = read(0, &state);
    if (result == ERROR_DEVICE_NOT_CONNECTED)
      retryAt = now + 1000;
    return result == ERROR_SUCCESS ? state.Gamepad.wButtons : 0;
  }
};
} // namespace snn
