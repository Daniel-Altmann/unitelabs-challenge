# Device reference

The devices of your set are simulated connectors on the UniteLabs platform. This page gives the commands that a
workflow needs, and the rules that each simulation enforces or does not enforce. The source is the connector
code of each device and the UniteLabs SDK 0.23 in this repository.

## How the SDK exposes a device

`await Client().get_service(service_id)` gives a service object. Each SiLA feature is an attribute in snake case.
Each command is a method of that attribute:

```python
shaker = await Client().get_service(check_device("BioShake 3000 elm - Sim 1"))
await shaker.clamp_controller.secure()
await shaker.shaker_controller.start_for_time(speed=500, acceleration=5, duration=60)
```

- Names are the SiLA display names in snake case: "Start For Time" is `start_for_time`.
- An unobservable property is `get_<name>()`. An observable property is `subscribe_<name>()` and gives a stream.
- Give every parameter. The SDK raises `ParameterError` for a missing one, also if the connector has a default.
- An observable command returns when the device has finished. A structure comes back as a `dict` with the SiLA
  identifiers as keys, for example `"OpticalDensity"`.
- To list the commands of a feature: `list((await service.shaker_controller).actions)`.

## Byonoy Absorbance 96 (plate reader)

Connector 0.1.0. Feature: `absorbance_reader_controller`. Level 3 uses 2 readers: `Reader A` and `Reader B` in the display names. Also `plate_slot_provider` and `environment_provider`.

| Command | Parameters | Returns |
|---|---|---|
| `initialize()` | none | nothing |
| `measure_absorbance(...)` | `wavelength`, `reference_wavelength` in nm (0 for no reference) | `Result` |
| `abort()` | none | nothing |

`Result` has `Wavelength`, `ReferenceWavelength`, and `Wells`. `Wells` is a list of 96 entries
`{"Well": "A1", "OpticalDensity": 0.04}`, row by row: A1 to A12, B1 to B12, through H12. The values are 32-bit
floats, so round them.

Rules:

- Run `initialize` with the slot empty before the first read. Otherwise the read raises `NotInitialized`.
- `initialize` raises `SlotNotEmpty` if the slot is `occupied` or `open` (illumination unit off the base).
- The wavelengths must be different and available (`[450, 620]`), or the read raises `WavelengthNotAvailable`.
- Other errors: `MeasurementInProgress`, `MeasurementAborted`, `CalibrationFailed`, `AmbientLightDetected`,
  `MeasurementUnitMissing`.

The connector sends both wavelengths to the reader and returns the optical density that the reader reports. It
does no calculation with the reference.

> To verify: whether the reader firmware subtracts the reference value. Source to check: Byonoy documentation of the Absorbance 96.

Simulation:

- The slot state is always `empty`. The reader does not sense a plate or the lid, and reads without a plate.
  Your workflow must still ask the operator to insert and remove the plate.
- Every read gives the same plate: `0.040 + 0.002 × row + 0.001 × column`, with A = row 0 and column 1 = 0. A1 is
  0.040, H12 is 0.065. The values do not change with the wavelength, the reference, or the reader.
- A read returns at once. A real read takes about 65 s.
- The reader stays initialized until the connector restarts, so a run without `initialize` can pass by chance.
  Always call `initialize`.

## QInstruments BioShake 3000 elm (shaker)

Connector 0.4.0. Features: `shaker_controller`, `clamp_controller`, `device_state_provider`.

| Command | Parameters |
|---|---|
| `clamp_controller.secure()`, `release()` | none |
| `shaker_controller.start_for_time(...)` | `speed` (rpm), `acceleration` (s), `duration` (s, 1 to 999,999) |
| `shaker_controller.start(...)` | `speed`, `acceleration`; runs until `stop()` |
| `shaker_controller.stop()`, `home()`, `emergency_stop()` | none |

Rules:

- Secure the clamp before you shake. Otherwise the start raises `LabwareNotSecured`.
- The shaker must be idle (`DeviceStateException`) and not in ECO mode (`EcoModeActive`).
- `start_for_time` returns after the run. If it fails or is cancelled, the shaker stops.
- Release the clamp after the shake.

