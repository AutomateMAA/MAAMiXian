import logging
import os
from pathlib import Path
import sys

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, 'reconfigure'):
        stream.reconfigure(encoding='utf-8')

root = Path(__file__).resolve().parents[1]
# Embedded Python's ._pth can omit the script directory from sys.path.
sys.path.insert(0, str(root / 'agent'))
native_dir = root / 'runtimes/win-x64/native'
os.environ['MAAFW_BINARY_PATH'] = str(native_dir)
# Set AGENT mode before SDK auto initialization.
from maa.library import Library
Library.open(native_dir, agent_server=True)
from maa.agent.agent_server import AgentServer
from maa.custom_action import CustomAction
from workflow import run_workflow


class MaaMiXianWorkflow(CustomAction):
    def run(self, context, argv):
        return run_workflow(context, argv, root)


if __name__ == '__main__':
    if sys.argv[1:] == ['--check']:
        import numpy

        Library.agent_server().MaaAgentServerRegisterCustomAction
        print(f'Agent dependencies ready (NumPy {numpy.__version__}).')
        sys.exit(0)
    logs = root / 'debug/agent'
    logs.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.FileHandler(logs / 'workflow.log', encoding='utf-8'),
                                  logging.StreamHandler(sys.stdout)])
    if len(sys.argv) < 2:
        raise SystemExit('Missing Agent socket identifier')
    if not AgentServer.register_custom_action('MaaMiXianWorkflow', MaaMiXianWorkflow()):
        raise SystemExit('Failed to register MaaMiXianWorkflow')
    if not AgentServer.start_up(sys.argv[-1]):
        raise SystemExit('Failed to start MaaMiXian Agent')
    try:
        AgentServer.join()
    finally:
        AgentServer.shut_down()
