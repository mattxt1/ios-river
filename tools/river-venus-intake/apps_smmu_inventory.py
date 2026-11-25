#!/usr/bin/env python3
"""Identify APPS SMMU clients in a pinned stock flattened device tree."""

import argparse
import hashlib
import json
from pathlib import Path
import struct

from reservation import fdt_nodes


def words(blob):
    if len(blob) % 4:
        raise ValueError('Malformed FDT cell list')
    return [value for (value,) in struct.iter_unpack('>I', blob)]


def inventory(data):
    nodes, _ = fdt_nodes(data)
    registry = {}
    apps = []
    for path, props in nodes.items():
        if 'phandle' in props or 'linux,phandle' in props:
            refs = [words(props[key]) for key in ('phandle', 'linux,phandle') if key in props]
            if len(refs[0]) != 1 or any(ref != refs[0] for ref in refs) or refs[0][0] in registry:
                raise ValueError('Malformed or duplicate phandle')
            registry[refs[0][0]] = (path, props)
        if 'qcom,qsmmu-v500' in props.get('compatible', b'').decode('ascii').split('\0') and (
            props.get('qcom,tz-device-id') == b'APPS\0'
        ):
            apps.append(path)
    if len(apps) != 1:
        raise ValueError('Expected one APPS SMMU')
    provider = apps[0]
    clients = []
    for path, props in nodes.items():
        binding = words(props['iommus']) if 'iommus' in props else []
        index = 0
        streams = []
        while index < len(binding):
            ref = binding[index]
            if ref not in registry:
                raise ValueError(f'Unresolved IOMMU phandle at {path}')
            target, metadata = registry[ref]
            count = words(metadata.get('#iommu-cells', b''))
            if len(count) != 1 or not 1 <= count[0] <= len(binding) - index - 1:
                raise ValueError(f'Malformed IOMMU specifier at {path}')
            if target == provider:
                if count[0] != 2:
                    raise ValueError('Expected a SID/mask pair for APPS')
                streams.append(binding[index + 1:index + 3])
            index += 1 + count[0]
        if not streams:
            continue
        parents = path.strip('/').split('/')
        disabled = []
        for depth in range(len(parents) + 1):
            name = '/' + '/'.join(parents[:depth])
            status = nodes[name].get('status', b'okay\0').rstrip(b'\0').decode('ascii')
            if status not in ('ok', 'okay'):
                disabled.append(name)
        clients.append({'path': path, 'compatible': props.get('compatible', b'').decode('ascii').split('\0')[:-1],
                        'sid_mask_pairs': streams, 'disabled_at': disabled})
    return {'fdt_sha256': hashlib.sha256(data).hexdigest(), 'apps_node': provider, 'clients': clients,
            'runtime_owner_verified': False, 'live_stream_state_verified': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fdt', type=Path)
    args = parser.parse_args()
    if args.fdt.stat().st_size > 2 * 1024 * 1024:
        parser.error('FDT exceeds the audit limit')
    print(json.dumps(inventory(args.fdt.read_bytes()), indent=2))


if __name__ == '__main__':
    main()
