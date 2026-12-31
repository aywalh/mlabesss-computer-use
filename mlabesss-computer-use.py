"""mlabesss Computer Use. `mlabesss-computer-use.py help` prints every command. The code is in tool.py: Python keeps
imported files compiled, but would translate this one again at every call."""
import os, sys
sys.dont_write_bytecode = False
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tool

if __name__ == '__main__': tool.cli()
