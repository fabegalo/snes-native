#include "host.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <stdexcept>
#include <thread>
#ifdef _WIN32
#include <windows.h>
#include <mmsystem.h>
#include <xinput.h>
namespace snn {
struct Host::State {
  HWND window{};
  HWAVEOUT audio{};
  std::array<WAVEHDR, 8> headers{};
  std::array<std::array<short, 2048>, 8> blocks{};
  unsigned block = 0, fill = 0;
  bool closed = false;
  std::array<bool, 256> keys{};
  std::array<std::uint64_t, 256> pulseUntil{};
  std::uint64_t frame = 0;
};
static LRESULT CALLBACK windowProc(HWND w, UINT m, WPARAM p, LPARAM l) {
  auto *s = reinterpret_cast<Host::State *>(GetWindowLongPtrW(w, GWLP_USERDATA));
  if (m == WM_NCCREATE) {
    s = static_cast<Host::State *>(reinterpret_cast<CREATESTRUCTW *>(l)->lpCreateParams);
    SetWindowLongPtrW(w, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(s));
  }
  if (s && m == WM_KEYDOWN && p < 256) {
    s->keys[p] = true;
    s->pulseUntil[p] = s->frame + 2;
    return 0;
  }
  if (s && m == WM_KEYUP && p < 256) {
    s->keys[p] = false;
    return 0;
  }
  if (s && m == WM_KILLFOCUS) {
    s->keys.fill(false);
    s->pulseUntil.fill(0);
  }
  if (m == WM_CLOSE) {
    DestroyWindow(w);
    return 0;
  }
  if (m == WM_DESTROY) {
    if (s)
      s->closed = true;
    PostQuitMessage(0);
    return 0;
  }
  return DefWindowProcW(w, m, p, l);
}
Host::Host(bool h) : headless(h), state(std::make_unique<State>()) {
  if (h)
    return;
  WNDCLASSW wc{};
  wc.lpfnWndProc = windowProc;
  wc.hInstance = GetModuleHandleW(nullptr);
  wc.lpszClassName = L"snes-native";
  wc.hCursor = LoadCursorW(nullptr, MAKEINTRESOURCEW(32512));
  RegisterClassW(&wc);
  state->window =
      CreateWindowW(wc.lpszClassName, L"snes-native | Original | arrows, Z/X/A/S, Q/W, Enter",
                    WS_OVERLAPPEDWINDOW | WS_VISIBLE, CW_USEDEFAULT, CW_USEDEFAULT, 960, 720,
                    nullptr, nullptr, wc.hInstance, state.get());
  if (!state->window)
    throw std::runtime_error("CreateWindow failed");
  SetWindowPos(state->window, HWND_TOP, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW);
  WAVEFORMATEX f{};
  f.wFormatTag = WAVE_FORMAT_PCM;
  f.nChannels = 2;
  f.nSamplesPerSec = 48000;
  f.wBitsPerSample = 16;
  f.nBlockAlign = 4;
  f.nAvgBytesPerSec = 192000;
  if (waveOutOpen(&state->audio, WAVE_MAPPER, &f, 0, 0, CALLBACK_NULL) != MMSYSERR_NOERROR)
  {
    DestroyWindow(state->window);
    throw std::runtime_error("No working waveOut audio device");
  }
}
Host::~Host() {
  if (state->audio) {
    waveOutReset(state->audio);
    for (auto &h : state->headers)
      if (h.dwFlags & WHDR_PREPARED)
        waveOutUnprepareHeader(state->audio, &h, sizeof(h));
    waveOutClose(state->audio);
  }
  if (state->window && IsWindow(state->window))
    DestroyWindow(state->window);
}
bool Host::poll() {
  if (headless)
    return true;
  MSG msg;
  while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
    if (msg.message == WM_QUIT)
      state->closed = true;
    TranslateMessage(&msg);
    DispatchMessageW(&msg);
  }
  return !state->closed && !state->keys[VK_ESCAPE] && state->frame >= state->pulseUntil[VK_ESCAPE];
}
bool Host::button(const std::string &name) {
  ++input_polls;
  if (headless)
    return false;
  int key = 0;
  WORD mask = 0;
  if (name == "Up") {
    key = VK_UP;
    mask = XINPUT_GAMEPAD_DPAD_UP;
  }
  if (name == "Down") {
    key = VK_DOWN;
    mask = XINPUT_GAMEPAD_DPAD_DOWN;
  }
  if (name == "Left") {
    key = VK_LEFT;
    mask = XINPUT_GAMEPAD_DPAD_LEFT;
  }
  if (name == "Right") {
    key = VK_RIGHT;
    mask = XINPUT_GAMEPAD_DPAD_RIGHT;
  }
  if (name == "A") {
    key = 'X';
    mask = XINPUT_GAMEPAD_B;
  }
  if (name == "B") {
    key = 'Z';
    mask = XINPUT_GAMEPAD_A;
  }
  if (name == "Y") {
    key = 'A';
    mask = XINPUT_GAMEPAD_X;
  }
  if (name == "X") {
    key = 'S';
    mask = XINPUT_GAMEPAD_Y;
  }
  if (name == "L") {
    key = 'Q';
    mask = XINPUT_GAMEPAD_LEFT_SHOULDER;
  }
  if (name == "R") {
    key = 'W';
    mask = XINPUT_GAMEPAD_RIGHT_SHOULDER;
  }
  if (name == "Select") {
    key = VK_SHIFT;
    mask = XINPUT_GAMEPAD_BACK;
  }
  if (name == "Start") {
    key = VK_RETURN;
    mask = XINPUT_GAMEPAD_START;
  }
  if (name == "Reset")
    key = VK_F1;
  XINPUT_STATE pad{};
  return (GetForegroundWindow() == state->window && key &&
          (state->keys[key] || state->frame < state->pulseUntil[key])) ||
         (XInputGetState(0, &pad) == ERROR_SUCCESS && (pad.Gamepad.wButtons & mask));
}
void Host::video(const std::uint32_t *data, unsigned pitch, unsigned w, unsigned h) {
  width = w;
  height = h;
  pixels.resize(w * h);
  for (unsigned y = 0; y < h; y++)
    std::copy_n(
        reinterpret_cast<const std::uint32_t *>(reinterpret_cast<const char *>(data) + y * pitch),
        w, pixels.data() + y * w);
  ++frames;
  state->frame = frames;
  if (headless)
    return;
  RECT rc;
  GetClientRect(state->window, &rc);
  BITMAPINFO bi{};
  bi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
  bi.bmiHeader.biWidth = w;
  bi.bmiHeader.biHeight = -(int)h;
  bi.bmiHeader.biPlanes = 1;
  bi.bmiHeader.biBitCount = 32;
  bi.bmiHeader.biCompression = BI_RGB;
  HDC dc = GetDC(state->window);
  StretchDIBits(dc, 0, 0, rc.right, rc.bottom, 0, 0, w, h, pixels.data(), &bi, DIB_RGB_COLORS,
                SRCCOPY);
  ReleaseDC(state->window, dc);
}
void Host::audio(short l, short r) {
  ++samples;
  if (l || r)
    ++nonzero_audio;
  if (headless)
    return;
  auto &s = *state;
  auto &hdr = s.headers[s.block];
  if (s.fill == 0) {
    while ((hdr.dwFlags & WHDR_INQUEUE) && !s.closed) {
      poll();
      std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    if (s.closed)
      return;
    if (hdr.dwFlags & WHDR_PREPARED)
      waveOutUnprepareHeader(s.audio, &hdr, sizeof(hdr));
  }
  s.blocks[s.block][s.fill++] = l;
  s.blocks[s.block][s.fill++] = r;
  if (s.fill == 2048) {
    hdr = {};
    hdr.lpData = reinterpret_cast<char *>(s.blocks[s.block].data());
    hdr.dwBufferLength = 4096;
    if (waveOutPrepareHeader(s.audio, &hdr, sizeof(hdr)) ||
        waveOutWrite(s.audio, &hdr, sizeof(hdr))) {
      error = "waveOut submission failed";
      s.closed = true;
      return;
    }
    s.block = (s.block + 1) % 8;
    s.fill = 0;
  }
}
} // namespace snn
#else
namespace snn {
struct Host::State {};
Host::Host(bool h) : headless(h), state(std::make_unique<State>()) {
  if (!h)
    throw std::runtime_error("Interactive host is currently Windows only");
}
Host::~Host() = default;
bool Host::poll() { return true; }
bool Host::button(const std::string &) {
  ++input_polls;
  return false;
}
void Host::video(const std::uint32_t *d, unsigned p, unsigned w, unsigned h) {
  width = w;
  height = h;
  pixels.resize(w * h);
  for (unsigned y = 0; y < h; y++)
    std::copy_n((const unsigned *)((const char *)d + y * p), w, pixels.data() + y * w);
  ++frames;
}
void Host::audio(short l, short r) {
  ++samples;
  if (l || r)
    ++nonzero_audio;
}
} // namespace snn
#endif

void snn::replaceFile(const std::filesystem::path &from, const std::filesystem::path &to) {
#ifdef _WIN32
  if (!MoveFileExW(from.c_str(), to.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH))
    throw std::runtime_error("Backup RAM atomic replacement failed");
#else
  std::filesystem::rename(from, to);
#endif
}
