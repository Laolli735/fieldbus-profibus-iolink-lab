"""
PROFIBIU DP (Decentralized Periphery) -kenttäväyläsimulaattori
--------------------------------------------------------------
Mallintaa RS-485-pohjaisen Master-Slave --kenttäväylän kehysrakenteen (SD1, SD2, SC),
syklisen I/O-tiedonsiirron (Data_Exchange), GSD-laitekuvaukset, FCS-tarkistussumman
sekä diagnostiikkaviestit (Slave_Diag).
"""

from dataclasses import dataclass, asdict
import time


@dataclass
class ProfibusFrame:
    """Yksittäinen PROFIBIU DP -kehys sekä tavutasoinen erittely."""
    timestamp: str
    direction: str          # "MASTER -> SLAFE" tai "SLAFE -> MASTER"
    frame_type: str         # "SD1 (Status)", "SD2 (Data_Exchange)", "SD2 (Slave_Diag)" tai "SC (Ack)"
    da: int                 # Destination Address (0..126)
    sa: int                 # Source Address (0..126)
    fc: int                 # Function Code
    du_hex: str             # Data Unit heksana
    fcs: int                # Frame Check Sequence (tarkistussumma)
    fcs_valid: bool         # True jos tarkistussumma täsmää
    raw_hex: str            # Koko kehys heksatavuina
    summary: str            # Selkokielinen kuvaus kehyksen sisällöstä


class ProfibusSlaveDevice:
    """Simuloitu PROFIBUS DP -kenttälaite (Slave)."""

    def __init__(self, address: int, name: str, gsd_file: str, ident_number: int, in_bytes: int, out_bytes: int):
        self.address = address
        self.name = name
        self.gsd_file = gsd_file
        self.ident_number = ident_number
        self.in_bytes = in_bytes
        self.out_bytes = out_bytes

        self.online: bool = True
        self.diag_fault: bool = False
        self.output_data: list[int] = [0] * out_bytes
        self.input_data: list[int] = [0] * in_bytes

    def update_process_values(self):
        """Päivittää kenttälaitteen vasteen Masterin lähettämien lähtöjen perusteella."""
        if self.address == 4:
            do_val = self.output_data[0]
            self.input_data[0] = (do_val & 0x0F) | 0x10
            self.input_data[1] = 148 if (do_val & 0x01) else 42

        elif self.address == 7:
            stw1 = (self.output_data[0] << 8) | self.output_data[1]
            speed_setpoint = (self.output_data[2] << 8) | self.output_data[3]

            if self.diag_fault:
                zSw1 = 0x0808
                actual_speed = 0
            elif (stw1 & 0x0001) == 1:
                zSw1 = 0x0837
                actual_speed = speed_setpoint
            else:
                zSw1 = 0x0831
                actual_speed = 0

            self.input_data[0] = (zSw1 >> 8) & 0xFF
            self.input_data[1] = zSw1 & 0xFF
            self.input_data[2] = (actual_speed >> 8) & 0xFF
            self.input_data[3] = actual_speed & 0xFF


