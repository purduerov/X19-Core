// thrust_control - X19-Core.
// Ported from X18-Core's thrust_controlV2.cpp (ROS2/rclcpp) to X19's
// ZMQ/protobuf stack, using the existing CppMsg::Subscriber/Publisher
// wrappers (src/cpp/messaging/). Assumes 6 thrusters (matches
// ThrustMapper::NUM_THRUSTERS in thrust.mapping.cpp).
//
// Pipeline: rov_main.py --ThrustCommand(tcp://127.0.0.1:5559,"thrust_command")-->
//           thrust_control --ThrusterCommand(tcp://127.0.0.1:5560,"final_thrust")--> thrust_to_spi.cpp

#include <array>
#include <algorithm>
#include <atomic>
#include <csignal>
#include <cstdint>
#include <iostream>
#include <thread>
#include <chrono>

#include "../messaging/subscriber.hpp"
#include "../messaging/publisher.hpp"
#include "telemetry.pb.h"
#include "thrust.mapping.cpp"

constexpr int MAX_CHANGE = 5;

// x trans ability is capped at 18.33 kgf-m physically
// y trans ability is capped at 10.59 kgf-m physically
// z trans ability is capped at 9.87 kgf-m physically
// x rot ability is capped at 0.59 kgf-m physically
// y rot ability is capped at 4.0 kgf-m physically
// z rot ability is capped at 5.39 kgf-m physically

constexpr int FINE = 0;
constexpr int STANDARD = 1;
constexpr int YEET = 2;
constexpr int MEGAYEET = 3;

using Effort = ThrustMapper::Effort;
using Pwm = ThrustMapper::Pwm;

const Effort BASE =
    (Effort() << 1.6, 1.6, 1.6, 10.0, 0.3, 0.6).finished();

const std::array<Effort, 4> MULT = {
    1.0 * BASE,
    1.5 * BASE,
    3.0 * BASE,
    4.5 * BASE
};

std::atomic<bool> quitFlag{false};

void handleSignal(int) {
    quitFlag.store(true);
}

class ThrustControlNode {
public:
    ThrustControlNode()
        : tm_(),
          power_mode_(MEGAYEET),
          publisher_("tcp://127.0.0.1:5560", "final_thrust", /*bind=*/true) {
        desired_effort_.setZero();
        desired_thrusters_.fill(127);
    }

    void onThrustCommand(const rov::telemetry::ThrustCommand& msg) {
        // Effort order is [X, Y, Z, Roll, Pitch, Yaw] (see thrust.test.cpp's
        // prompt) - note Roll comes before Pitch here, which differs from
        // ThrustCommand's own field numbering (pitch=5, roll=6). Easy to
        // get backwards, so mapped explicitly rather than by position.
        desired_effort_(0) = msg.forward();
        desired_effort_(1) = msg.strafe();
        desired_effort_(2) = msg.vertical();
        desired_effort_(3) = msg.roll();
        desired_effort_(4) = msg.pitch();
        desired_effort_(5) = msg.yaw();

        power_mode_ = static_cast<int>(msg.is_fine());

        onLoop();
    }

    void onLoop() {
        Effort scaled_effort =
            desired_effort_.cwiseProduct(MULT[power_mode_] * 5.0);

        Pwm unramped = tm_.GetPwm(scaled_effort);
        ramp(unramped);

        rov::telemetry::ThrusterCommand out;
        for (std::size_t i = 0; i < desired_thrusters_.size(); ++i) {
            out.add_thrusters(desired_thrusters_[i]);
        }
        publisher_.publish(out);
    }

private:
    void ramp(const Pwm& unramped) {
        for (std::size_t i = 0; i < unramped.size(); ++i) {
            int diff = static_cast<int>(unramped[i]) -
                       static_cast<int>(desired_thrusters_[i]);
            diff = std::clamp(diff, -MAX_CHANGE, MAX_CHANGE);
            int new_value = static_cast<int>(desired_thrusters_[i]) + diff;
            desired_thrusters_[i] = static_cast<std::uint8_t>(std::clamp(new_value, 0, 255));
        }
    }

    ThrustMapper tm_;
    Effort desired_effort_;
    Pwm desired_thrusters_;
    int power_mode_;
    CppMsg::Publisher publisher_;
};

int main() {
    std::signal(SIGINT, handleSignal);
    std::signal(SIGTERM, handleSignal);

    ThrustControlNode node;

    CppMsg::Subscriber<rov::telemetry::ThrustCommand> subscriber(
        "tcp://127.0.0.1:5559",
        "thrust_command",
        [&node](const rov::telemetry::ThrustCommand& msg) { node.onThrustCommand(msg); },
        /*bind=*/false
    );

    std::cout << "[Thrust Control] Subscribed to tcp://127.0.0.1:5559 (topic='thrust_command'). "
                 "Publishing on tcp://127.0.0.1:5560 (topic='final_thrust'). Press Ctrl+C to stop.\n"
              << std::flush;

    while (!quitFlag.load()) {
        try {
            subscriber.spinOnce(std::chrono::milliseconds(100));
        } catch (const zmq::error_t& e) {
            // A signal (SIGINT/SIGTERM) arriving mid-poll interrupts the
            // underlying syscall, and cppzmq throws rather than silently
            // retrying. If that's why we're here, quitFlag is already set
            // and we exit the loop normally; anything else, surface it.
            if (!quitFlag.load()) {
                throw;
            }
        }
    }

    return 0;
}
