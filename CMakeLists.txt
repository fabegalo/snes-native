cmake_minimum_required(VERSION 3.24)
include(scripts/windows_llvm.cmake)
project(snes-native LANGUAGES C CXX)
if(WIN32)
  file(READ "${CMAKE_CURRENT_SOURCE_DIR}/deps.lock.json" lock)
  string(JSON llvm_version GET "${lock}" llvm version)
  if(NOT CMAKE_CXX_COMPILER_ID STREQUAL "Clang" OR NOT CMAKE_CXX_COMPILER_VERSION VERSION_EQUAL llvm_version)
    message(FATAL_ERROR "Expected LLVM ${llvm_version}. Reconfigure with Ninja and --fresh.")
  endif()
endif()
if(NativeAchievements_DIR AND NOT TARGET Native::NativeAchievements)
  find_package(NativeAchievements CONFIG REQUIRED NO_DEFAULT_PATH)
endif()
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
find_package(Python3 3.10 REQUIRED COMPONENTS Interpreter)
# The version comes from Conventional Commits (scripts/compute_version.py): CI and packages write
# VERSION; a development tree computes it at configure time and marks it -dev.
execute_process(COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/scripts/compute_version.py" --current
  OUTPUT_VARIABLE SNN_VERSION OUTPUT_STRIP_TRAILING_WHITESPACE COMMAND_ERROR_IS_FATAL ANY)
set(ARES "${CMAKE_CURRENT_SOURCE_DIR}/external/ares")
set(ADAPT "${CMAKE_CURRENT_BINARY_DIR}/adapted")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
  scripts/adapt.py scripts/family_adapt.py deps.lock.json)
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/VERSION")
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS VERSION)
endif()
execute_process(COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/scripts/adapt.py"
  "${ADAPT}" COMMAND_ERROR_IS_FATAL ANY)
include_directories("${CMAKE_CURRENT_SOURCE_DIR}/src")
include_directories(SYSTEM "${ADAPT}"
  "${ARES}" "${ARES}/ares" "${ARES}/nall" "${ARES}/thirdparty")
add_compile_definitions(PROFILE_ACCURACY CORE_GB NOMINMAX _CRT_SECURE_NO_WARNINGS)
if(MSVC)
  add_compile_options(/EHsc /bigobj /W1)
