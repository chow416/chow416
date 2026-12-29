cmake_minimum_required(VERSION 3.22)
project(lift_arm LANGUAGES CXX)
find_package(moveit_core REQUIRED)
find_package(moveit_kinematics REQUIRED)
find_package(pluginlib REQUIRED)
find_package(rclcpp REQUIRED)
find_package(srdfdom REQUIRED)
find_package(urdf REQUIRED)
add_executable(lift_plan plan.cpp)
target_compile_features(lift_plan PRIVATE cxx_std_17)
target_link_libraries(lift_plan PRIVATE
  moveit_core::moveit_planning_scene moveit_core::moveit_robot_state
  moveit_core::moveit_robot_trajectory pluginlib::pluginlib
  rclcpp::rclcpp srdfdom::srdfdom urdf::urdf)
