cmake_minimum_required(VERSION 3.16)

project(X19Thruster LANGUAGES CXX)

set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

find_package(Eigen3 REQUIRED NO_MODULE)
# CONFIG (not the legacy FindProtobuf.cmake MODULE) - modern protobuf (22+)
# depends on Abseil, and only the vendor's own protobuf-config.cmake
# correctly declares that as a transitive link dependency. MODULE mode
# finds libprotobuf fine but silently drops the Abseil symbols it needs,
# which fails at link time, not configure time - easy to miss.
find_package(protobuf CONFIG REQUIRED)
find_package(PkgConfig REQUIRED)
pkg_check_modules(ZMQ REQUIRED libzmq)

set(PROTO_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../../protocols/cpp")

# Mapping library.
# Add new mapping implementation files here.
add_library(thrust_mapping STATIC
    thrust.mapping.cpp
)

target_compile_features(thrust_mapping PUBLIC cxx_std_17)

set_target_properties(thrust_mapping PROPERTIES
    CXX_EXTENSIONS OFF
)

target_include_directories(thrust_mapping PUBLIC
    "${CMAKE_CURRENT_SOURCE_DIR}"
)

target_link_libraries(thrust_mapping PUBLIC
    Eigen3::Eigen
)

# Interactive mapping test.
# Each program containing main() gets its own executable target.
add_executable(thrust_test
    thrust.test.cpp
)

target_link_libraries(thrust_test PRIVATE
    thrust_mapping
)

# thrust_control - subscribes to ThrustCommand, publishes ThrusterCommand.
# Portable (ZMQ + protobuf only) - builds on any platform.
add_executable(thrust_control
    thrust.control.cpp
    "${PROTO_DIR}/telemetry.pb.cc"
)

target_compile_features(thrust_control PUBLIC cxx_std_17)

target_include_directories(thrust_control PRIVATE
    "${PROTO_DIR}"
    ${ZMQ_INCLUDE_DIRS}
)

target_link_directories(thrust_control PRIVATE ${ZMQ_LIBRARY_DIRS})

target_link_libraries(thrust_control PRIVATE
    thrust_mapping
    protobuf::libprotobuf
    ${ZMQ_LIBRARIES}
)

# Enable useful compiler warnings for these targets.
if(CMAKE_CXX_COMPILER_ID MATCHES "AppleClang|Clang|GNU")
    target_compile_options(thrust_mapping PRIVATE
        -Wall -Wextra -Wpedantic
    )

    target_compile_options(thrust_test PRIVATE
        -Wall -Wextra -Wpedantic
    )

    target_compile_options(thrust_control PRIVATE
        -Wall -Wextra -Wpedantic
    )
endif()