Simulation: speed 100 to 2,500 rpm, acceleration 1 to 10 s. The shake takes `duration` in real time. The
acceleration is not simulated. The clamp does not sense a plate, and the simulation reports no device errors.

> To verify: the speed limits of a real BioShake 3000 elm. The limits above come from the simulation code.

## Hettich SBS 300 (centrifuge)

Connector `hettich-c-control-series` 0.3.0, simulated model `SBS_300_R`: 2 positions, radius 104 mm, maximum
6,300 rpm and 4,615 × g.

| Command | Parameters |
|---|---|
| `door_controller.open()`, `close()` | none; about 8 s each |
| `rotor_movement_controller.move_to(...)` | `position` (1 or 2), `fast` (bool) |
| `centrifuge_controller.update(...)` | see the list below |
| `centrifuge_controller.start()` | none; returns at standstill |
| `centrifuge_controller.stop()`, `get_config()` | none |

`update` parameters:

- `rcf_mode`: `True` runs on `target_rcf` (× g), `False` on `target_speed` (rpm, at least 50). Give both targets.
- `radius` (mm): the device converts speed to RCF with it. Use the value from `get_config()`.
- `runtime` (s, 0 to 59,999; 0 is continuous).
- `ramp` (1 to 9) and `brake` (0 to 9). Level 9 is the fastest. Brake 0 is free coast.
- `brake_cutoff_speed` (rpm, 50 to `target_speed`): below this speed the brake stops.
- `time_at_speed`: `True` counts the runtime from the moment the rotor reaches the target speed.

RCF: `1.118e-6 × radius_mm × rpm²`. At 104 mm, 1,000 × g is 2,933 rpm.

Rules: `start` raises `DoorOpenError`, `RunInProgressError`, `NoRotorError`, or `MaxCyclesPassedError`. The door
opens only at standstill. To load a position, use `move_to`, then open the door. `move_to` also ends positioning
mode, which a run needs.

Simulation timing (real time):

- Ramp time of level L is `60 + 67.5 × (9 − L)` s: 60 s at level 9, 600 s at level 1. The brake uses the same
  formula. Brake 0 takes about 100 minutes.
- Below the cutoff, the rotor slows by 2 rpm/s: 25 s from 50 rpm.
- With `time_at_speed=False`, the ramp counts as runtime.

| Ramp, brake | `time_at_speed` | Start to standstill | Time at 1,000 × g |
|---|---|---|---|
| 9, 9 | `False` | 205 s | 60 s |
| 8, 9 | `False` | 212.5 s | 0 s |
| 9, 8 | `False` | 272.5 s | 60 s |
| 9, 9 | `True` | 265 s | 120 s |

> Estimate: the times in the table. Basis: the simulation code, 120 s runtime, cutoff 50 rpm, door travel not included.

Simulation faults: the rotor starts at 9,990 of 10,000 cycles. After 10 completed runs, `start` raises
`MaxCyclesPassedError`. Call `error_controller.acknowledge_max_cycles()` to continue. The counter persists until
the connector restarts. Imbalance is not simulated.

## Agilent VSpin with Access2 loader (centrifuge)

Connector `agilent-microplate-centrifuge` 0.4.0.

| Command | Parameters |
|---|---|
| `device_service.initialize(...)` | `skip_autoloader` (give `False`) |
| `autoloader_controller.load(...)`, `unload(...)` | `bucket_number` (1 or 2) |
| `centrifuge_controller.start(...)` | `speed` (rpm, 1 to 1,875), `duration` (s), `acceleration`, `deceleration` (0 to 1) |
| `centrifuge_controller.home()`, `stop()`, `open(bucket_number)` | as named |

Rules:

- Run `initialize` once. Before it, every move raises `NotInitializedError`.
- `load` takes the plate from the loader stage, turns the rotor, opens the door, puts the plate in the bucket, and
  closes the door. `unload` does the reverse. The connector has no separate command for the stage.
