"""Compatibility entry point for the recorded passive queue sampling commands."""
import sys
from tools.observe_display_queue_sample import birth, capture, sample

if __name__ == '__main__':capture(sys.argv[1])