endif()
if(CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wno-deprecated-declarations -Wno-deprecated-anon-enum-enum-conversion -Wno-parentheses)
endif()
# ares is written for wrapping signed arithmetic and without strict aliasing: its own build
# passes both on every platform, so the hardware and AOT code compile under the same semantics.
if(MSVC AND CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(/clang:-fwrapv /clang:-fno-strict-aliasing)
elseif(CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
  add_compile_options(-fwrapv -fno-strict-aliasing)
endif()
add_library(snn-hardware STATIC "${ARES}/nall/nall/nall.cpp"
  "${ADAPT}/ares.cpp" "${ARES}/ares/ares/memory/fixed-allocator.cpp"
  "${ARES}/libco/libco.c" "${ARES}/thirdparty/qon/qon.cpp"
  "${ADAPT}/cpu.cpp" "${ADAPT}/smp.cpp" "${ADAPT}/cartridge.cpp"
  "${ADAPT}/memory.cpp" "${ADAPT}/wdc65816.cpp" "${ADAPT}/spc700.cpp"
  "${ADAPT}/coprocessor.cpp" "${ADAPT}/slot.cpp" "${ADAPT}/gb-cpu.cpp" "${ADAPT}/gb-cartridge.cpp" "${ADAPT}/sm83.cpp")
foreach(part system controller dsp ppu ppu-performance expansion)
  if(part STREQUAL "ppu-performance")
    target_sources(snn-hardware PRIVATE "${ARES}/ares/sfc/${part}/ppu.cpp")
  else()
    target_sources(snn-hardware PRIVATE "${ARES}/ares/sfc/${part}/${part}.cpp")
  endif()
endforeach()
foreach(part system bus ppu apu)
  target_sources(snn-hardware PRIVATE "${ARES}/ares/gb/${part}/${part}.cpp")
endforeach()
target_sources(snn-hardware PRIVATE "${ARES}/ares/component/eeprom/m93lcx6/m93lcx6.cpp")
target_sources(snn-hardware PRIVATE "${ADAPT}/upd96050.cpp")
target_sources(snn-hardware PRIVATE "${ADAPT}/gsu.cpp")
foreach(part arm7tdmi hg51b)
  target_sources(snn-hardware PRIVATE "${ARES}/ares/component/processor/${part}/${part}.cpp")
endforeach()
if(WIN32)
  target_link_libraries(snn-hardware PUBLIC ws2_32 winmm ole32 shell32 shlwapi)
elseif(APPLE)
  target_link_libraries(snn-hardware PUBLIC "-framework CoreFoundation") # nall::Path
endif()
# Interactive Linux/macOS sessions use SDL 3; without it the machine runs headless only.
set(SNN_SDL3 AUTO CACHE STRING "SDL 3 host adapter on Linux/macOS: AUTO (when found), ON (require) or OFF")
set_property(CACHE SNN_SDL3 PROPERTY STRINGS AUTO ON OFF)
if(NOT WIN32 AND SNN_PREPARED AND NOT SNN_SDL3 STREQUAL "OFF")
  if(SNN_SDL3 STREQUAL "ON")
    find_package(SDL3 3.2 REQUIRED CONFIG COMPONENTS SDL3-shared)
  else()
    find_package(SDL3 3.2 QUIET CONFIG COMPONENTS SDL3-shared)
  endif()
endif()
if(SNN_PREPARED)
  file(TO_CMAKE_PATH "${SNN_PREPARED}" SNN_PREPARED)
  foreach(file cpu-guest.cpp spc-guest.cpp gb-guest.cpp dsp-guest.cpp gsu-guest.cpp)
    if(NOT EXISTS "${SNN_PREPARED}/${file}")
      message(FATAL_ERROR "Run scripts/snes.py prepare first")
    endif()
    configure_file("${SNN_PREPARED}/${file}" "${CMAKE_CURRENT_BINARY_DIR}/guest/${file}" COPYONLY)
  endforeach()
  add_executable(snn-machine src/session.cpp src/native.cpp src/host_windows.cpp
    "${CMAKE_CURRENT_BINARY_DIR}/guest/cpu-guest.cpp"
    "${CMAKE_CURRENT_BINARY_DIR}/guest/spc-guest.cpp" "${CMAKE_CURRENT_BINARY_DIR}/guest/gb-guest.cpp"
    "${CMAKE_CURRENT_BINARY_DIR}/guest/dsp-guest.cpp" "${CMAKE_CURRENT_BINARY_DIR}/guest/gsu-guest.cpp")
  if(TARGET Native::NativeAchievements)
    native_achievements_attach(snn-machine src/session.cpp)
  endif()
  target_link_libraries(snn-machine PRIVATE snn-hardware)
  target_compile_definitions(snn-machine PRIVATE SNN_VERSION="${SNN_VERSION}")
  if(WIN32)
    target_link_libraries(snn-machine PRIVATE user32 gdi32 winmm xinput9_1_0)
  elseif(SDL3_FOUND)
    target_sources(snn-machine PRIVATE src/host_sdl.cpp)
    target_compile_definitions(snn-machine PRIVATE SNN_HOST_SDL)
    target_link_libraries(snn-machine PRIVATE SDL3::SDL3-shared)
  endif()
endif()
enable_testing()
# Desktop launcher (Qt 6): a front end over scripts/snes.py that links no hardware
# or AOT code. AUTO builds it when Qt is found, so headless builds need no GUI stack.
set(SNN_LAUNCHER AUTO CACHE STRING "Desktop launcher: AUTO (when Qt 6.4+ is found), ON (require Qt) or OFF")
set_property(CACHE SNN_LAUNCHER PROPERTY STRINGS AUTO ON OFF)
# Release packages carry no launcher sources: preparation builds only the machine.
if(NOT SNN_LAUNCHER STREQUAL "OFF" AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/launcher/CMakeLists.txt")
  add_subdirectory(launcher)
endif()
add_test(NAME content-and-aot-contracts COMMAND "${Python3_EXECUTABLE}"
  "${CMAKE_CURRENT_SOURCE_DIR}/tests/contracts.py")
add_test(NAME adapter-and-media-contracts COMMAND "${Python3_EXECUTABLE}"
  "${CMAKE_CURRENT_SOURCE_DIR}/tests/family_contracts.py")
add_test(NAME static-writable-code-contracts COMMAND "${Python3_EXECUTABLE}"
  "${CMAKE_CURRENT_SOURCE_DIR}/tests/ram_aot_contracts.py")
add_test(NAME release-contracts COMMAND "${Python3_EXECUTABLE}"
  "${CMAKE_CURRENT_SOURCE_DIR}/tests/release_contracts.py")