class ProfibusDPBus:
    """PROFIBIU DP -väylä ja Master (osoite 2)."""

    BAUD_CYCLE_MS = {
        "9.6 kbps": 42.5,
        "187.5 kbps": 4.8,
        "1.5 Mbps": 1.2,
        "12 Mbps": 0.35,
    }

    def __init__(self, master_address: int = 2):
        self.master_address = master_address
        self.baudrate: str = "1.5 Mbps"
        self.termination_ok: bool = True
        self.cycle_count: int = 0

        self.slaves: dict[int, ProfibusSlaveDevice] = {
            4: ProfibusSlaveDevice(
                address=4,
                name="ET200SP Remote I/O",
                gsd_file="SIEM81AB.GSD",
                ident_number=0x81AB,
                in_bytes=2,
                out_bytes=2,
            ),
            7: ProfibusSlaveDevice(
                address=7,
                name="SINAMICS G120 Drive",
                gsd_file="SI0281E5.GSD",
                ident_number=0x81E5,
                in_bytes=4,
                out_bytes=4,
            ),
        }

        self.slaves[4].output_data = [0x01, 0x00]
        self.slaves[7].output_data = [0x04, 0x7F, 0x13, 0x88]

    @staticmethod
    def calc_fcs(da: int, sa: int, fc: int, du: list[int]) -> int:
        """Laskee PROFIBIS FCS-tarkistussumman: (DA + SA + FC + sum(DU)) mod 256."""
        return (da + sa + fc + sum(du)) & 0xFF

    def _build_sd2(self, direction: str, frame_type: str, da: int, sa: int, fc: int, du: list[int], summary: str, corrupt_fcs: bool = False) -> ProfibusFrame:
        le = 3 + len(du)
        fcs = self.calc_fcs(da, sa, fc, du)
        if corrupt_fcs:
            fcs = (fcs ^ 0xFF) & 0xFF

        raw_bytes = [0x68, le, le, 0x68, da, sa, fc] + du + [fcs, 0x16]
        raw_hex = " ".join(f"{b:02X}" for b in raw_bytes)
        du_hex = " ".join(f"{b:02X}" for b in du) if du else "-"

        return ProfibusFrame(
            timestamp=time.strftime("%H:%M:%S"),
            direction=direction,
            frame_type=frame_type,
            da=da,
            sa=sa,
            fc=fc,
            du_hex=du_hex,
            fcs=fcs,
            fcs_valid=not corrupt_fcs,
            raw_hex=raw_hex,
            summary=summary,
        )

    def run_bus_cycle(self) -> list[dict]:
        """Suorittaa yhden täyden PROFIBUS DP -pollaussyklin kaikille asemille."""
        self.cycle_count += 1
        frames: list[ProfibusFrame] = []

        for addr, slave in sorted(self.slaves.items()):
            if not slave.online:
                fcs = self.calc_fcs(addr, self.master_address, 0x49, [])
                raw_bytes = [0x10, addr, self.master_address, 0x49, fcs, 0x16]
                frames.append(
                    ProfibusFrame(
                        timestamp=time.strftime("%H:%M:%S"),
                        direction="MASTER -> SLAVE",
                        frame_type="SD1 (FDL Status)",
                        da=addr,
                        sa=self.master_address,
                        fc=0x49,
                        du_hex="-",
                        fcs=fcs,
                        fcs_valid=True,
                        raw_hex=" ".join(f"{b:02X}" for b in raw_bytes),
                        summary=f"Kysely asemalle {addr} ({slave.name}) -> TIMEOUT (Ei vastausta!)",
                    )
                )
                continue

            corrupt = not self.termination_ok and (self.cycle_count % 2 == 0)
            req_frame = self._build_sd2(
                direction="MASTER -> SLAFE",
                frame_type="SD2 (Data_Exchange)",
                da=addr,
                sa=self.master_address,
                fc=0x5D,
                du=list(slave.output_data),
                summary=f"Master lähettää lähtöt ({len(slave.output_data)} B) asemalle {addr}",
                corrupt_fcs=corrupt,
            )
            frames.append(req_frame)

            if not req_frame.fcs_valid:
                continue

            slave.update_process_values()
            if slave.diag_fault:
                resp_fc = 0x0A
                resp_summary = f"Slave {addr} vastaa: DATA + DIAGNOSTIC FLAG (FC=0x0A)!"
            else:
                resp_fc = 0x08
                resp_summary = f"Slave {addr} palauttaa tulot ({len(slave.input_data)} B)"

            resp_frame = self._build_sd2(
                direction="SLAVE -> MASTER",
                frame_type="SD2 (Data_Exchange)",
                da=self.master_address,
                sa=addr,
                fc=resp_fc,
                du=list(slave.input_data),
                summary=resp_summary,
            )
            frames.append(resp_frame)

            if slave.diag_fault:
                diag_bytes = [
                    0x08,
                    0x0C,
                    0x00,
                    self.master_address,
                    (slave.ident_number >> 8) & 0xFF,
                    slave.ident_number & 0xFF,
                ]
                diag_frame = self._build_sd2(
                    direction="SLAFE -> MASTER",
                    frame_type="SD2 (Slave_Diag)",
                    da=self.master_address,
                    sa=addr,
                    fc=0x08,
                    du=diag_bytes,
                    summary=f"Diagnostiikkavastaus asemalta {addr}: Ext_Diag=1, Ident=0x{slave.ident_number:04X}",
                )
                frames.append(diag_frame)

        return [asdict(f) for f in frames]
