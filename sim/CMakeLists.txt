add_executable(kpu-sim
  src/main.cpp
  src/cpu.cpp
  src/memory.cpp
  src/stats.cpp
  src/trap.cpp
  ${KPU_GEN_DIR}/kpu_isa_gen.h
  ${KPU_GEN_DIR}/kpu_exec_gen.inc)
add_dependencies(kpu-sim kpu_gen)
target_include_directories(kpu-sim PRIVATE include ${KPU_GEN_DIR})
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(kpu-sim PRIVATE -Wall -Wextra -Wpedantic -Wshadow -Werror)
endif()
