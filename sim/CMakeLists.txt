add_executable(kpu-run
  src/main.cpp
  src/cpu.cpp
  src/memory.cpp
  src/stats.cpp
  src/trap.cpp
  ${KPU_GEN_DIR}/kpu_isa_gen.h
  ${KPU_GEN_DIR}/kpu_exec_gen.inc
  ${KPU_GEN_DIR}/kpu_stats_gen.h)

add_custom_target(kpu_build_info
  COMMAND ${CMAKE_COMMAND} -DSOURCE_DIR=${CMAKE_SOURCE_DIR} -DOUT=${KPU_GEN_DIR}/kpu_build_info.h
          -P ${CMAKE_CURRENT_SOURCE_DIR}/build_info.cmake
  BYPRODUCTS ${KPU_GEN_DIR}/kpu_build_info.h
  COMMENT "Recording the commit being built"
  VERBATIM)

add_dependencies(kpu-run kpu_gen kpu_build_info)
target_include_directories(kpu-run PRIVATE include ${KPU_GEN_DIR})
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(kpu-run PRIVATE -Wall -Wextra -Wpedantic -Wshadow -Werror)
endif()
