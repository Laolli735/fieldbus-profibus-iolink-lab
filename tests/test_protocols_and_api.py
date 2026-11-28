from pathlib import Path
import sys
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "web-lab"))

from protocols.profibus_dp import ProfibusDPBus
from protocols.iolink import IOLinkPortSim
from app import app


def test_profibus_fcs_and_frame_structure():
    bus = ProfibusDPBus(master_address=2)
    frames = bus.run_bus_cycle()

    # 2 slave-laitetta -> 4 kehystä (Request + Response kummallekin)
    assert len(frames) == 4

    req_s4 = frames[0]
    assert req_s4["da"] == 4
    assert req_s4["sa"] == 2
    assert req_s4["fc"] == 0x5D
    assert req_s4["fcs_valid"] is True
    assert req_s4["raw_hex"].startswith("68 05 05 68 04 02 5D")
    assert req_s4["raw_hex"].endswith("16")


def test_profibus_missing_termination_causes_fcs_error():
    bus = ProfibusDPBus()
    bus.termination_ok = False
    bus.cycle_count = 1  # Seuraava run_bus_cycle() on sykli 2 (parillinen -> virhe)

    frames = bus.run_bus_cycle()
    invalid_frames = [f for f in frames if not f["fcs_valid"]]
    assert len(invalid_frames) >= 1


def test_profibus_slave_diag_and_offline_timeout():
    bus = ProfibusDPBus()
    bus.slaves[7].diag_fault = True
    frames = bus.run_bus_cycle()

    diag_frames = [f for f in frames if "Slave_Diag" in f["frame_type"]]
    assert len(diag_frames) == 1
    assert "Ext_Diag=1" in diag_frames[0]["summary"]

    bus.slaves[7].diag_fault = False
    bus.slaves[7].online = False
    frames_offline = bus.run_bus_cycle()
    timeout_frames = [f for f in frames_offline if "TIMEOUT" in f["summary"]]
    assert len(timeout_frames) == 1
    assert timeout_frames[0]["raw_hex"].startswith("10 07 02 49")


def test_iolink_modes_and_isdu_write():
    port = IOLinkPortSim()
    assert port.mode == "OPERATE"

    # SIO-tila (24 V binäärikytkentä ilman kehyksiä)
    port.mode = "SIO"
    sio_frame = port.step_cycle()
    assert sio_frame["mode"] == "SIO"
    assert "C/Q-linja" in sio_frame["raw_hex"]

    # Wake-up ja paluu OPERATE-tilaan
    wu_frame = port.wake_up_and_connect()
    assert wu_frame["mode"] == "PREOPERATE"
    assert port.mode == "OPERATE"

    # Asyklinen ISDU-kirjoitus kytkentärajalle SP1 (Index 0x003C, Subindex 1)
    isdu_frame = port.query_isdu("WRITE", 0x003C, 1, 310)
    assert port.setpoint_mm == 310
    assert "ISDU WRITE Idx 0x003C: SP1 = 310 mm" in isdu_frame["summary"]


def test_fastapi_endpoints():
    client = TestClient(app)

    res_state = client.get("/api/state")
    assert res_state.status_code == 200
    data = res_state.json()
    assert data["profibus"]["master_address"] == 2
    assert data["iolink"]["com_speed"] == "COM3"

    res_pb = client.post("/api/profibus/cycle")
    assert res_pb.status_code == 200
    assert len(res_pb.json()["frames"]) >= 2

    res_iol = client.post("/api/iolink/isdu", json={"op": "READ", "index": 0x0052, "subindex": 0, "value": 0})
    assert res_iol.status_code == 200
    assert "0x0052" in res_iol.json()["frame"]["summary"]