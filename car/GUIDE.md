# Fish-Controlled Omni Wheel Car: Build and Setup Guide

The fish swims in a direction, and the car drives in that direction. Four ultrasonic sensors stop the car before it hits anything.

```
Camera ─▶ tracker.py ──(UDP, 10x per second)──▶ car_bridge.py ──USB serial──▶ Arduino Mega ──▶ 4 stepper drivers ──▶ 4 wheels
                                                                                   ▲
                                                                     4 ultrasonic sensors (obstacle stop)
```

| File | What it is |
|---|---|
| `car/omni_car/omni_car.ino` | Arduino Mega firmware (smooth stepper control, sensors, safety) |
| `car/omni_car/config.h` | **All car settings**: pins, wheel size, speeds, smoothness |
| `car/car_bridge.py` | Laptop program: fish → car commands. Also keyboard driving and motor test |
| `car/bridge_config.py` | Bridge settings: speed, follow/direction mode, camera rotation |

---

## Why it runs smoothly

1. **Steps come from a timer interrupt (20,000 times a second)**, not from `loop()`. Reading sensors or serial data can never make the wheels stutter. Many stepper sketches use `pulseIn()` for ultrasonic sensors, which freezes the program for up to 30 ms and makes the motors jerk. This code times the sensor echoes inside the same step timer instead, so it never waits.
2. **S-curve speed ramps:** the speed changes gradually, and so does the acceleration (jerk limit). Starts and stops are soft, with no overshoot.
3. **The whole car is ramped, not each wheel.** All four wheels speed up and slow down in exact proportion, so the car keeps its direction while accelerating.
4. **Microstepping (1/16):** each motor step is split into 16 small steps, which is much quieter and smoother.
5. **The laptop smooths the fish movement too**, so a fish that wiggles doesn't shake the car.

---

## 1. Parts and power

| Part | Notes |
|---|---|
| Arduino Mega 2560 | Controls everything |
| 4× stepper drivers | **Yours: TB6600 / DM542-style** (terminals PUL, DIR, ENA, A+ A− B+ B−, DIP switches) |
| 4× stepper motors | Usually NEMA 17 or NEMA 23 (200 steps/rev) |
| 4× omni wheels | Measure the diameter |
| 4× HC-SR04 ultrasonic sensors | Front, right, back, left |
| **Motor battery 12–24 V** (e.g. 3S Li-ion/LiPo 11.1 V) | Steppers need their own power. **Never power motors from the Arduino 5 V pin** |
| On/off switch | In the battery + wire |

---

## 2. Wiring

### Stepper drivers: TB6600 / DM542 style (same for all 4)

| Driver terminal | Connect to |
|---|---|
| **PUL+** (your purple wire) | Arduino pin (table below) |
| **PUL−** | **Arduino GND** |
| **DIR+** (your green wire) | Arduino pin (table below) |
| **DIR−** | **Arduino GND** |
| ENA+ / ENA− | Leave unconnected (the driver is then always on) |
| VCC / GND (power) | Battery + (after the switch) / Battery − |
| A+ A− | One motor coil |
| B+ B− | The other motor coil |

> **PUL− and DIR− must go to Arduino GND.** Without that, the drivers get no signal and the motors don't move. This "common cathode" wiring is what the firmware expects.

### Your Arduino Mega pins (already set in `config.h`)

| Driver | Wheel (assumed, check with the motor test) | PUL (purple) | DIR (green) |
|---|---|---|---|
| Stepper 1 | Front-Left | 9 | 5 |
| Stepper 2 | Front-Right | 8 | 4 |
| Stepper 3 | Back-Right | 6 | 2 |
| Stepper 4 | Back-Left | 7 | 3 |

| Ultrasonic sensor | TRIG | ECHO | Sensor VCC / GND |
|---|---|---|---|
| Front | 41 | 39 | 5V / GND |
| Right | 11 | 10 | 5V / GND |
| Back | 12 | 13 | 5V / GND |
| Left | 43 | 45 | 5V / GND |

The echo signals are measured by the firmware's step timer, so **any pin works** for TRIG and ECHO. Pin 13 also has the Arduino's built-in LED on it. That's fine: the firmware doesn't use the LED.

**On/off switch:** if it cuts the battery, nothing to change. If it's wired from an Arduino pin to GND as a "run" switch, set `RUN_SWITCH_PIN` in `config.h` to that pin.

**Arduino power:** while testing, the USB cable from the laptop powers the Arduino. That's how the fish data reaches it anyway.

### ⚠️ Never connect or disconnect a motor while the battery is on. It destroys the driver.

---

## 3. Set the DIP switches on each driver (very important for smoothness)

