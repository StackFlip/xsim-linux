cmake_minimum_required(VERSION 3.20)
project(xsim_darlingserver LANGUAGES C CXX)
option(XSIM_DORMANT_SERVER_COMPONENTS "Build reviewed dormant server components without enabling policy effects" OFF)

# Build only Darling's Linux kernel server, using the official release sources.
# The Mach-O loader and userland remain supplied by the release packages.
foreach(source IN ITEMS DARLING_SERVER_SOURCE BOOTSTRAP_CMDS_SOURCE DARLING_SUPPORT_SOURCE)
  if(NOT IS_DIRECTORY "${${source}}")
    message(FATAL_ERROR "Set ${source} to its prepared source directory")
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
target_include_directories(darlingserver_duct_tape PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/..")
target_include_directories(darlingserver PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/..")
target_sources(darlingserver_duct_tape PRIVATE eventlink-traps.c bank-voucher.c activity.c proc-identity.c mach-aux.c credential-state.c thread-credentials.c proc-short-bsd.c startup-audit.c)
target_sources(darlingserver PRIVATE proc-identity.cpp proc-short-bsd.cpp)
if(XSIM_DORMANT_SERVER_COMPONENTS)
  foreach(component IN ITEMS thread-policy-linux fresh-launch policy-admission policy-target received-rights)
    set(component_source "${DARLING_SERVER_SOURCE}/src/${component}.cpp")
    if(NOT EXISTS "${component_source}")
      message(FATAL_ERROR "Prepare the reviewed dormant sources before enabling XSIM_DORMANT_SERVER_COMPONENTS: ${component_source}")
    endif()
    target_sources(darlingserver PRIVATE "${component_source}")
  endforeach()
  if(NOT EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/../xsim-task-policy.h")
    message(FATAL_ERROR "The reviewed xsim-task-policy.h is required")
  endif()
endif()

if(DEFINED XSIM_STARTUP_LOADER_SHA256)
  target_compile_definitions(darlingserver PRIVATE XSIM_STARTUP_LOADER_SHA256="${XSIM_STARTUP_LOADER_SHA256}")
endif()

if(DEFINED XSIM_MAIN_VERDICT_HEADER)
  target_compile_definitions(darlingserver PRIVATE XSIM_MAIN_VERDICT_HEADER="${XSIM_MAIN_VERDICT_HEADER}")
endif()
