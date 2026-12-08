cmake_minimum_required(VERSION 3.16)
project(bt_replay CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

# On the laptop BehaviorTree.CPP 4 comes from ROS 2 Jazzy (ros-jazzy-behaviortree-cpp):
#   source /opt/ros/jazzy/setup.bash   before running cmake.
find_package(behaviortree_cpp REQUIRED)

add_executable(bt_replay bt_replay.cpp)
target_link_libraries(bt_replay behaviortree_cpp::behaviortree_cpp)
