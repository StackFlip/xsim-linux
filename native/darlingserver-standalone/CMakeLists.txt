cmake_minimum_required(VERSION 3.20)
project(xsim_darlingserver_standalone LANGUAGES C CXX)

# Build darlingserver outside Darling's source tree.
#
# Inside Darling, the top-level build supplies MIG, libsimple, rtsig.h and
# darling-config.h. This project supplies the same four things from pinned,
# unmodified upstream files, and then builds the server from DARLING_SERVER_SOURCE
# exactly as it is. It adds no sources, include paths or definitions of its own:
# everything specific to xsim lives in the darlingserver fork.
#
#   DARLING_SERVER_SOURCE   checkout of the darlingserver fork
#   BOOTSTRAP_CMDS_SOURCE   darling-bootstrap_cmds (MIG), upstream
#   DARLING_SUPPORT_SOURCE  cmake/mig.cmake, src/libsimple, src/startup/rtsig.c of darling, upstream
foreach(source IN ITEMS DARLING_SERVER_SOURCE BOOTSTRAP_CMDS_SOURCE DARLING_SUPPORT_SOURCE)
  if(NOT IS_DIRECTORY "${${source}}")
    message(FATAL_ERROR "Set ${source} to its source directory")
  endif()
endforeach()

set(APPLE_ARCH_PRIMARY x86_64)
set(APPLE_TARGET_TRIPLET_PRIMARY x86_64-apple-darwin)
add_subdirectory("${BOOTSTRAP_CMDS_SOURCE}" bootstrap)
target_compile_definitions(migcom PRIVATE DARLING)
# MIG is a Linux program which needs Mach wire types, while retaining Linux's
# libc headers. Mirror the small header selection used by Darling's SDK links.
set(mig_headers "${CMAKE_BINARY_DIR}/mig-headers")
set(xnu "${DARLING_SERVER_SOURCE}/duct-tape/xnu")
file(MAKE_DIRECTORY "${mig_headers}/sys")
foreach(header IN ITEMS mach)
  file(CREATE_LINK "${xnu}/osfmk/${header}" "${mig_headers}/${header}" SYMBOLIC)
endforeach()
file(CREATE_LINK "${xnu}/bsd/machine" "${mig_headers}/machine" SYMBOLIC)
file(CREATE_LINK "${xnu}/bsd/i386" "${mig_headers}/i386" SYMBOLIC)
file(CREATE_LINK "${xnu}/libkern/libkern" "${mig_headers}/libkern" SYMBOLIC)
foreach(header IN ITEMS _types _types.h _pthread appleapiopts.h)
  file(CREATE_LINK "${xnu}/bsd/sys/${header}" "${mig_headers}/sys/${header}" SYMBOLIC)
endforeach()
target_include_directories(migcom PRIVATE "${mig_headers}" "${xnu}/EXTERNAL_HEADERS")
include("${DARLING_SUPPORT_SOURCE}/cmake/mig.cmake")
add_subdirectory("${DARLING_SUPPORT_SOURCE}/src/libsimple" libsimple)

set(DARLING_LIBEXEC_PATH "/usr/libexec/darling" CACHE PATH "Installed Darling userland")
file(MAKE_DIRECTORY "${CMAKE_BINARY_DIR}/include")
configure_file(darling-config.h.in "${CMAKE_BINARY_DIR}/include/darling-config.h" @ONLY)
include_directories("${CMAKE_BINARY_DIR}/include")

file(MAKE_DIRECTORY "${CMAKE_BINARY_DIR}/src/startup")
add_executable(rtsig "${DARLING_SUPPORT_SOURCE}/src/startup/rtsig.c")
add_custom_command(
  OUTPUT "${CMAKE_BINARY_DIR}/src/startup/rtsig.h"
  COMMAND rtsig "${CMAKE_BINARY_DIR}/src/startup/rtsig.h"
  DEPENDS rtsig
  VERBATIM
)
add_custom_target(rtsig_h DEPENDS "${CMAKE_BINARY_DIR}/src/startup/rtsig.h")
add_subdirectory("${DARLING_SERVER_SOURCE}" server)
