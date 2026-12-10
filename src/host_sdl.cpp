// Interactive Linux/macOS host adapter over SDL 3: the same window, 48 kHz audio pacing,
// keyboard bindings and controller-1 layout as the Win32 adapter. Hardware state is untouched.
#include "host.hpp"
#include <SDL3/SDL.h>
#include <algorithm>
#include <array>
#include <map>
#include <stdexcept>
namespace snn {
struct Host::State {
  SDL_Window *window{};
  SDL_Renderer *renderer{};
  SDL_Texture *texture{};
  SDL_AudioStream *audio{};
  SDL_Gamepad *gamepad{};
  bool started = false, closed = false;
  std::array<short, 2048> block{};
  unsigned fill = 0, textureWidth = 0, textureHeight = 0;
  std::array<bool, SDL_SCANCODE_COUNT> keys{};
  std::array<std::uint64_t, SDL_SCANCODE_COUNT> pulseUntil{};
  std::uint64_t frame = 0;
  std::map<std::string, SDL_Scancode> binding = {
      {"Up", SDL_SCANCODE_UP},     {"Down", SDL_SCANCODE_DOWN},     {"Left", SDL_SCANCODE_LEFT},
      {"Right", SDL_SCANCODE_RIGHT}, {"A", SDL_SCANCODE_X},         {"B", SDL_SCANCODE_Z},
      {"Y", SDL_SCANCODE_A},       {"X", SDL_SCANCODE_S},           {"L", SDL_SCANCODE_Q},
      {"R", SDL_SCANCODE_W},       {"Select", SDL_SCANCODE_LSHIFT}, {"Start", SDL_SCANCODE_RETURN},
      {"Reset", SDL_SCANCODE_F1}};
  bool held(SDL_Scancode code) const { return keys[code] || frame < pulseUntil[code]; }
  // Shift and Control mean either side, like the Win32 virtual keys.
  bool down(SDL_Scancode code) const {
    return held(code) || (code == SDL_SCANCODE_LSHIFT && held(SDL_SCANCODE_RSHIFT)) ||
           (code == SDL_SCANCODE_LCTRL && held(SDL_SCANCODE_RCTRL));
  }
};
static std::runtime_error sdlError(const char *what) { return std::runtime_error(std::string(what) + ": " + SDL_GetError()); }
Host::Host(bool h) : headless(h), state(std::make_unique<State>()) {
  if (h)
    return;
  if (!SDL_Init(SDL_INIT_VIDEO | SDL_INIT_AUDIO | SDL_INIT_GAMEPAD))
    throw sdlError("SDL initialization failed");
  state->started = true;
  if (!SDL_CreateWindowAndRenderer("snes-native | Original", 960, 720, SDL_WINDOW_RESIZABLE, &state->window, &state->renderer)) {
    auto e = sdlError("SDL window creation failed");
    SDL_Quit();
    throw e;
  }
  const SDL_AudioSpec spec{SDL_AUDIO_S16, 2, 48000};
  state->audio = SDL_OpenAudioDeviceStream(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, &spec, nullptr, nullptr);
  if (!state->audio || !SDL_ResumeAudioStreamDevice(state->audio)) {
    auto e = sdlError("No working audio device");
    if (state->audio)
      SDL_DestroyAudioStream(state->audio);
    SDL_DestroyRenderer(state->renderer);
    SDL_DestroyWindow(state->window);
    SDL_Quit();
    throw e;
  }
}
Host::~Host() {
  if (!state->started)
    return;
  if (state->gamepad)
    SDL_CloseGamepad(state->gamepad);
  SDL_DestroyAudioStream(state->audio);
  if (state->texture)
    SDL_DestroyTexture(state->texture);
  SDL_DestroyRenderer(state->renderer);
  SDL_DestroyWindow(state->window);
  SDL_Quit();
}
bool Host::poll() {
  if (headless)
    return true;
  auto &s = *state;
  SDL_Event e;
  while (SDL_PollEvent(&e)) {
    switch (e.type) {
    case SDL_EVENT_QUIT:
    case SDL_EVENT_WINDOW_CLOSE_REQUESTED:
      s.closed = true;
      break;
    case SDL_EVENT_KEY_DOWN:
      if (e.key.scancode < SDL_SCANCODE_COUNT) {
        s.keys[e.key.scancode] = true;
        s.pulseUntil[e.key.scancode] = s.frame + 2; // a tap shorter than a frame still reaches the game
      }
      break;
    case SDL_EVENT_KEY_UP:
      if (e.key.scancode < SDL_SCANCODE_COUNT)
        s.keys[e.key.scancode] = false;
      break;
    case SDL_EVENT_WINDOW_FOCUS_LOST:
      s.keys.fill(false);
      s.pulseUntil.fill(0);
      break;
    case SDL_EVENT_GAMEPAD_ADDED:
      if (!s.gamepad)
        s.gamepad = SDL_OpenGamepad(e.gdevice.which);
      break;
    case SDL_EVENT_GAMEPAD_REMOVED:
      if (s.gamepad && SDL_GetGamepadID(s.gamepad) == e.gdevice.which) {
        SDL_CloseGamepad(s.gamepad);
        s.gamepad = nullptr;
      }
      break;
    default:
      break;
    }
  }
  return !s.closed && !s.down(SDL_SCANCODE_ESCAPE);
}
static SDL_Scancode keyCode(const std::string &key) {
  static const std::map<std::string, SDL_Scancode> named = {
      {"Up", SDL_SCANCODE_UP},         {"Down", SDL_SCANCODE_DOWN},   {"Left", SDL_SCANCODE_LEFT},
      {"Right", SDL_SCANCODE_RIGHT},   {"Return", SDL_SCANCODE_RETURN}, {"Space", SDL_SCANCODE_SPACE},
      {"Shift", SDL_SCANCODE_LSHIFT},  {"Control", SDL_SCANCODE_LCTRL}, {"Tab", SDL_SCANCODE_TAB},
      {"Backspace", SDL_SCANCODE_BACKSPACE}};
  if (auto i = named.find(key); i != named.end())
    return i->second;
  if (key.size() == 1 && key[0] >= 'A' && key[0] <= 'Z')
    return SDL_Scancode(SDL_SCANCODE_A + (key[0] - 'A'));
  if (key.size() == 1 && key[0] >= '1' && key[0] <= '9')
    return SDL_Scancode(SDL_SCANCODE_1 + (key[0] - '1'));
  if (key == "0")
    return SDL_SCANCODE_0;
  if (key.size() >= 2 && key.size() <= 3 && key[0] == 'F' && key.find_first_not_of("0123456789", 1) == std::string::npos) {
    int n = std::stoi(key.substr(1));
    if (n >= 1 && n <= 12)
      return SDL_Scancode(SDL_SCANCODE_F1 + n - 1);
  }
  throw std::runtime_error("Unknown key in controls: " + key);
}
void Host::bind(const std::string &button, const std::string &key) { state->binding[button] = keyCode(key); }
bool Host::button(const std::string &name) {
  ++input_polls;
  if (headless)
    return false;
  // Positional layout, as the XInput map: SNES B/A/Y/X = south/east/west/north.
  static const std::map<std::string, SDL_GamepadButton> pad = {
      {"Up", SDL_GAMEPAD_BUTTON_DPAD_UP},         {"Down", SDL_GAMEPAD_BUTTON_DPAD_DOWN},
      {"Left", SDL_GAMEPAD_BUTTON_DPAD_LEFT},     {"Right", SDL_GAMEPAD_BUTTON_DPAD_RIGHT},
      {"A", SDL_GAMEPAD_BUTTON_EAST},             {"B", SDL_GAMEPAD_BUTTON_SOUTH},
      {"Y", SDL_GAMEPAD_BUTTON_WEST},             {"X", SDL_GAMEPAD_BUTTON_NORTH},
      {"L", SDL_GAMEPAD_BUTTON_LEFT_SHOULDER},    {"R", SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER},
      {"Select", SDL_GAMEPAD_BUTTON_BACK},        {"Start", SDL_GAMEPAD_BUTTON_START}};
  auto &s = *state;
  auto bound = s.binding.find(name);
  if (bound != s.binding.end() && s.down(bound->second))
    return true;
  auto mapped = pad.find(name);
  return mapped != pad.end() && s.gamepad && SDL_GetGamepadButton(s.gamepad, mapped->second);
}
void Host::video(const std::uint32_t *data, unsigned pitch, unsigned w, unsigned h) {
  width = w;
  height = h;
  pixels.resize(w * h);
  for (unsigned y = 0; y < h; y++)
    std::copy_n(reinterpret_cast<const std::uint32_t *>(reinterpret_cast<const char *>(data) + y * pitch), w,
                pixels.data() + y * w);
  ++frames;
  state->frame = frames;
  if (headless)
    return;
  auto &s = *state;
  if (!s.texture || s.textureWidth != w || s.textureHeight != h) {
    if (s.texture)
      SDL_DestroyTexture(s.texture);
    // Same memory layout as the Win32 32-bit BI_RGB DIB.
    s.texture = SDL_CreateTexture(s.renderer, SDL_PIXELFORMAT_XRGB8888, SDL_TEXTUREACCESS_STREAMING, int(w), int(h));
    if (!s.texture) {
      error = std::string("SDL texture creation failed: ") + SDL_GetError();
      s.closed = true;
      return;
    }
    SDL_SetTextureScaleMode(s.texture, SDL_SCALEMODE_NEAREST);
    s.textureWidth = w;
    s.textureHeight = h;
  }
  SDL_UpdateTexture(s.texture, nullptr, pixels.data(), int(w * 4));
  SDL_RenderClear(s.renderer);
  SDL_RenderTexture(s.renderer, s.texture, nullptr, nullptr);
  SDL_RenderPresent(s.renderer);
}
void Host::audio(short l, short r) {
  ++samples;
  if (l || r)
    ++nonzero_audio;
  if (headless)
    return;
  auto &s = *state;
  s.block[s.fill++] = l;
  s.block[s.fill++] = r;
  if (s.fill < s.block.size())
    return;
  s.fill = 0;
  // At most eight 1,024-frame blocks queued, as the waveOut adapter: audio paces the session.
  while (!s.closed && SDL_GetAudioStreamQueued(s.audio) >= int(7 * sizeof(s.block))) {
    poll();
    SDL_Delay(1);
  }
  if (!s.closed && !SDL_PutAudioStreamData(s.audio, s.block.data(), int(sizeof(s.block)))) {
    error = std::string("SDL audio submission failed: ") + SDL_GetError();
    s.closed = true;
  }
}
} // namespace snn
