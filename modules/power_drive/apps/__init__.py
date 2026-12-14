"""Application registry in menu order."""

from . import bucket_elevator, conveyor, drum, forming, lifting, mixer, rotary_table, screw_conveyor

APPS = (
    conveyor.APP, bucket_elevator.APP, screw_conveyor.APP, rotary_table.APP, drum.APP,
    lifting.HOIST, lifting.TRAVEL, lifting.SCREW, mixer.APP, forming.WIRE, forming.ROLL,
)
BY_KEY = {app.key: app for app in APPS}
