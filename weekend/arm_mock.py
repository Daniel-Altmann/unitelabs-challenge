"""A teach-point workcell double that rejects incomplete segments and tracks plate custody."""
from types import SimpleNamespace
from shared.steps.workcell._helpers import STATIONS, KINDS


class RobotCell:
    def __init__(self, plan, bench):
        cfg = plan["robot"]
        self.bench = bench
        self.stations = list(STATIONS)
        self.at = {cfg["sample_in"]: "P1", cfg["counter_in"]: "CW"}
        self.grip = self.point = None
        self.path = []
        self.ready = self.homed = False
        self.points = []
        for station_index, station in enumerate(self.stations):
            for depth, kind in enumerate(KINDS):
                name = kind + "_" + STATIONS[station].format(n="10")
                joints = dict(column=depth, shoulder=station_index, elbow=0, wrist=0, rail=0)
                self.points.append(SimpleNamespace(name=name, kind=kind, joints=joints))
        self.arm = SimpleNamespace(movement_controller=self, joint_movement_controller=self, gripper_controller=self)
        self.vspin = SimpleNamespace(device_service=self, autoloader_controller=self, centrifuge_controller=self)

    async def home(self):
        assert not self.homed
        self.homed = True

    async def move_to_with_rail(self, column, shoulder, **other):
        assert self.homed
        station = self.stations[shoulder]
        if not self.path:
            assert column == 0
            self.point = station
        assert station == self.point
        expected = [0, 1, 2, 3, 2, 1, 0]
        assert column == expected[len(self.path)]
        self.path.append(column)
        if self.path == expected:
            self.path.clear()

    async def grab(self, **params):
        assert self.path == [0, 1, 2, 3] and self.grip is None
        if self.point == "READER":
            assert self.bench.extended
        self.grip = self.at.pop(self.point)

    async def release(self, **params):
        if self.point is None:
            assert self.homed and self.grip is None
            return
        assert self.path == [0, 1, 2, 3] and self.grip and self.point not in self.at
        self.at[self.point] = self.grip
        if self.grip == "P1":
            self.bench.location = {"READER": "reader", "BIOSHAKE": "shaker"}.get(self.point, self.point)
        if self.point == "READER":
            assert self.bench.extended
        self.grip = None

    async def initialize(self, skip_autoloader):
        assert not skip_autoloader
        self.ready = True

    async def load(self, bucket_number):
        assert self.ready and bucket_number not in self.at
        self.at[bucket_number] = self.at.pop("VSPIN_LOADER")

    async def unload(self, bucket_number):
        assert self.ready and "VSPIN_LOADER" not in self.at
        self.at["VSPIN_LOADER"] = self.at.pop(bucket_number)

    async def start(self, speed, duration, acceleration, deceleration):
        assert self.ready and {self.at[1], self.at[2]} == {"CW", "P1"} and 0 < speed <= 1875 and duration > 0
        assert acceleration > 0 and deceleration > 0
