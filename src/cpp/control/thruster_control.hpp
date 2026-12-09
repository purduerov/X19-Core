/*
 * takes joystick command + depth control command and
 * outputs thruster command for ROV
 * space to be sent to thruster mappings
 */
#pragma once

#include <optional>

#include <Eigen/Dense>
#include <Eigen/Geometry>

inline Eigen::Isometry3d genThrusterCommand(
    Eigen::AngleAxisd measuredPose,
    Eigen::Isometry3d joystickCommand,
    std::optional<float> depthControlCommand)
{
    Eigen::Matrix3d R = measuredPose.toRotationMatrix();
    Eigen::Vector3d worldCommand =
        R * joystickCommand.translation();

    if (depthControlCommand.has_value()) {
        worldCommand.z() = *depthControlCommand;
    }

    Eigen::Vector3d localCommand =
        R.transpose() * worldCommand;

    Eigen::Isometry3d result = joystickCommand;
    result.translation() = localCommand;

    return result;
}
