"""Count retained CS_OPS_IDENTITY requests by current exec path and self/peer."""
import collections
import json
import re
import sys


def summarize(lines):
    paths = {}
    counts = collections.Counter()
    for line in lines:
        match = re.search(r'\[P:(\d+)\((\d+)\)\].*execve expand (.*?) -> ', line)
        if match:
            paths[int(match[1])] = match[3]
        match = re.search(r'\[P:(\d+)\((\d+)\)\].*XSIM_CSOPS_REQUEST caller=(\d+) target=(\d+) op=11 ', line)
        if match:
            caller, nspid, target = int(match[3]), int(match[2]), int(match[4])
            counts[(paths.get(caller, 'unknown:'+str(caller)), 'self' if target in (0,nspid) else 'peer')] += 1
    return [{'process':path,'kind':kind,'requests':count} for (path,kind),count in sorted(counts.items())]


if __name__ == '__main__':
    with open(sys.argv[1]) as stream:
        print(json.dumps(summarize(stream),indent=2))
