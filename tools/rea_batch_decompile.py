"""Retain a small REA decompile batch beyond a client's MCP call deadline.

Uses REA's public stdio launcher and unchanged MCP operations. No REA files,
client configuration or target bytes are changed.
"""
import argparse
import json
from pathlib import Path
import subprocess
import time


def exchange(process, output, identifier, method, params):
    request = dict(jsonrpc='2.0', id=identifier, method=method, params=params)
    output = Path(output)
    output.with_suffix('.request.json').write_text(json.dumps(request, indent=2) + '\n')
    started = time.time()
    process.stdin.write(json.dumps(request) + '\n')
    process.stdin.flush()
    messages = []
    for line in process.stdout:
        message = json.loads(line)
        messages.append(message)
        if message.get('id') == identifier:
            result = dict(started_unix=started, finished_unix=time.time(),
                          elapsed_seconds=time.time() - started, messages=messages)
            output.with_suffix('.response.json').write_text(json.dumps(result, indent=2) + '\n')
            if 'error' in message or message.get('result', {}).get('isError'):
                raise RuntimeError('REA operation failed: ' + json.dumps(message))
            return message['result']
    raise RuntimeError('REA closed before response ' + str(identifier))


def run(args):
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    command = ['rea', '--mcp']
    started = time.time()
    code, error = None, None
    with (output / 'rea.stderr').open('w') as errors:
        process = subprocess.Popen(command, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=errors, text=True)
        try:
            exchange(process, output / 'initialize', 1, 'initialize',
                dict(protocolVersion='2024-11-05', capabilities={},
                     clientInfo=dict(name='xsim-static-batch', version='1')))
            process.stdin.write(json.dumps(dict(jsonrpc='2.0', method='notifications/initialized')) + '\n')
            process.stdin.flush()
            exchange(process, output / 'budget', 2, 'tools/call',
                dict(name='update_analysis_settings', arguments=dict(changes=[
                    dict(action='set', setting='ghidra.startup_timeout_ms', value=1200000)])))
            exchange(process, output / 'open', 3, 'tools/call',
                dict(name='open_binary', arguments=dict(path=str(Path(args.image).resolve()), provider_id='ghidra')))
            exchange(process, output / 'decompile', 4, 'tools/call',
                dict(name='batch_decompile', arguments=dict(addresses=args.addresses)))
            exchange(process, output / 'close', 5, 'tools/call',
                dict(name='close_binary', arguments={}))
            process.stdin.close()
            code = process.wait(timeout=30)
        except BaseException as caught:
            error = repr(caught)
            raise
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)
            (output / 'command.json').write_text(json.dumps(dict(command=command,
                exit_code=process.returncode, error=error, started_unix=started,
                elapsed_seconds=time.time() - started), indent=2) + '\n')
    if code:
        raise SystemExit(code)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image')
    parser.add_argument('output')
    parser.add_argument('addresses', nargs='+')
    run(parser.parse_args())
