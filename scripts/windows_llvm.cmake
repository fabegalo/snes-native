if(CMAKE_HOST_WIN32)
  # Resolve before project() so even CMake's compiler probes use verified executables.
  find_package(Python3 3.10 REQUIRED COMPONENTS Interpreter)
  execute_process(COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_LIST_DIR}/bootstrap_llvm.py"
    OUTPUT_VARIABLE llvm_bin OUTPUT_STRIP_TRAILING_WHITESPACE COMMAND_ERROR_IS_FATAL ANY ENCODING UTF-8)
  foreach(lang C CXX)
    set(CMAKE_${lang}_COMPILER "${llvm_bin}/clang-cl.exe" CACHE FILEPATH "Pinned LLVM driver" FORCE)
  endforeach()
  set(CMAKE_LINKER "${llvm_bin}/lld-link.exe" CACHE FILEPATH "LLVM linker" FORCE)
  set(CMAKE_AR "${llvm_bin}/llvm-lib.exe" CACHE FILEPATH "LLVM archiver" FORCE)
  set(CMAKE_RC_COMPILER "${llvm_bin}/llvm-rc.exe" CACHE FILEPATH "LLVM resource compiler" FORCE)
  set(CMAKE_MT "${llvm_bin}/llvm-mt.exe" CACHE FILEPATH "LLVM manifest tool" FORCE)
endif()
