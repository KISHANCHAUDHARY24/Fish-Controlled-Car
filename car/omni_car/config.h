// =====================================================================
//  Omni car settings - change these to match YOUR car and wiring.
// =====================================================================
#pragma once

// ---------------- Wheels / motors ----------------
// Motor order everywhere in this code:  0 = Front-Left, 1 = Front-Right, 2 = Back-Right, 3 = Back-Left
//
// YOUR WIRING (TB6600 / DM542 style drivers, PUL = step, DIR = direction):
//   Stepper 1: PUL 9, DIR 5     Stepper 2: PUL 8, DIR 4
//   Stepper 3: PUL 6, DIR 2     Stepper 4: PUL 7, DIR 3
// ASSUMED: Stepper 1 = Front-Left, 2 = Front-Right, 3 = Back-Right, 4 = Back-Left.
// If the motor test turns a different wheel than it names, swap the pin pairs here.
//                           FL  FR  BR  BL
const uint8_t STEP_PIN[4] = { 9,  8,  6,  7};
const uint8_t DIR_PIN[4]  = { 5,  4,  2,  3};
const int8_t  ENABLE_PIN  = -1;          // ENA not connected (driver is always on). Put a pin here if you wire ENA+
const bool    ENABLE_ACTIVE_LOW = true;  // TB6600 with ENA+ on a pin and ENA- on GND: LOW = motor ON (HIGH = free)

// Flip a wheel's direction if it spins the wrong way in the motor test (see GUIDE.md)
const bool INVERT[4] = {false, false, true, true};   // back two reversed (confirmed: they ran backward on W)

// Wheel mounting angle (degrees), measured from the car's RIGHT side, counter-clockwise, seen from above.
// "X" layout (wheels at the 4 corners, turned 45 degrees):  FL=135, FR=45, BR=315, BL=225
// "+" layout (one wheel on each side): use FL=front(90), FR=right(0), BR=back(270), BL=left(180)
const float WHEEL_ANGLE_DEG[4] = {135, 45, 315, 225};

const float WHEEL_DIAMETER_MM = 60.0;   // measure your omni wheel
const float ROBOT_RADIUS_MM   = 120.0;  // distance from car centre to the middle of a wheel
const float MOTOR_STEPS_PER_REV = 200;  // 1.8 degree stepper (NEMA 17 / NEMA 23) = 200
// Must match the driver's DIP switches. The driver label shows "Pulse/rev":
//   Pulse/rev 3200 -> 16 (recommended, smooth)   1600 -> 8   6400 -> 32   400 -> 2   200 -> 1
// Set all 4 drivers the same.
const float MICROSTEPS = 16;

// ---------------- Smoothness ----------------
const float MAX_SPEED_MM_S   = 150;     // top speed the car is allowed
const float MAX_TURN_DEG_S   = 60;      // top turning speed
const float MAX_ACCEL_MM_S2  = 300;     // lower = softer starts and stops
const float MAX_JERK_MM_S3   = 1500;    // how fast the acceleration itself may change (S-curve). lower = smoother
const float RAMP_TIME_S      = 0.25;    // soft "landing" when reaching the target speed
const float MAX_WHEEL_STEPS_S = 6000;   // per-wheel step rate limit (keeps the step timer accurate)
const uint16_t STEP_TIMER_HZ = 20000;   // step generator frequency (do not go above 25000)

// ---------------- Ultrasonic sensors (HC-SR04) ----------------
// Order: 0 = Front, 1 = Right, 2 = Back, 3 = Left. Any digital pins work (the echo is read by the step timer).
// YOUR WIRING (confirmed):
//                           Front Right Back Left
const uint8_t TRIG_PIN[4] = { 41,   11,   12,  43};
const uint8_t ECHO_PIN[4] = { 39,   10,   13,  45};
const float STOP_DISTANCE_CM = 15;      // closer than this while driving towards it: IMMEDIATE stop
const float SLOW_DISTANCE_CM = 40;      // between SLOW and STOP: speed reduced gradually
const float RESTART_MARGIN_CM = 3;      // obstacle must be further than STOP + this before driving that way again
const bool  OBSTACLE_AVOIDANCE = true;
// false = stop only if the obstacle is in the direction the car is moving (it can still drive away)
// true  = stop the car if ANY sensor sees something closer than STOP_DISTANCE_CM
const bool  HARD_STOP_ANY_SIDE = false;

// ---------------- Switch / safety ----------------
// If your on/off switch only cuts the battery power, leave this at -1.
// If it is wired from a pin to GND as a "run" switch, put the pin number here (e.g. 34).
const int8_t RUN_SWITCH_PIN = -1;
const uint16_t COMMAND_TIMEOUT_MS = 1000;  // stop smoothly if the laptop sends nothing for this long
const uint16_t IDLE_DISABLE_MS = 3000;     // turn motor current off after standing still this long (0 = never)
const uint32_t SERIAL_BAUD = 115200;

// Status LED (blinks fast when motors run). -1 = off. Pin 13 (built-in LED) is used by the back sensor ECHO.
const int8_t STATUS_LED_PIN = -1;
