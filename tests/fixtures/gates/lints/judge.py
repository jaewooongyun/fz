import sys
rows = open(sys.argv[1]).read().splitlines()
print('PASS' if len(rows) == 3 else 'FAIL', len(rows))
sys.exit(0 if len(rows) == 3 else 1)
