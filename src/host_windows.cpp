#include "host.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <map>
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
  std::map<std::string, int> binding = {
      {"Up", VK_UP},     {"Down", VK_DOWN}, {"Left", VK_LEFT}, {"Right", VK_RIGHT},
      {"A", 'X'},        {"B", 'Z'},        {"Y", 'A'},        {"X", 'S'},
      {"L", 'Q'},        {"R", 'W'},        {"Select", VK_SHIFT}, {"Start", VK_RETURN},
      {"Reset", VK_F1}};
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
      CreateWindowW(wc.lpszClassName, L"snes-native | Original",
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
// Keyboard bindings; the XInput controller-1 layout below is fixed.
static int keyCode(const std::string &key) {
  static const std::map<std::string, int> named = {
      {"Up", VK_UP},         {"Down", VK_DOWN},   {"Left", VK_LEFT},       {"Right", VK_RIGHT},
      {"Return", VK_RETURN}, {"Space", VK_SPACE}, {"Shift", VK_SHIFT},     {"Control", VK_CONTROL},
      {"Tab", VK_TAB},       {"Backspace", VK_BACK}};
  if (auto i = named.find(key); i != named.end())
    return i->second;
  if (key.size() == 1 && ((key[0] >= 'A' && key[0] <= 'Z') || (key[0] >= '0' && key[0] <= '9')))
    return key[0];
  if (key.size() >= 2 && key.size() <= 3 && key[0] == 'F' && key.find_first_not_of("0123456789", 1) == std::string::npos) {
    int n = std::stoi(key.substr(1));
    if (n >= 1 && n <= 12)
      return VK_F1 + n - 1;
  }
  throw std::runtime_error("Unknown key in controls: " + key);
}
void Host::bind(const std::string &button, const std::string &key) { state->binding[button] = keyCode(key); }
bool Host::button(const std::string &name) {
  ++input_polls;
  if (headless)
    return false;
  static const std::map<std::string, WORD> pad = {
      {"Up", XINPUT_GAMEPAD_DPAD_UP},       {"Down", XINPUT_GAMEPAD_DPAD_DOWN},
      {"Left", XINPUT_GAMEPAD_DPAD_LEFT},   {"Right", XINPUT_GAMEPAD_DPAD_RIGHT},
      {"A", XINPUT_GAMEPAD_B},              {"B", XINPUT_GAMEPAD_A},
      {"Y", XINPUT_GAMEPAD_X},              {"X", XINPUT_GAMEPAD_Y},
      {"L", XINPUT_GAMEPAD_LEFT_SHOULDER},  {"R", XINPUT_GAMEPAD_RIGHT_SHOULDER},
      {"Select", XINPUT_GAMEPAD_BACK},      {"Start", XINPUT_GAMEPAD_START}};
  auto bound = state->binding.find(name);
  int key = bound == state->binding.end() ? 0 : bound->second;
  auto mapped = pad.find(name);
  WORD mask = mapped == pad.end() ? 0 : mapped->second;
  XINPUT_STATE gamepad{};
  return (GetForegroundWindow() == state->window && key &&
          (state->keys[key] || state->frame < state->pulseUntil[key])) ||
         (mask && XInputGetState(0, &gamepad) == ERROR_SUCCESS && (gamepad.Gamepad.wButtons & mask));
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
    // Check the preceding buffer before submission, excluding initial fill.
    if (measureTiming && samples > 1024 && (s.headers[(s.block + 7) % 8].dwFlags & WHDR_DONE))
      ++audioQueueDrains;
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
#elif !defined(SNN_HOST_SDL) // Linux/macOS without SDL 3: headless sessions only
namespace snn {
struct Host::State {};
Host::Host(bool h) : headless(h), state(std::make_unique<State>()) {
  if (!h)
    throw std::runtime_error("Interactive sessions on this host need SDL 3 (configure with SNN_SDL3=ON)");
}
Host::~Host() = default;
bool Host::poll() { return true; }
void Host::bind(const std::string &, const std::string &) {}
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
