"""python -m unittest discover -s tests (dentro de app/)."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import host_info


class SensorsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.sys = Path(tmp.name)
        patcher = mock.patch.object(host_info, "SYS", self.sys)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, path, text):
        target = self.sys / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"{text}\n")

    def test_without_sensors(self):
        self.assertEqual(host_info.all_sensors(), [])
        self.assertIsNone(host_info.cpu_temperature(host_info.cpu_sensors()))

    def test_cpu_ignores_other_sensors(self):
        self.write("class/hwmon/hwmon0/name", "acpitz")
        self.write("class/hwmon/hwmon0/temp1_input", 90000)
        self.write("class/hwmon/hwmon1/name", "coretemp")
        self.write("class/hwmon/hwmon1/temp1_input", 52000)
        self.write("class/hwmon/hwmon1/temp1_label", "Package id 0")
        self.write("class/hwmon/hwmon1/temp2_input", 55000)
        self.assertEqual(host_info.cpu_temperature(host_info.cpu_sensors()), 52.0)
        self.assertEqual(len(host_info.all_sensors()), 3)

    def test_only_board_sensor_is_not_cpu(self):
        self.write("class/thermal/thermal_zone0/type", "acpitz")
        self.write("class/thermal/thermal_zone0/temp", 40000)
        self.assertIsNone(host_info.cpu_temperature(host_info.cpu_sensors()))
        self.assertEqual(host_info.all_sensors()[0]["kind"], "other")

    def test_arm_thermal_zone_is_cpu(self):
        self.write("class/thermal/thermal_zone0/type", "cpu-thermal")
        self.write("class/thermal/thermal_zone0/temp", 47200)
        self.assertEqual(host_info.cpu_temperature(host_info.cpu_sensors()), 47.2)

    def test_zone_also_in_hwmon_is_read_once(self):
        self.write("class/hwmon/hwmon0/name", "cpu_thermal")
        self.write("class/hwmon/hwmon0/temp1_input", 47000)
        self.write("class/thermal/thermal_zone0/type", "cpu-thermal")
        self.write("class/thermal/thermal_zone0/temp", 47000)
        self.write("class/thermal/thermal_zone0/hwmon0/name", "cpu_thermal")
        self.assertEqual(len(host_info.all_sensors()), 1)

    def test_disk_and_memory(self):
        self.write("class/hwmon/hwmon0/name", "drivetemp")
        self.write("class/hwmon/hwmon0/temp1_input", 34000)
        self.write("class/hwmon/hwmon0/temp1_crit", 70000)
        self.write("class/hwmon/hwmon0/device/model", "WDC WD40")
        self.write("class/hwmon/hwmon0/device/block/sda/size", 1)
        self.write("class/hwmon/hwmon1/name", "jc42")
        self.write("class/hwmon/hwmon1/temp1_input", 38500)
        disk, memory = host_info.all_sensors()
        self.assertEqual((disk["kind"], disk["device"], disk["source"], disk["crit_c"]), ("disk", "sda", "WDC WD40", 70.0))
        self.assertEqual((memory["kind"], memory["temp_c"]), ("memory", 38.5))

    def test_invalid_reading_is_skipped(self):
        self.write("class/hwmon/hwmon0/name", "nct6775")
        self.write("class/hwmon/hwmon0/temp1_input", -128000)
        self.write("class/hwmon/hwmon0/temp2_input", "erro")
        self.assertEqual(host_info.all_sensors(), [])


class HostnameTest(unittest.TestCase):
    def setUp(self):
        host_info._hostname = (0.0, "")

    def test_uses_docker_daemon_name(self):
        with mock.patch.object(host_info.docker, "from_env") as client:
            client.return_value.info.return_value = {"Name": "caronte"}
            self.assertEqual(host_info.hostname(), "caronte")

    def test_container_id_is_never_used(self):
        with mock.patch.object(host_info.docker, "from_env", side_effect=OSError), \
             mock.patch.object(host_info.os.path, "exists", return_value=True):
            self.assertEqual(host_info.hostname(), "")


if __name__ == "__main__":
    unittest.main()
