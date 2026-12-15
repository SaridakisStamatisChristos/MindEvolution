"""Container-side protocol. The worker and its outputs are untrusted."""
# Sent to a disposable interpreter with -I -B. Never execute this on the host.
WORKER = r'''
import contextlib
import importlib
import json
from pathlib import Path
import sys
import tempfile

def main():
    request = json.load(sys.stdin)
    with tempfile.TemporaryDirectory(prefix="genome-") as directory:
        root = Path(directory)
        for name, source in request["files"].items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source, encoding="utf-8")
        sys.path.insert(0, directory)
        # Keep the protocol stream distinct from ordinary diagnostic prints.
        with open("/dev/null", "w") as sink, contextlib.redirect_stdout(sink):
            module = importlib.import_module("agent")
            operation = request["operation"]
            if operation in ("solve","rewrite","json_solve"):
                if not callable(module.solve) or not callable(module.rewrite):
                    raise TypeError("agent.py must expose solve and rewrite")
            if operation == "solve":
                result = [module.solve(tuple(x)) for x in request["inputs"]]
            elif operation == "json_solve":
                result = [module.solve(x) for x in request["inputs"]]
            elif operation == "rewrite":
                result = module.rewrite(request["context"])
            elif operation == "invent":
                result = module.invent(request["context"])
            elif operation == "world_sample":
                result = module.sample(request["seed"], request["count"])
            elif operation == "world_answer":
                result = [module.answer(x) for x in request["inputs"]]
            elif operation == "app_episode":
                episode = request["episode"]
                if episode["mode"] == "reset":
                    state = module.initial()
                elif episode["mode"] == "migrate":
                    state = module.migrate(episode["state"])
                elif episode["mode"] == "live":
                    state = episode["state"]
                else:
                    raise ValueError("unknown episode mode")
                outputs = []
                for event in episode["events"]:
                    state, output = module.step(state, event)
                    outputs.append(output)
                result = {"state": state, "outputs": outputs}
            elif operation == "app_propose":
                result = module.propose(request["context"])
            else:
                raise ValueError("unknown operation")
        print(json.dumps({"result": result}, separators=(",", ":"), allow_nan=False))

if __name__ == "__main__":
    main()
'''
