#pragma once

#include "depth_control.hpp"

/*
 *   active = enabled && !override_held && controller has a depth reading
 *
 *   - While active, the PID drives the vertical axis toward the target.
 *   - While inactive, the output is 0 and the pilot has the vertical axis.
 *   - On every inactive -> active transition (button released, or depth
 *     control first switched on) the target is latched to the current
 *     filtered depth 
 */
class DepthHold {
public:
  explicit DepthHold(DepthControl &c) : ctrl(c) {}

  double update(bool enabled, bool override_held, double dt) {
    bool now_active = enabled && !override_held && ctrl.ready();

    if (now_active && !was_active) {
      ctrl.target = ctrl.get_measurement();
      ctrl.reset();
    }
    was_active = now_active;

    return now_active ? ctrl.compute_filtered(dt) : 0.0;
  }

  bool active() const { return was_active; }
  double target() const { return ctrl.target; }

private:
  DepthControl &ctrl;
  bool was_active = false;
};
