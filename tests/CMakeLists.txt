# Programs that check themselves: each declares its expected output and exit code in
# comments (see tools/kpuprog.py).
foreach(kind asm bench)
  set(dir ${CMAKE_CURRENT_SOURCE_DIR}/asm)
  if(kind STREQUAL "bench")
    set(dir ${CMAKE_SOURCE_DIR}/bench)
  endif()
  file(GLOB sources CONFIGURE_DEPENDS ${dir}/*.s)
  foreach(src ${sources})
    get_filename_component(name ${src} NAME_WE)
    add_test(NAME ${kind}.${name}
      COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/run_asm_test.py
              --sim $<TARGET_FILE:kpu-run> --work-dir ${CMAKE_CURRENT_BINARY_DIR}/${kind} ${src})
  endforeach()
endforeach()

# Encode -> decode -> disassemble -> re-assemble every instruction.
add_test(NAME roundtrip
  COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/test_roundtrip.py)

# Compare the tools with encodings worked out by hand, independent of the spec.
add_test(NAME golden_encodings
  COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/test_golden.py)

# No instruction may go unexecuted by the programs above.
add_test(NAME instruction_coverage
  COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/test_coverage.py
          --sim $<TARGET_FILE:kpu-run>)

# The simulator's generated disassembler must agree with the Python one.
add_test(NAME sim_disasm_matches_python
  COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/test_sim_trace.py
          --sim $<TARGET_FILE:kpu-run> --work-dir ${CMAKE_CURRENT_BINARY_DIR})

# Statistics export and the report tool, against hand-computed counts.
add_test(NAME stats
  COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/test_stats.py
          --sim $<TARGET_FILE:kpu-run>)

# Comparison workbook and reports. Skipped if openpyxl is not installed.
add_test(NAME compare
  COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/test_compare.py
          --sim $<TARGET_FILE:kpu-run>)
set_tests_properties(compare PROPERTIES SKIP_RETURN_CODE 77)

# The results the benchmarks expect, against a separate calculation.
add_test(NAME bench_results
  COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/test_bench_results.py)

# Assembler error cases and spec validation.
add_test(NAME tools
  COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/test_tools.py)

# The committed ISA reference must match the spec. If this fails, run
# `cmake --build build --target docs` and commit the result.
add_test(NAME docs_up_to_date
  COMMAND ${CMAKE_COMMAND} -E compare_files --ignore-eol
          ${KPU_GEN_DIR}/isa-reference.md ${CMAKE_SOURCE_DIR}/docs/isa-reference.md)
