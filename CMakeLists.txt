cmake_minimum_required(VERSION 3.21)
cmake_policy(SET CMP0091 NEW)

project(Eustrath VERSION 0.1.0 LANGUAGES C CXX)

include(FetchContent)
include(CTest)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# Ship a self-contained Windows executable without requiring the MSVC runtime DLLs.
if(MSVC)
    set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
endif()

option(EUSTRATH_FETCH_SDL3 "Fetch SDL3 when no SDL3 package is installed" ON)
option(EUSTRATH_FETCH_SDL3_IMAGE "Fetch SDL3_image when no package is installed" ON)

find_package(SDL3 3.4.0 CONFIG QUIET)
if(NOT TARGET SDL3::SDL3 AND EUSTRATH_FETCH_SDL3)
    set(SDL_SHARED OFF CACHE BOOL "" FORCE)
    set(SDL_STATIC ON CACHE BOOL "" FORCE)
    set(SDL_VULKAN ON CACHE BOOL "" FORCE)
    set(SDL_RENDER_VULKAN ON CACHE BOOL "" FORCE)
    set(SDL_TEST_LIBRARY OFF CACHE BOOL "" FORCE)
    set(SDL_TESTS OFF CACHE BOOL "" FORCE)
    set(SDL_EXAMPLES OFF CACHE BOOL "" FORCE)
    set(SDL_DISABLE_INSTALL ON CACHE BOOL "" FORCE)
    set(SDL_X11 ON CACHE BOOL "" FORCE)
    set(SDL_X11_XTEST OFF CACHE BOOL "" FORCE)
    set(SDL_WAYLAND OFF CACHE BOOL "" FORCE)
    set(SDL_DBUS OFF CACHE BOOL "" FORCE)
    set(SDL_ALSA ON CACHE BOOL "" FORCE)
    set(SDL_PULSEAUDIO ON CACHE BOOL "" FORCE)
    set(SDL_PIPEWIRE OFF CACHE BOOL "" FORCE)
    set(SDL_KMSDRM OFF CACHE BOOL "" FORCE)
    FetchContent_Declare(
        SDL3
        GIT_REPOSITORY https://github.com/libsdl-org/SDL.git
        GIT_TAG release-3.4.0
        GIT_SHALLOW TRUE
    )
    FetchContent_MakeAvailable(SDL3)
endif()

# SDL3 is built static. Keep this normal variable OFF while configuring SDL3_image.
set(BUILD_SHARED_LIBS OFF)

if(NOT TARGET SDL3::SDL3)
    message(FATAL_ERROR "SDL3 was not found and could not be fetched")
endif()

find_package(SDL3_image CONFIG QUIET)
if(NOT TARGET SDL3_image::SDL3_image AND EUSTRATH_FETCH_SDL3_IMAGE)
    set(SDLIMAGE_VENDORED OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_BACKEND_STB ON CACHE BOOL "" FORCE)
    set(SDLIMAGE_PNG ON CACHE BOOL "" FORCE)
    set(SDLIMAGE_BMP ON CACHE BOOL "" FORCE)
    set(SDLIMAGE_GIF OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_JPG OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_AVIF OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_JXL OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_LBM OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_PCX OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_PNM OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_QOI OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_SVG OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_TGA OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_TIF OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_WEBP OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_XCF OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_XPM OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_XV OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_SAMPLES OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_TESTS OFF CACHE BOOL "" FORCE)
    set(SDLIMAGE_INSTALL OFF CACHE BOOL "" FORCE)
    FetchContent_Declare(
        SDL3_image
        GIT_REPOSITORY https://github.com/libsdl-org/SDL_image.git
        GIT_TAG release-3.2.4
        GIT_SHALLOW TRUE
    )
    FetchContent_MakeAvailable(SDL3_image)
endif()
if(NOT TARGET SDL3_image::SDL3_image)
    message(FATAL_ERROR "SDL3_image was not found and could not be fetched")
endif()

add_library(eustrath_core
    native/src/des.cpp
    native/src/field_map.cpp
    native/src/mobility.cpp
    native/src/scenario.cpp
    native/src/stage_setup.cpp
)
target_include_directories(eustrath_core PUBLIC native/include)
target_compile_features(eustrath_core PUBLIC cxx_std_17)

if(MSVC)
    target_compile_options(eustrath_core PRIVATE /W4 /permissive-)
else()
    target_compile_options(eustrath_core PRIVATE -Wall -Wextra -Wpedantic)
endif()

add_executable(Eustrath WIN32
    native/src/main.cpp
    native/src/assets.cpp
)
target_link_libraries(Eustrath PRIVATE
    eustrath_core
    SDL3::SDL3
    SDL3_image::SDL3_image
)

if(WIN32)
    target_link_libraries(Eustrath PRIVATE mfplat mfreadwrite mfuuid ole32)
elseif(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    find_package(PkgConfig REQUIRED)
    pkg_check_modules(EUSTRATH_FFMPEG REQUIRED IMPORTED_TARGET
        libavformat libavcodec libavutil libswresample
    )
    target_link_libraries(Eustrath PRIVATE PkgConfig::EUSTRATH_FFMPEG)
else()
    message(FATAL_ERROR "Original M4A audio decoding is supported on Windows and Linux")
endif()

if(MSVC)
    target_compile_options(Eustrath PRIVATE /W4 /permissive-)
else()
    target_compile_options(Eustrath PRIVATE -Wall -Wextra -Wpedantic)
endif()

add_executable(eustrath_core_tests native/tests/core_tests.cpp)
target_link_libraries(eustrath_core_tests PRIVATE eustrath_core)

add_test(NAME eustrath_core COMMAND eustrath_core_tests)
add_test(NAME eustrath_startup COMMAND Eustrath --startup-smoke-test)
set_tests_properties(eustrath_startup PROPERTIES
    WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    set_tests_properties(eustrath_startup PROPERTIES
        ENVIRONMENT "SDL_AUDIODRIVER=dummy")
endif()

install(TARGETS Eustrath RUNTIME DESTINATION .)

# Keep the resource layout beside the executable in the installed package.
set(EUSTRATH_RESOURCE_DIRECTORIES
    Resources resources Assets assets Data data GameData
    Textures textures Texture texture Images images UI ui)
foreach(resource_directory IN LISTS EUSTRATH_RESOURCE_DIRECTORIES)
    if(IS_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/${resource_directory}")
        install(DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/${resource_directory}/"
            DESTINATION "${resource_directory}")
    endif()
endforeach()

# Also package title textures placed directly beside the executable.
set(EUSTRATH_TITLE_TEXTURES
    Title_Background.png
    Title_Start_Normal.png
    Title_Start_Highlighted.png
    Title_Continue_Normal.png
    Title_Continue_Highlighted.png
    Title_Option_Normal.png
    Title_Option_Highlighted.png
    Title_About_Normal.png
    Title_About_Highlighted.png)
foreach(title_texture IN LISTS EUSTRATH_TITLE_TEXTURES)
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${title_texture}")
        install(FILES "${CMAKE_CURRENT_SOURCE_DIR}/${title_texture}" DESTINATION .)
    endif()
endforeach()
