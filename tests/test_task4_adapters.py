"""Software unit tests; FRU bytes and bridge peripherals are synthetic."""
import subprocess,tempfile,unittest
from pathlib import Path
from sinara_slow.discovery import product,package
ROOT=Path(__file__).resolve().parents[1]

def fru(serial="SN1"):
    fields=["Vendor","Board","PN","1.0",serial,"asset","file"]
    area=bytearray([1,0,0])
    for value in fields:
        raw=value.encode();area.append(0xc0|len(raw));area.extend(raw)
    area.append(0xc1)
    while (len(area)+1)%8:area.append(0)
    area[1]=(len(area)+1)//8;area.append((-sum(area))&255)
    header=bytearray([1,0,0,0,1,0,0]);header.append((-sum(header))&255)
    return bytes(header+area)

class Adapters(unittest.TestCase):
    def test_inventory_package_and_unknowns(self):
        data=fru();identity=product(data)
        self.assertEqual(identity['serial'],'SN1')
        self.assertEqual(package({7:data},{})['sinara_fpga']['modules'],[])
        generated=package({7:data},{7:'max31855_parallel_8'})
        self.assertEqual(generated['sinara_fpga']['modules'][0]['identity'],identity)
        for assignment in ({9:'sc18is600'},{7:'guessed_board'},{6:'sc18is600'}):
            with self.assertRaises(ValueError):package({7:data},assignment)

    def test_fru_damage_truncation_and_encoding(self):
        data=fru()
        for n in range(len(data)):
            with self.assertRaises(ValueError):product(data[:n])
        for index in range(len(data)):
            bad=bytearray(data);bad[index]^=1
            with self.assertRaises(ValueError):product(bad)
        bad=bytearray(data);bad[10]=1;bad[-1]=(-sum(bad[8:-1]))&255
        with self.assertRaises(ValueError):product(bad)

    def test_portable_bridge_and_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            binary=Path(d)/'adapters'
            args=['g++','-std=c++17','-Wall','-Wextra','-Werror','-I'+str(ROOT/'integrations/esphome/components/sinara_fpga'),
                  '-I'+str(ROOT/'integrations/esphome/components/sinara_sc18is600'),str(ROOT/'tests/task4_core.cpp'),'-o',str(binary)]
            subprocess.run(args,check=True,capture_output=True,timeout=30)
            subprocess.run([str(binary)],check=True,timeout=5)

    def test_fru_python_cpp_agree(self):
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'fru.cpp';binary=Path(d)/'fru'
            source.write_text('#include "inventory.h"\n#include <iostream>\n#include <iterator>\nint main(){std::string s((std::istreambuf_iterator<char>(std::cin)),{});sinara::inventory::Product p;if(!sinara::inventory::parse_fru(reinterpret_cast<const uint8_t*>(s.data()),s.size(),p))return 1;std::cout<<p.serial;}')
            subprocess.run(['g++','-std=c++17','-I'+str(ROOT/'integrations/esphome/components/sinara_fpga'),str(source),'-o',str(binary)],check=True,timeout=30)
            for data in (fru(),fru('OTHER')):
                self.assertEqual(subprocess.check_output([str(binary)],input=data).decode(),product(data)['serial'])
                for index in range(len(data)):
                    bad=bytearray(data);bad[index]^=1
                    self.assertNotEqual(subprocess.run([str(binary)],input=bad).returncode,0)
