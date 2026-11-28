from dataclasses import dataclass, asdict
import random
import time

@dataclass
class IOLinkFrame:
    timestamp: str
    mode: str
    m_seq_type: str
    mc_hex: str
    ckt_hex: str
    pd_in_hex: str
    od_hex: str
    cks_hex: str
    raw_hex: str
    summary: str

class IOLinkPortSim:
    COM_RATES_KBPS = {'COM0': 0.0, 'COM1': 4.8, 'COM2': 38.4, 'COM3': 230.4}
    ISDU_CATALOG = {
        (0x0010, 0x00): ('Vendor Name', 'SICK AG Simulated', 'R'),
        (0x0012, 0x00): ('Product Name', 'OD5000-K3 Optical Distance', 'R'),
        (0x001C, 0x00): ('Application Specific Tag', 'CONVEYOR_LINE_1', 'RWT'),
        (0x003C, 0x01): ('SP1 Switchpoint (mm)', 250, 'RW'),
        (0x0052, 0x00): ('Internal Temperature (C)', 34, 'R'),
    }

    def __init__(self):
        self.mode = 'OPERATE'
        self.com_speed = 'COM3'
        self.vendor_id = '0x013A'
        self.device_id = '0x040210'
        self.iodd_file = 'SICK-OD5000-Kr-2026-IODD1.1.xml'
        self.distance_mm = 185
        self.setpoint_mm = 250
        self.temperature_c = 34
        self.lens_dirty_event = False
        self.short_circuit_event = False
        self._pending_isdu = None

    def wake_up_and_connect(self) -> dict:
        self.mode = 'PREOPERATE'
        frame = self.step_cycle()
        self.mode = 'OPERATE'
        return frame

    def query_isdu(self, op: str, index: int, subindex: int = 0, value: int = 0) -> dict:
        self._pending_isdu = {'op': op.upper(), 'index': index, 'subindex': subindex, 'value': value}
        return self.step_cycle()

    def step_cycle(self) -> dict:
        ts = time.strftime('%H:%M:%S')
        self.distance_mm = max(50, min(500, self.distance_mm + random.randint(-8, 8)))
        q1_active = 1 if self.distance_mm <= self.setpoint_mm else 0

        if self.mode == 'SIO':
            level = '24 V (HIGH / 1)' if q1_active else '0 V (LOW / 0)'
            return asdict(IOLinkFrame(
                timestamp=ts, mode='SIO', m_seq_type='none (24 V binaari)',
                mc_hex='-', ckt_hex='-', pd_in_hex=str(q1_active), od_hex='-', cks_hex='-',
                raw_hex=f'C/Q-linja: {level}',
                summary=f'SIO-tila: kytkentalahto Q1/C = {q1_active} (etaisyys {self.distance_mm} mm, ei diagnostiikkaa)'
            ))

        if self.mode == 'PREOPERATE':
            mc, ckt, od, cks = 0xA7, 0x12, 0x01, 0x18
            raw_bytes = [mc, ckt, od, cks]
            return asdict(IOLinkFrame(
                timestamp=ts, mode='PREOPERATE', m_seq_type='TYPE_0 (Page Channel)',
                mc_hex=f'{mc:02X}', ckt_hex=f'{ckt:02X}', pd_in_hex='-', od_hex=f'{od:02X}', cks_hex=f'{cks:02X}',
                raw_hex='WUR -> ' + ' '.join(f'{b:02X}' for b in raw_bytes),
                summary=f'Wake-up (WURQ) ja parametrien luku ({self.com_speed}, Vendor={self.vendor_id}, Device={self.device_id})'
            ))

        pd_bits = q1_active | (0x02 if not self.short_circuit_event else 0x00)
        pd_bytes = [(self.distance_mm >> 4) & 0xFF, ((self.distance_mm & 0x0F) << 4) | pd_bits]
        mc, ckt = 0xA0, 0x95
        od_bytes = [0x00, 0x00]
        isdu_note = ''

        if self._pending_isdu is not None:
            req = self._pending_isdu
            self._pending_isdu = None
            idx, sub = req['index'], req['subindex']
            if req['op'] == 'WRITE' and (idx, sub) == (0x003C, 0x01):
                self.setpoint_mm = max(60, min(450, int(req['value'])))
                mc = 0xB0
                od_bytes = [(self.setpoint_mm >> 8) & 0xFF, self.setpoint_mm & 0xFF]
                isdu_note = f' | ISDU WRITE Idx 0x{idx:04X}: SP1 = {self.setpoint_mm} mm'
            else:
                mc = 0xB8
                if (idx, sub) == (0x0052, 0x00):
                    od_bytes = [0x00, self.temperature_c]
                    isdu_note = f' | ISDU READ Idx 0x0052: Lampotila = {self.temperature_c} C'
                else:
                    od_bytes = [(self.setpoint_mm >> 8) & 0xFF, self.setpoint_mm & 0xFF]
                    isdu_note = f' | ISDU READ Idx 0x{idx:04X}: SP1 = {self.setpoint_mm} mm'

        event_flag = 0x40 if (self.lens_dirty_event or self.short_circuit_event) else 0x00
        cks = event_flag | (sum(pd_bytes + od_bytes) & 0x3F)
        raw_bytes = [mc, ckt] + pd_bytes + od_bytes + [cks]

        event_text = ''
        if self.short_circuit_event:
            event_text = ' [EVENT 0x5101: Oikosulku lahdossa!]'
        elif self.lens_dirty_event:
            event_text = ' [EVENT 0x8DF0: Linssi likaantunut (Huoltovaroitus)]'

        return asdict(IOLinkFrame(
            timestamp=ts, mode='OPERATE', m_seq_type='TYPE_2_V (Page/ISDU + PD)',
            mc_hex=f'{mc:02X}', ckt_hex=f'{ckt:02X}',
            pd_in_hex=' '.join(f'{b:02X}' for b in pd_bytes),
            od_hex=' '.join(f'{b:02X}' for b in od_bytes),
            cks_hex=f'{cks:02X}',
            raw_hex=' '.join(f'{b:02X}' for b in raw_bytes),
            summary=f'Syklinen PD: {self.distance_mm} mm, Q1/C = {q1_active}{isdu_note}{event_text}'
        ))