Your drivers have 6 small DIP switches (SW1–SW6). **The table printed on the driver's own label is the one to follow**, because it differs between brands. **Turn the battery off before changing switches.** Set all 4 drivers exactly the same.

**Microstep (usually SW1–SW3):** choose the row where **Pulse/rev = 3200** (that is 1/16 microstepping, smooth and quiet). On the common TB6600 board that is **SW1 OFF, SW2 OFF, SW3 ON**. This must match `MICROSTEPS` in `config.h`: 3200 → 16, 1600 → 8, 6400 → 32.

**Current (usually SW4–SW6):** find your motor's rated current on its label (e.g. 1.5 A) and choose the row closest to **70–100%** of it (e.g. 1.0 A–1.5 A).
- Too high: the motors get very hot and noisy.
- Too low: the motors skip steps and jerk, especially when starting.

Example, common TB6600 board, 1.5 A motor: Current 1.5 A = SW4 ON, SW5 ON, SW6 OFF (check your label).

---

## 4. Edit `config.h` for your car

Open `car/omni_car/config.h` and check:

| Setting | What to put |
|---|---|
| `WHEEL_DIAMETER_MM` | Measure your omni wheel (e.g. 60) |
| `ROBOT_RADIUS_MM` | Distance from the centre of the car to the middle of a wheel |
| `MICROSTEPS` | Must match the drivers' DIP switches: Pulse/rev 3200 → 16, 1600 → 8, 6400 → 32 |
| `WHEEL_ANGLE_DEG` | **X layout** (wheels at the corners, turned 45°): leave `{135, 45, 315, 225}`. **+ layout** (one wheel per side): see the comment in the file |
| Pins | Already set to your wiring |

```
X layout (default)            + layout
  FL ╲     ╱ FR                    F
       ┌─┐                       ┌───┐
       └─┘                     L │   │ R
  BL ╱     ╲ BR                  └───┘
                                   B
```

---

## 5. Upload the firmware

1. Install the **Arduino IDE** from arduino.cc/en/software.
2. Open `C:\Fish-Controlled-Car\car\omni_car\omni_car.ino` (the `config.h` tab opens with it).
3. **Tools → Board → Arduino Mega or Mega 2560**.
4. Plug the Mega into the laptop with USB. Choose **Tools → Port** and pick the COM port that says Arduino Mega. (The Bluetooth COM ports are not it.)
5. Click **Upload** (the → arrow). Wait for "Done uploading".
6. Optional check: **Tools → Serial Monitor**, set **115200 baud** and **Newline**. You should see `READY`. Type `P` and press Enter; the reply is `PONG`. A line like `D,45,-1,120,80,0,0,0,32` appears 5 times per second:
   `D, front cm, right cm, back cm, left cm, vx, vy, turn, flags`. `-1` means that sensor gives no echo, so check its wiring.

**Close the Serial Monitor before running `car_bridge.py`**, because only one program can use the COM port.

---

## 6. Motor direction test (do this first!)

**Lift the car so the wheels are in the air.** Turn the battery on, then run:

```powershell
cd C:\Fish-Controlled-Car\car; C:\Fish-Controlled-Car\venv\Scripts\python.exe car_bridge.py --test
```

Each wheel turns for 2 seconds. **Every wheel must turn in the direction that would turn the car counter-clockwise (to the left, seen from above).**

An easy way to check: imagine the car sitting on the floor and only that one wheel turning. The car should start to **spin anticlockwise ↺**. So with the car seen from above, the top of each wheel moves like this:

| Wheel | Top of the wheel moves towards… |
|---|---|
| Front-Left | the back-left |
| Front-Right | the front-left |
| Back-Right | the front-right |
| Back-Left | the back-right |

If a wheel turns the wrong way, set its `INVERT` value to `true` in `config.h` (order: FL, FR, BR, BL), upload again and repeat the test. At the end the whole car turns slowly to the left: all 4 wheels must work together, none fighting.

---

## 7. Drive with the keyboard

Put the car on the floor:

```powershell
cd C:\Fish-Controlled-Car\car; C:\Fish-Controlled-Car\venv\Scripts\python.exe car_bridge.py --manual
```

**W/S** = forward/back, **A/D** = sideways left/right (omni wheels can do that), **Q/E** = turn, **SPACE** = stop, **X** = quit.
- **W drives backwards or sideways:** the motors may be plugged into the wrong drivers (e.g. the Front-Left motor on the Front-Right driver). Check that motor 0 really is front-left, and so on, then repeat the motor test.
- **The car drifts diagonally when you press W:** one wheel's `INVERT` is wrong. Repeat the motor test.

Put your hand in front of the front sensor: the car slows down and stops about 15 cm before it.

---

## 8. Let the fish drive 🐟

Start everything, including the car bridge:

