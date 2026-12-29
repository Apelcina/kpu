cmake_minimum_required(VERSION 3.20)
project(kpu VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE RelWithDebInfo CACHE STRING "Build type" FORCE)
endif()

option(KPU_SANITIZE "Build with address and undefined-behaviour sanitizers" OFF)
if(KPU_SANITIZE)
  add_compile_options(-fsanitize=address,undefined -fno-sanitize-recover=all)
  add_link_options(-fsanitize=address,undefined)
endif()

find_package(Python3 3.9 REQUIRED COMPONENTS Interpreter)

# ---- everything generated from the ISA spec ----
set(KPU_SPEC ${CMAKE_SOURCE_DIR}/spec/kpu32.yaml)
set(KPU_GEN_DIR ${CMAKE_BINARY_DIR}/gen)
set(KPU_GEN_OUTPUTS
  ${KPU_GEN_DIR}/kpu_isa_gen.h
  ${KPU_GEN_DIR}/kpu_exec_gen.inc
  ${KPU_GEN_DIR}/isa-reference.md)
add_custom_command(
  OUTPUT ${KPU_GEN_OUTPUTS}
  COMMAND ${Python3_EXECUTABLE} ${CMAKE_SOURCE_DIR}/tools/kpu_gen.py
          --spec ${KPU_SPEC} --out-dir ${KPU_GEN_DIR}
  DEPENDS ${KPU_SPEC} ${CMAKE_SOURCE_DIR}/tools/kpu_gen.py ${CMAKE_SOURCE_DIR}/tools/kpuisa.py
          ${CMAKE_SOURCE_DIR}/tools/kpusem.py
  COMMENT "Generating ISA sources from spec/kpu32.yaml"
  VERBATIM)

set(KPU_STATS_GEN ${KPU_GEN_DIR}/kpu_stats_gen.h)
add_custom_command(
  OUTPUT ${KPU_STATS_GEN}
  COMMAND ${Python3_EXECUTABLE} ${CMAKE_SOURCE_DIR}/tools/kpu_stats_gen.py --out ${KPU_STATS_GEN}
  DEPENDS ${CMAKE_SOURCE_DIR}/spec/stats.yaml ${KPU_SPEC} ${KPU_GEN_OUTPUTS}
          ${CMAKE_SOURCE_DIR}/tools/kpu_stats_gen.py ${CMAKE_SOURCE_DIR}/tools/kpustats.py
  COMMENT "Generating statistics tables from spec/stats.yaml"
  VERBATIM)
add_custom_target(kpu_gen DEPENDS ${KPU_GEN_OUTPUTS} ${KPU_STATS_GEN})

# Refresh the committed copy of the ISA reference after editing the spec.
add_custom_target(docs
  COMMAND ${CMAKE_COMMAND} -E copy ${KPU_GEN_DIR}/isa-reference.md
          ${CMAKE_SOURCE_DIR}/docs/isa-reference.md
  DEPENDS kpu_gen
  COMMENT "Updating docs/isa-reference.md"
  VERBATIM)

add_subdirectory(sim)

include(CTest)
if(BUILD_TESTING)
  add_subdirectory(tests)
endif()
