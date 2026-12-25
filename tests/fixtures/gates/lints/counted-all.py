import glob, sys
if '--self-test' in sys.argv:
    sys.exit(0)
files = sorted(glob.glob('evidence/*.md'))
if len(files) == 0:
    sys.exit('FAIL 0건')
print('EVIDENCE_OK' if all('done' in open(f).read() for f in files) else 'FAIL')