```powershell
cd C:\Fish-Controlled-Car; .\start_all.ps1 -Car
```

Or start them separately: `.\start_all.ps1` for the tracker and dashboard, then in another PowerShell window:

```powershell
cd C:\Fish-Controlled-Car\car; C:\Fish-Controlled-Car\venv\Scripts\python.exe car_bridge.py
```

The bridge window shows the fish and what the car is doing:
```
fish #0 Up-Right    59px/s  -> car vx  +59 vy  +55 mm/s   F 120cm R 80cm B 45cm L --
```

| The fish… | The car… |
|---|---|
| swims towards the top of the camera picture | drives **forward** |
| swims to the right of the picture | drives **sideways right** |
| swims diagonally | drives diagonally |
| stops or is not seen for 1 s | **stops smoothly** |
| swims towards an obstacle | slows down and stops 15 cm before it |

**If the camera is turned compared to the car**, so the car goes sideways when the fish swims "up", set `CAMERA_ROTATION_DEG` in `car/bridge_config.py` to 90, 180 or 270. If left and right are swapped, set `CAMERA_MIRROR = True`.

**Two modes** (`FISH_MODE` in `bridge_config.py`):
- `"follow"` (default): the car speed follows the fish speed. A slow fish means a slow car. Smoothest.
- `"direction"`: the car always drives at `CAR_SPEED` in one of the 8 fish directions.

---

## Obstacle behaviour

| Obstacle in the driving direction | The car |
|---|---|
| More than 40 cm (`SLOW_DISTANCE_CM`) | Drives at normal speed |
| 40 → 15 cm | Slows down gradually, slower the closer it gets |
| **Less than 15 cm** (`STOP_DISTANCE_CM`) | **Stops immediately** (no ramp). The Arduino prints `STOP,obstacle,front,12` |
| Back above 18 cm (`STOP` + `RESTART_MARGIN_CM`) | May drive that way again, starting smoothly from rest |

After a stop, the car can still drive **away** from the obstacle. A sensor that shows -1 or -2 (faulty) is ignored. Each sensor is read about 8 times per second, so a sudden obstacle is noticed within about 0.25 s.

## 9. Tuning

| Want… | Change (in `config.h`, then upload again) |
|---|---|
| Softer starts and stops | Lower `MAX_ACCEL_MM_S2` (e.g. 200) or raise `RAMP_TIME_S` |
| Faster reaction | Raise `MAX_ACCEL_MM_S2` (e.g. 500) |
| Quieter, smoother wheels | Higher `MICROSTEPS` (set the driver jumpers to match), TMC2208 drivers, correct motor current |
| Faster / slower car | `MAX_SPEED_MM_S` (Arduino limit) and `CAR_SPEED` in `bridge_config.py` |
| Car reacts too much to a wiggling fish | Lower `SMOOTHING` (e.g. 0.15) or raise `MIN_FISH_SPEED` in `bridge_config.py` |
| Stop further from walls | Raise `STOP_DISTANCE_CM` / `SLOW_DISTANCE_CM` |
| Stop the car when ANY sensor sees something close (not only in the driving direction) | `HARD_STOP_ANY_SIDE = true` |

## 10. Troubleshooting

| Problem | Cause / fix |
|---|---|
| Motor hums but doesn't turn | Coil wires wrong (swap the middle two wires), or current too low |
| Motor jerks or skips | Current too low, battery too weak, or acceleration too high |
| Motors very hot | Current too high: choose a lower current row on the DIP switches |
| No wheel moves at all | PUL− and DIR− not connected to Arduino GND, or driver power off |
| One wheel never moves | Check its PUL/DIR wires, and the motor coil wires (A+ A− B+ B−) |
| Motor test names a wheel, but a different wheel turns | Swap that stepper's PUL/DIR pins in `config.h` (`STEP_PIN` / `DIR_PIN`) |
| `Arduino not found` | USB cable plugged in? Run `car_bridge.py --list-ports` and use `--port COM7` |
| `could not open port` / Access denied | Close the Arduino Serial Monitor |
| Car stops after 1 s | No commands arriving: is `car_bridge.py` running? (This is the safety timeout) |
| Car won't move towards one side | That ultrasonic sensor sees something closer than 15 cm, or is wired wrong (check the `D,` line) |
| Sensor shows `--` / `-1` | No echo: check TRIG/ECHO wiring and 5V |

## Safety

- Test new settings with the **wheels in the air** first.
- If the laptop program stops or the USB cable comes out, the car stops by itself after 1 second.
- If the aquarium rides on the car: keep acceleration low (`MAX_ACCEL_MM_S2` 150–200) so the water doesn't slosh, and fix the tank and camera firmly. The camera must not move compared to the tank.
