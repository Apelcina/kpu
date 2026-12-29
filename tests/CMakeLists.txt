# Assembly programs: each declares its expected output and exit code in
# comments (# EXPECT-OUT: / # EXPECT-EXIT:).
file(GLOB KPU_ASM_TESTS CONFIGURE_DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/asm/*.s)
foreach(src ${KPU_ASM_TESTS})
  get_filename_component(name ${src} NAME_WE)
  add_test(NAME asm.${name}
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/run_asm_test.py
            --sim $<TARGET_FILE:kpu-sim> --work-dir ${CMAKE_CURRENT_BINARY_DIR} ${src})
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
          --sim $<TARGET_FILE:kpu-sim>)

# The simulator's generated disassembler must agree with the Python one.
add_test(NAME sim_disasm_matches_python
  COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/test_sim_trace.py
          --sim $<TARGET_FILE:kpu-sim> --work-dir ${CMAKE_CURRENT_BINARY_DIR})

# Statistics export and the report tool, against hand-computed counts.
add_test(NAME stats
  COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/test_stats.py
          --sim $<TARGET_FILE:kpu-sim>)

# Table export for docs/kpu-dashboard.xlsx, and its columns against the workbook.
add_test(NAME dashboard
  COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/test_dashboard.py
          --sim $<TARGET_FILE:kpu-sim>)

# Assembler error cases and spec validation.
add_test(NAME tools
  COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/test_tools.py)

# The committed ISA reference must match the spec. If this fails, run
# `cmake --build build --target docs` and commit the result.
add_test(NAME docs_up_to_date
  COMMAND ${CMAKE_COMMAND} -E compare_files --ignore-eol
          ${KPU_GEN_DIR}/isa-reference.md ${CMAKE_SOURCE_DIR}/docs/isa-reference.md)
