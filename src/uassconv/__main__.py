import sys
from .spaghetti import directory_assets, assemble_assets

def main(args):
    source = args[1]
    assets = directory_assets(source)
    assemble_assets(assets, verify=True)

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))