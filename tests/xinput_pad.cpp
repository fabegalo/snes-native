#include "xinput_pad.hpp"

namespace {
unsigned calls = 0;
DWORD status = ERROR_DEVICE_NOT_CONNECTED;
WORD buttons = XINPUT_GAMEPAD_A;

DWORD WINAPI sample(DWORD index, XINPUT_STATE *state) noexcept {
  ++calls;
  state->Gamepad.wButtons = buttons;
  return index == 0 ? status : ERROR_BAD_ARGUMENTS;
}
} // namespace

int main() {
  snn::XInputPad pad;
  for (unsigned t = 0; t < 1000; ++t)
    if (pad.buttons(t, sample) || calls != 1)
      return 1;

  status = ERROR_SUCCESS;
  if (pad.buttons(1000, sample) != XINPUT_GAMEPAD_A)
    return 2;
  buttons = XINPUT_GAMEPAD_B;
  if (pad.buttons(1000, sample) != XINPUT_GAMEPAD_B)
    return 3;

  status = ERROR_GEN_FAILURE;
  if (pad.buttons(1001, sample))
    return 4;
  status = ERROR_SUCCESS;
  if (pad.buttons(1002, sample) != XINPUT_GAMEPAD_B)
    return 5;

  status = ERROR_DEVICE_NOT_CONNECTED;
  if (pad.buttons(1003, sample))
    return 6;
  status = ERROR_SUCCESS;
  snn::XInputPad other;
  if (pad.buttons(2002, sample) || other.buttons(2002, sample) != XINPUT_GAMEPAD_B)
    return 7;
  return pad.buttons(2003, sample) == XINPUT_GAMEPAD_B ? 0 : 8;
}
