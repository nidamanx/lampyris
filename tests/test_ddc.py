# SPDX-License-Identifier: AGPL-3.0-or-later
import re

import pytest

from lampyris import ddc
from lampyris.ddc import DdcError, DdcMissing, Display

# Layout of ddcutil 2.2.0 on a laptop with an external monitor (serial made up)
DETECT = """\
Display 1
   I2C bus:  /dev/i2c-11
   DRM connector:           card0-DP-3
   EDID synopsis:
      Mfg id:               BNQ - UNK
      Model:                BenQ EX240
      Product code:         32715  (0x7fcb)
      Serial number:        FAKE00001
      Binary serial number: 0 (0x00000000)
      Manufacture year:     2022,  Week: 29
   VCP version:         2.2

Invalid display
   I2C bus:  /dev/i2c-19
   DRM connector:           card1-eDP-1
   EDID synopsis:
      Mfg id:               AUO - UNK
      Model:                
      Product code:         8685  (0x21ed)
      Serial number:        
      Binary serial number: 0 (0x00000000)
      Manufacture year:     2011,  Week: 4
   This is a laptop display.  Laptop displays do not support DDC/CI.

"""  # noqa: W291 - the empty Model and Serial number lines end with spaces, as ddcutil prints

BENQ = Display(11, "card0-DP-3", "BenQ EX240", "FAKE00001", True)
PANEL = Display(19, "card1-eDP-1", "", "", False)


def test_parse_detect():
    assert ddc.parse_detect(DETECT) == [BENQ, PANEL]


@pytest.mark.parametrize("text", ["", "No displays found.\n"])
def test_parse_detect_nothing(text):
    assert ddc.parse_detect(text) == []


def test_parse_detect_skips_display_without_i2c_bus():
    text = "Display 1\n   USB bus:  /dev/usb/hiddev0\n   Model: X\n\n" + DETECT
    assert ddc.parse_detect(text) == [BENQ, PANEL]


def test_parse_detect_other_line_ends_block():
    text = DETECT.replace("Invalid display", "Something else")
    assert ddc.parse_detect(text) == [BENQ]


def test_key():
    assert BENQ.key == "ddc:serial:FAKE00001"
    assert Display(7, "", "Some Model", "", True).key == "ddc:model:Some Model:bus:7"


def test_monitors_with_the_same_serial_are_told_apart_by_bus():
    twin = DETECT.split("\n\n")[0].replace("FAKE00001", "0")
    text = twin + "\n\n" + twin.replace("i2c-11", "i2c-12") + "\n"
    keys = [d.key for d in ddc.parse_detect(text)]
    assert keys == ["ddc:model:BenQ EX240:bus:11", "ddc:model:BenQ EX240:bus:12"]


def test_invalid_display_with_the_same_serial_does_not_count():
    text = DETECT.replace("FAKE00001", "0").replace(
        "Serial number:        \n", "Serial number:        0\n"
    )
    monitor, panel = ddc.parse_detect(text)
    assert (monitor.key, panel.valid) == ("ddc:serial:0", False)


def test_parse_getvcp():
    assert ddc.parse_getvcp("VCP 10 C 80 100\n") == (80, 100)


@pytest.mark.parametrize(
    "text",
    [
        "VCP 10 ERR\n",
        "",
        "VCP 10 C x 100",
        "VCP 12 C 80 100",
        "VCP 10 C 0 0",
        "VCP 10 C -1 100",
    ],
)
def test_parse_getvcp_rejects(text):
    with pytest.raises(DdcError, match="unexpected ddcutil output"):
        ddc.parse_getvcp(text)


def test_detect_ignores_eacces_warnings(fake_ddcutil):
    state = fake_ddcutil.read()
    fake_ddcutil.write(**state, eacces=[21, 22, 23])
    assert ddc.detect() == [BENQ, PANEL]


def test_get_and_set(fake_ddcutil):
    assert ddc.get_brightness(11) == (80, 100)
    ddc.set_brightness(11, 40)
    assert fake_ddcutil.display(11)["brightness"] == 40
    assert fake_ddcutil.calls()[-1] == ["--bus", "11", "setvcp", "10", "40"]


@pytest.mark.parametrize(
    ("bus", "reason"),
    [
        (99, "bus 99: Bus /dev/i2c-99 does not exist."),
        (19, "bus 19: Error detecting VCP version"),
    ],
)
def test_get_errors(fake_ddcutil, bus, reason):
    with pytest.raises(DdcError, match=re.escape(reason)):
        ddc.get_brightness(bus)


def test_monitor_off(fake_ddcutil):
    state = fake_ddcutil.read()
    state["displays"][0]["fail"] = 2
    fake_ddcutil.write(**state)
    for _ in range(2):
        with pytest.raises(DdcError, match=re.escape("No monitor detected on bus /dev/i2c-11")):
            ddc.set_brightness(11, 80)
    ddc.set_brightness(11, 80)
    assert fake_ddcutil.display(11)["brightness"] == 80


def test_missing_ddcutil(bin_dir):
    with pytest.raises(DdcMissing):
        ddc.detect()


def test_timeout(fake_ddcutil, monkeypatch):
    monkeypatch.setattr(ddc, "TIMEOUT", 0.5)
    state = fake_ddcutil.read()
    fake_ddcutil.write(**state, hang=True)
    with pytest.raises(DdcError, match=re.escape("no answer within 0.5 s")):
        ddc.get_brightness(11)
