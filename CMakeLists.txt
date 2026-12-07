cmake_minimum_required(VERSION 3.21)

project(Eustrath VERSION 0.1.0 LANGUAGES C CXX)

include(FetchContent)
include(CTest)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

option(EUSTRATH_FETCH_SDL3 "Fetch SDL3 when no SDL3 package is installed" ON)

find_package(SDL3 CONFIG QUIET)
if(NOT TARGET SDL3::SDL3 AND EUSTRATH_FETCH_SDL3)
    set(SDL_SHARED OFF CACHE BOOL "" FORCE)
    set(SDL_STATIC ON CACHE BOOL "" FORCE)
    set(SDL_TEST_LIBRARY OFF CACHE BOOL "" FORCE)
    set(SDL_TESTS OFF CACHE BOOL "" FORCE)
    set(SDL_EXAMPLES OFF CACHE BOOL "" FORCE)
    set(SDL_DISABLE_INSTALL ON CACHE BOOL "" FORCE)
    set(SDL_X11 ON CACHE BOOL "" FORCE)
    set(SDL_WAYLAND OFF CACHE BOOL "" FORCE)
    set(SDL_DBUS OFF CACHE BOOL "" FORCE)
    set(SDL_ALSA OFF CACHE BOOL "" FORCE)
    set(SDL_PULSEAUDIO OFF CACHE BOOL "" FORCE)
    set(SDL_PIPEWIRE OFF CACHE BOOL "" FORCE)
    set(SDL_KMSDRM OFF CACHE BOOL "" FORCE)
    FetchContent_Declare(
        SDL3
        GIT_REPOSITORY https://github.com/libsdl-org/SDL.git
        GIT_TAG release-3.2.10
        GIT_SHALLOW TRUE
    )
    FetchContent_MakeAvailable(SDL3)
endif()

if(NOT TARGET SDL3::SDL3)
    message(FATAL_ERROR "SDL3 was not found and could not be fetched")
endif()

add_library(eustrath_core
    native/src/des.cpp
    native/src/field_map.cpp
    native/src/scenario.cpp
    native/src/stage_setup.cpp
    native/src/stage_setup.cpp
)
target_include_directories(eustrath_core PUBLIC native/include)
target_compile_features(eustrath_core PUBLIC cxx_std_17)

if(MSVC)
    target_compile_options(eustrath_core PRIVATE /W4 /permissive-)
else()
    target_compile_options(eustrath_core PRIVATE -Wall -Wextra -Wpedantic)
endif()

add_executable(Eustrath WIN32 native/src/main.cpp)
target_link_libraries(Eustrath PRIVATE eustrath_core SDL3::SDL3)
if(MSVC)
    target_compile_options(Eustrath PRIVATE /W4 /permissive-)
else()
    target_compile_options(Eustrath PRIVATE -Wall -Wextra -Wpedantic)
endif()

add_executable(eustrath_core_tests native/tests/core_tests.cpp)
target_link_libraries(eustrath_core_tests PRIVATE eustrath_core)

add_test(NAME eustrath_core COMMAND eustrath_core_tests)

install(TARGETS Eustrath RUNTIME DESTINATION .)
