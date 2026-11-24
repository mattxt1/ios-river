"""Closed mock-only stock HC/PM5 transaction model; no hardware adapter exists."""
from dataclasses import dataclass, field
from threading import Lock

class MockFailure(Exception):
    pass

@dataclass
class MockADC:
    registers: dict = field(default_factory=lambda: {0x42+i: 0 for i in range(6)})
    statuses: tuple = (1,)
    data: tuple = (0x34, 0x12)
    irq_completed: bool = True
    fail_at: int = 0
    debug_count: int = 0
    trace: list = field(default_factory=list)
    gate: object = field(default_factory=Lock)
    _status_index: int = 0

    def event(self, kind, offset=None, value=None):
        self.trace.append((kind, offset, value))
        if self.fail_at == len(self.trace):
            raise MockFailure('mock_io_failure')

    def read(self, offset, count=1):
        self.event('read', offset, count)
        if offset == 0x08 and count == 1:
            i = min(self._status_index, len(self.statuses)-1)
            self._status_index += 1
            return [self.statuses[i]]
        if offset == 0x50:
            return [self.data[0]]
        if offset == 0x51:
            return [self.data[1]]
        return [self.registers.get(offset+i, 0) for i in range(count)]

    def write(self, offset, values):
        self.event('write', offset, tuple(values))
        for i, value in enumerate(values):
            self.registers[offset+i] = value


def operational_request(*_args, **_kwargs):
    # Unconditionally closed: metadata cannot turn this into an operational path.
    return {'status': 'unavailable', 'reason': 'exclusive_hardware_ownership_unproven',
            'hardware_access': False, 'charge_enable': False}


def simulate(mock, *, poll=False):
    """Stock register flow, with nonblocking mock-owner admission as an extra gate.

    Successful mock execution never constitutes a fresh hardware temperature.
    No reset, general failure cleanup or register restore is invented here.
    """
    if type(mock) is not MockADC:
        raise TypeError('Only the closed MockADC fixture type is accepted')
    if not mock.gate.acquire(blocking=False):
        return {'status': 'busy', 'hardware_access': False, 'charge_enable': False}
    disabled = False
    configured = False
    error = None
    raw = None
    try:
        # configure reads six bytes 0x42..0x47 (stock comments say ..0x46).
        buf = mock.read(0x42, 6)
        buf[0] = (buf[0] & ~(0x40 | 0x30 | 0x0c)) | (1 << 4) | (2 << 2)
        buf[1] &= ~0x07
        buf[2] = 0x4a
        buf[3] &= ~0x0f
        buf[4] |= 0x80
        buf[5] |= 0x80
        if not poll:
            mock.event('reinit_completion')
        mock.write(0x42, buf)
        configured = True
        completed = False
        if not poll:
            mock.event('wait_completion_HZ')
            completed = mock.irq_completed
        if not completed:
            for count in range(1601):
                status = mock.read(0x08)[0] & 3
                if status == 1:
                    break
                mock.event('sleep_us', 213, 214)
            else:
                # Exact timeout debug path: dump read failure prevents disable.
                try:
                    if mock.debug_count < 3:
                        for offset in range(0, 14*8, 8):
                            mock.read(offset, 8)
                    mock.debug_count += 1
                    mock.write(0x46, [0])
                    disabled = True
                except MockFailure:
                    pass
                raise MockFailure('stock_EINVAL_timeout')
        low = mock.read(0x50)[0]
        high = mock.read(0x51)[0]
        value = (high << 8) | low
        if value == 0x8000:
            raise MockFailure('stock_EINVAL_sentinel')
        mock.write(0x46, [0])
        disabled = True
        raw = value
    except MockFailure as e:
        error = str(e)
    finally:
        mock.gate.release()
    return {'status': 'stock_error' if error else 'mock_completed', 'error': error,
            'raw_code': raw, 'disabled': disabled, 'configuration_write_completed': configured,
            'rollback': 'none_defined', 'freshness_proven': False,
            'hardware_ownership_proven': False, 'hardware_access': False,
            'temperature': 'unavailable', 'charge_enable': False}
