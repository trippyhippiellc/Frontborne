cmake_minimum_required(VERSION 3.20)
project(Frontborne VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release CACHE STRING "" FORCE)
endif()

option(FRONTBORNE_BUILD_CLIENT "Build the SDL3 + OpenGL 3.3 client" ON)
option(FRONTBORNE_BUILD_TESTS "Build the headless tests" ON)
option(FRONTBORNE_SDL_HEADLESS "Build SDL3 without windowing (compile check on headless machines)" OFF)

find_package(Threads REQUIRED)

function(frontborne_warnings target)
    if(MSVC)
        target_compile_options(${target} PRIVATE /W4 /utf-8)
    else()
        target_compile_options(${target} PRIVATE -Wall -Wextra)
    endif()
endfunction()

# --- shared rules, protocol, networking, client network layer -----------------
add_library(frontborne_common STATIC
    src/common/map.cpp
    src/common/net.cpp
    src/common/game.cpp
    src/client/net_client.cpp
)
target_include_directories(frontborne_common PUBLIC src)
target_link_libraries(frontborne_common PUBLIC Threads::Threads)
if(WIN32)
    target_link_libraries(frontborne_common PUBLIC ws2_32)
endif()
frontborne_warnings(frontborne_common)

# --- authoritative server ------------------------------------------------------
add_library(frontborne_server STATIC src/server/server.cpp)
target_link_libraries(frontborne_server PUBLIC frontborne_common)
frontborne_warnings(frontborne_server)

add_executable(frontborne-server src/server/main.cpp)
target_link_libraries(frontborne-server PRIVATE frontborne_server)
frontborne_warnings(frontborne-server)

# --- headless bot ---------------------------------------------------------------
add_executable(frontborne-bot src/bot/main.cpp)
target_link_libraries(frontborne-bot PRIVATE frontborne_common)
frontborne_warnings(frontborne-bot)

# --- SDL3 + OpenGL 3.3 client --------------------------------------------------
if(FRONTBORNE_BUILD_CLIENT)
    find_package(SDL3 3.2 CONFIG QUIET)
    if(TARGET SDL3::SDL3-static)
        set(FB_SDL_TARGET SDL3::SDL3-static)
    elseif(TARGET SDL3::SDL3)
        set(FB_SDL_TARGET SDL3::SDL3)
    else()
        include(FetchContent)
        set(SDL_SHARED OFF CACHE BOOL "" FORCE)
        set(SDL_STATIC ON CACHE BOOL "" FORCE)
        set(SDL_TEST_LIBRARY OFF CACHE BOOL "" FORCE)
        set(SDL_TESTS OFF CACHE BOOL "" FORCE)
        set(SDL_EXAMPLES OFF CACHE BOOL "" FORCE)
        set(SDL_INSTALL OFF CACHE BOOL "" FORCE)
        if(FRONTBORNE_SDL_HEADLESS)
            set(SDL_UNIX_CONSOLE_BUILD ON CACHE BOOL "" FORCE)
        endif()
        # Set FRONTBORNE_SDL3_SOURCE to a local SDL3 source tree to build offline.
        if(FRONTBORNE_SDL3_SOURCE)
            FetchContent_Declare(SDL3 SOURCE_DIR "${FRONTBORNE_SDL3_SOURCE}")
        else()
            FetchContent_Declare(SDL3
                URL https://github.com/libsdl-org/SDL/releases/download/release-3.4.22/SDL3-3.4.22.tar.gz
                DOWNLOAD_EXTRACT_TIMESTAMP TRUE
            )
        endif()
        FetchContent_MakeAvailable(SDL3)
        if(TARGET SDL3-static)
            set(FB_SDL_TARGET SDL3-static)
        else()
            set(FB_SDL_TARGET SDL3::SDL3)
        endif()
    endif()

    add_executable(frontborne-client
        src/client/main.cpp
        src/client/renderer.cpp
        src/client/gl33.cpp
    )
    target_link_libraries(frontborne-client PRIVATE frontborne_common ${FB_SDL_TARGET})
    frontborne_warnings(frontborne-client)
    target_compile_definitions(frontborne-client PRIVATE SDL_MAIN_HANDLED)
endif()

# --- tests ---------------------------------------------------------------------
if(FRONTBORNE_BUILD_TESTS)
    enable_testing()

    add_executable(frontborne_test_core tests/test_core.cpp)
    target_link_libraries(frontborne_test_core PRIVATE frontborne_common)
    frontborne_warnings(frontborne_test_core)
    add_test(NAME core COMMAND frontborne_test_core)

    add_executable(frontborne_test_match tests/test_match.cpp)
    target_link_libraries(frontborne_test_match PRIVATE frontborne_server)
    frontborne_warnings(frontborne_test_match)
    add_test(NAME match COMMAND frontborne_test_match)
endif()
