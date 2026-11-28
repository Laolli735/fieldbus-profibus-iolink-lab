from pathlib import Path
import sys
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from protocols.profibus_dp import ProfibusDPBus
from protocols.iolink import IOLinkPortSim

app = FastAPI(title='PROFIBUS DP & IO-Link Fieldbus Lab')
pb_bus = ProfibusDPBus()
iol_port = IOLinkPortSim()

class PbControlReq(BaseModel):
    baudrate: str | None = None
    termination_ok: bool | None = None
    slave4_do0: int | None = None
    drive_run: bool | None = None
    drive_speed: int | None = None
    slave7_online: bool | None = None
    slave7_fault: bool | None = None

class IolControlReq(BaseModel):
    mode: str | None = None
    lens_dirty: bool | None = None
    short_circuit: bool | None = None

class IolIsduReq(BaseModel):
    op: str
    index: int
    subindex: int = 0
    value: int = 0

@app.get('/', response_class=HTMLResponse)
def get_index():
    return Path(__file__).with_name('index.html').read_text(encoding='utf-8')

@app.get('/api/state')
def get_state():
    return {
        'profibus': {
            'master_address': pb_bus.master_address,
            'baudrate': pb_bus.baudrate,
            'cycle_ms': pb_bus.BAUD_CYCLE_MS.get(pb_bus.baudrate, 1.2),
            'termination_ok': pb_bus.termination_ok,
            'cycle_count': pb_bus.cycle_count,
            'slaves': {
                str(k): {
                    'address': v.address,
                    'name': v.name,
                    'gsd_file': v.gsd_file,
                    'ident_hex': f'0x{v.ident_number:04X}',
                    'online': v.online,
                    'diag_fault': v.diag_fault,
                    'output_hex': ' '.join(f'{b:02X}' for b in v.output_data),
                    'input_hex': ' '.join(f'{b:02X}' for b in v.input_data),
                }
                for k, v in pb_bus.slaves.items()
            },
        },
        'iolink': {
            'mode': iol_port.mode,
            'com_speed': iol_port.com_speed,
            'kbps': iol_port.COM_RATES_KBPS.get(iol_port.com_speed, 0.0),
            'vendor_id': iol_port.vendor_id,
            'device_id': iol_port.device_id,
            'iodd_file': iol_port.iodd_file,
            'distance_mm': iol_port.distance_mm,
            'setpoint_mm': iol_port.setpoint_mm,
            'temperature_c': iol_port.temperature_c,
            'lens_dirty': iol_port.lens_dirty_event,
            'short_circuit': iol_port.short_circuit_event,
        },
    }

@app.post('/api/profibus/cycle')
def pb_cycle():
    frames = pb_bus.run_bus_cycle()
    return {'frames': frames, 'state': get_state()['profibus']}

@app.post('/api/profibus/control')
def pb_control(req: PbControlReq):
    if req.baudrate in pb_bus.BAUD_CYCLE_MS:
        pb_bus.baudrate = req.baudrate
    if req.termination_ok is not None:
        pb_bus.termination_ok = req.termination_ok
    if req.slave4_do0 is not None:
        pb_bus.slaves[4].output_data[0] = req.slave4_do0 & 0xFF
    if req.drive_run is not None:
        stw = 0x047F if req.drive_run else 0x047E
        pb_bus.slaves[7].output_data[0] = (stw >> 8) & 0xFF
        pb_bus.slaves[7].output_data[1] = stw & 0xFF
    if req.drive_speed is not None:
        spd = max(0, min(16384, int(req.drive_speed)))
        pb_bus.slaves[7].output_data[2] = (spd >> 8) & 0xFF
        pb_bus.slaves[7].output_data[3] = spd & 0xFF
    if req.slave7_online is not None:
        pb_bus.slaves[7].online = req.slave7_online
    if req.slave7_fault is not None:
        pb_bus.slaves[7].diag_fault = req.slave7_fault
    return get_state()['profibus']

@app.post('/api/iolink/cycle')
def iol_cycle():
    frame = iol_port.step_cycle()
    return {'frame': frame, 'state': get_state()['iolink']}

@app.post('/api/iolink/wakeup')
def iol_wakeup():
    frame = iol_port.wake_up_and_connect()
    return {'frame': frame, 'state': get_state()['iolink']}

@app.post('/api/iolink/control')
def iol_control(req: IolControlReq):
    if req.mode in ('SIO', 'OPERATE'):
        iol_port.mode = req.mode
    if req.lens_dirty is not None:
        iol_port.lens_dirty_event = req.lens_dirty
    if req.short_circuit is not None:
        iol_port.short_circuit_event = req.short_circuit
    return get_state()['iolink']

@app.post('/api/iolink/isdu')
def iol_isdu(req: IolIsduReq):
    frame = iol_port.query_isdu(req.op, req.index, req.subindex, req.value)
    return {'frame': frame, 'state': get_state()['iolink']}
