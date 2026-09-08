import struct
import os

exe_path = r"D:\study\scientific research\ADS\ADS2020\bin\hpeesofsim.exe"

with open(exe_path, "rb") as f:
    data = f.read()

# DOS header -> e_lfanew
e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
# PE signature: PE\0\0
magic = struct.unpack_from("<H", data, e_lfanew + 24)[0]
is_64 = (magic == 0x20B)

# Data Directories
if is_64:
    import_rva = struct.unpack_from("<I", data, e_lfanew + 24 + 112 + 8)[0]
else:
    import_rva = struct.unpack_from("<I", data, e_lfanew + 24 + 96 + 8)[0]

# Section headers
num_sections = struct.unpack_from("<H", data, e_lfanew + 6)[0]
opt_hdr_size = struct.unpack_from("<H", data, e_lfanew + 20)[0]
sec_hdr_start = e_lfanew + 24 + opt_hdr_size

sections = []
for i in range(num_sections):
    offset = sec_hdr_start + i * 40
    sec_name = data[offset:offset+8].rstrip(b'\0').decode('ascii', 'ignore')
    vsize, vaddr, raw_size, raw_offset = struct.unpack_from("<IIII", data, offset + 8)
    sections.append((vaddr, raw_offset, raw_size, sec_name))

def rva_to_offset(rva):
    for vaddr, raw_offset, raw_size, name in sections:
        if vaddr <= rva < vaddr + raw_size:
            return raw_offset + (rva - vaddr)
    return None

import_offset = rva_to_offset(import_rva)
dlls = []
if import_offset:
    curr = import_offset
    while True:
        orig_first_thunk, timestamp, forwarder, name_rva, first_thunk = struct.unpack_from("<IIIII", data, curr)
        if name_rva == 0:
            break
        name_offset = rva_to_offset(name_rva)
        if name_offset:
            end = data.find(b'\0', name_offset)
            dll_name = data[name_offset:end].decode('ascii', 'ignore')
            dlls.append(dll_name)
        curr += 20

print("hpeesofsim.exe 依赖的全部 DLL:")
for dll in dlls:
    # 检查是否在 bin 或 System32 下存在
    in_bin = os.path.exists(os.path.join(r"D:\study\scientific research\ADS\ADS2020\bin", dll))
    in_sys = os.path.exists(os.path.join(r"C:\Windows\System32", dll))
    status = "OK" if (in_bin or in_sys) else "MISSING"
    print(f"  [{status}] {dll}")