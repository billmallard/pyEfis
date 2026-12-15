"""AER-7731 stand-in for the Adafruit BNO055 driver: a sensor held level.

Neither bench has a BNO055. This lets the real rpi_bno055 plugin run, so the
PFD's pitch is exactly the PITCHSET offset the plugin adds. read_euler's
(heading, roll, pitch) go through the plugin's axis remap: raw pitch -180
comes out as pitch 0, raw roll 180 as roll 0, raw heading 267 as 87."""


class BNO055:
    def __init__(self, serial_port=None, rst=None):
        pass

    def begin(self):
        return True

    def read_euler(self):
        return 267.0, 180.0, -180.0

    def read_accelerometer(self):
        return 0.0, -60.0, 0.0

    def get_calibration_status(self):
        return 3, 3, 3, 3
