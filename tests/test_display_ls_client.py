import shutil,subprocess,tempfile,unittest
from pathlib import Path
class Client(unittest.TestCase):
 def test_control_and_api_clients_compile_for_simulator(self):
  root=Path(__file__).resolve().parents[1]
  with tempfile.TemporaryDirectory(dir=root/'.cache/large/display-ls-client-init-scope-20261028-r1') as d:
   for mode in ([],['-DWITNESS_CONTROL=1']):
    command=['clang-19','--target=x86_64-apple-ios26.5-simulator','-ffreestanding','-O2','-Wall','-Wextra','-Werror','-DWITNESS_PATH="/Volumes/SystemRoot/witness.log"',*mode,'-c',str(root/'tools/display_ls_client.c'),'-o',str(Path(d)/'client.o')]
    result=subprocess.run(command,capture_output=True)
    self.assertEqual(result.returncode,0,result.stderr.decode())
    self.assertTrue((Path(d)/'client.o').stat().st_size)