- `start` locks the door, spins, and homes the rotor again. An unhomed rotor raises `NotInHomeError`.
- The maximum speed is 1,875 rpm.
- Give `acceleration` and `deceleration` above 0. The value 0 passes the validation, but the spin divides by it.
- Other errors: `NoPlateOnStageError`, `NoPlateInCentrifugeError`, `BucketPositionNotCalibratedError`.

Simulation: the plate sensor always reports a plate, so `load` and `unload` never fail for a missing plate. A spin
takes the ramp time plus `duration` in real time, and the deceleration is instant. The ramp time is
`(speed / 60 × 8,000) / (12,903.2 × acceleration)` s: 19.4 s at 1,875 rpm and acceleration 1.

## PreciseFlex 400 on a linear rail (robot arm)

Connector `brooks-preciseflex-400` 0.6.0. On an arm with a rail, the move commands have a `_with_rail` form with
a `rail` coordinate in mm. The arm and the rail move in one motion.

| Command | Parameters |
|---|---|
| `movement_controller.home()` | none |
| `movement_controller.move_to_with_rail(...)` | `x`, `y`, `z` (mm), `w` (degrees), `rail` (mm), `configuration`, `profile` |
| `joint_movement_controller.move_to_with_rail(...)` | `column` (mm), `shoulder`, `elbow`, `wrist` (degrees), `rail`, `profile` |
| `gripper_controller.grab(...)`, `release(...)` | `width` (mm), `speed` (1 to 100 %), `force` (N, grab only) |
| `transport_controller.pick_up_cartesian_with_rail(...)` | poses and a profile per segment, `width`, `grip_speed`, `force` |
| `transport_controller.put_down_cartesian_with_rail(...)` | the same, without `force` |

Values:

- `configuration`: `"Unchanged"`, `"Righty"`, or `"Lefty"`. `movement_controller.check_reachable(...)` tests a pose
  without a move.
- `profile`: slot −5 to 20. In the simulation, slot n runs at 20 × n % of rated speed, maximum 100 %.
- A pose is `{"X", "Y", "Z", "W", "Rail"}`. The transport commands also have `_joints_with_rail` forms.
- Jaw: 73 to 133 mm. The production arm grips plates at 124.0 mm and opens to 133.0 mm. `force` is at most 15 N.
  Give `speed` and `force` as decimals (`50.0`), not integers.
- The rail is centered on 0: a 1,000 mm rail runs from −500 to +500 mm, as in the level 4 bench sketch.

> To verify: the rail travel of the event PF400 (simulation default 1,000 mm). Source to check: the bounds of the `rail` parameter.

The platform stores teach points. The connector does not read them. A workflow reads a teach point and sends its
joints to `joint_movement_controller.move_to_with_rail`. The SDK 0.23 client has these methods:

- `create_teach_point(device_id, name, joints, kind, ...)`: `joints` has the keys `column`, `shoulder`, `elbow`,
  `wrist`, `gripper`, and `rail`. `kind` is `NEST`, `APPROACH`, `TRANSITION`, `SAFE`, `HOTEL`, or `HOTEL_APPROACH`.
- `list_teach_points(device_id)`, `get_teach_point(device_id, teach_point_id)`.
- `create_teach_group(device_id, name, kind, description, members)`: `kind` is `NEST`, `SAFE`, or `HOTEL`.

The `device_id` is the platform device ID, not the service ID. The device lists its service ID in `server_uuids`
(`list_devices`, `get_device`). Create teach points only on the PF400 of your own set.

Simulation:

- The arm accepts every reachable pose. A pose out of reach (code −1039 or −1040) or past a soft stop (−1012)
  raises `MotionFaultError`.
- Moves take real time at the profile speed. Rated speeds: rail 750 mm/s, column 500 mm/s.
- `grab` always succeeds. The simulation does not know where a plate is.
- Call `home` after the connector starts.

> To verify: whether the simulation refuses a move before `home`. The connector code shows no check.
