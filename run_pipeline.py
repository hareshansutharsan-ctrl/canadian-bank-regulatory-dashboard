import subprocess
import sys

def run(cmd):
    print(f"\n▶ Running: {cmd}")
    subprocess.check_call(cmd, shell=True)

def main():
    try:
        run("python scripts/extract/extract_boc.py")
        run("python scripts/transform/transform_boc.py")
        run("python scripts/load/load_metrics.py")
        print("\n✅ Pipeline complete.")
    except subprocess.CalledProcessError:
        print("\n❌ Pipeline failed.")
        sys.exit(1)

if __name__ == "__main__":
    main()
