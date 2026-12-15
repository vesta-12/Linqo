"""Disposable real preview with isolated test dependencies; never starts a Worker."""
import argparse
from importlib.util import spec_from_file_location, module_from_spec
from pathlib import Path
import signal
import threading

ROOT = Path(__file__).resolve().parents[1]


def load_stack():
    spec = spec_from_file_location('integration_stack', ROOT/'tests/integration/conftest.py')
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Stack


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8080)
    args = parser.parse_args()
    stack = load_stack()(frontend=True, port=args.port)
    stop = threading.Event()
    for name in [signal.SIGINT, signal.SIGTERM]:
        signal.signal(name, lambda *_: stop.set())
    try:
        stack.start()
        print('READY '+stack.base_url+' — real API; disposable empty test database; no Worker/function/monitor',flush=True)
        stop.wait()
    finally:
        stack.finish()


if __name__ == '__main__':
    main()
