#pragma once
#include <cstdint>
#include <filesystem>
#include <memory>
#include <string>
#include <vector>
namespace snn {
void replaceFile(const std::filesystem::path &from, const std::filesystem::path &to);
struct Host {
  Host(bool headless);
  ~Host();
  bool poll();
  bool button(const std::string &);
  void bind(const std::string &button, const std::string &key); // keyboard binding; throws on unknown key
  void video(const std::uint32_t *, unsigned pitch, unsigned w, unsigned h);
  void audio(std::int16_t left, std::int16_t right);
  std::vector<std::uint32_t> pixels;
  unsigned width = 0, height = 0;
  std::uint64_t frames = 0, samples = 0, nonzero_audio = 0, input_polls = 0;
  bool headless = false;
  bool measureTiming = false;
  std::uint64_t audioQueueDrains = 0;
  std::string error;
  struct State;
  std::unique_ptr<State> state;
};
} // namespace snn
